#!/usr/bin/env python3
"""r7ex — reel viral do INEMA: roteiro de 7 etapas (r7e) + acabamento de telejornal (motor copiado do eventosextremospub).
Padrão em PADRAO.md · explicação completa em README.md · ficha de exemplo em modelo/ficha.yaml.

  python3 r7ex.py novo <slug>             cria edicoes/<data>-<slug>/ficha.yaml (copia o modelo para editar)
  python3 r7ex.py checar <pasta>          portão da ficha: 7 partes, 450–900 caracteres (objetivo 620, D26), palavras dos painéis na fala, `prende` por parte,
                                          gancho v1.2.0 (tipo, manchete ≤ 6 palavras ≠ fala, objeto, prova até ~20 s, absolvição; lista reprova);
                                          avisa sem gancho.referencias (3–5) e sem frase de comunidade antes da pergunta da parte 7 (v1.5.4)
  python3 r7ex.py plano <pasta>           crítico de viralidade: sem bloqueios, gancho ≥ 8, média ≥ 7,5, nenhuma < 6 antes do avatar (D15); até 3 rodadas (D29)
  python3 r7ex.py avatar <pasta> [--de <mp4>]   avatar no estúdio do HeyGen (precisa de avatar/APROVADO_HEYGEN), ou reaproveita um mp4
  python3 r7ex.py imagens <pasta>         Codex desenha a abertura (com o título) e as imagens; prints reais das páginas
  python3 r7ex.py cena <pasta>            falas.json + tempo de cada palavra + ritmo v2 (fala natural, sem esticar nem congelar, D26;
                                          cartão do comentário 9 s depois da última palavra) + cena.js
  python3 r7ex.py render <pasta>          monta o vídeo (tela :99) → <pasta>/video.mp4
  python3 r7ex.py revisar <pasta>         folha de 12 quadros → <pasta>/build/folha.jpg (LER antes de enviar)
  python3 r7ex.py enviar <pasta>          manda ao bot v3
  python3 r7ex.py fila <pasta>            entra no fim da fila do canal (fila/fila.py; padrão lives7)
  python3 r7ex.py fazer <pasta> [--de <mp4>]   (ou avatar/AVATAR_DE.txt na pasta) checar → imagens + avatar → cena → render → revisar (enviar/fila depois de ler a folha)
  python3 r7ex.py avatar-enviar <pasta>   só manda a fala ao estúdio (grava avatar/video_id.txt), sem esperar
  python3 r7ex.py avatar-conferir <pasta> uma conferência no HeyGen (leitura): imprime pronto | processando
  Produção sozinha (sem sessão aberta): python3 producao/producao.py --add <pasta>  (ver producao/README.md)
"""
import concurrent.futures as cf
import datetime as dt
import json, os, re, shutil, subprocess, sys
from pathlib import Path

import yaml

R = Path(__file__).resolve().parent
sys.path.insert(0, str(R))
from r7ex import cena as CENA, pecas, retempo as RT, ritmo as RITMO  # noqa: E402

VERSAO = "1.15.10"   # 1.15.10 = diagrama forma colunas (opções lado a lado), 01/01/2027; 1.14.10 = cota diária do estúdio HeyGen: robô sai com código 5 e trava os próximos envios até o vigia liberar, 20/12; semver do r7ex (1.14.9 = clipe: trecho de vídeo em movimento numa parte, 14/12; 1.12.9 = D32: ganchos fim_da_perda e autoridade; quem já sabe do assunto não ouve a dor descrita, 27/11; 1.11.9 = D29: aprovado fica aprovado, teto de 3 rodadas com saída marcada, histórico do crítico, 18/11; 1.10.9 = parte com imagem "foto real: …" ganha selo "foto real", não "ilustração", 18/11; 1.10.8 = pedido de imagem: salvar sem redimensionar (prova da capa), 18/11; 1.10.7 = D26 fluência: fala sem esticar nem congelar, teto 900 (objetivo 620), fecho em fila, diagrama grande, conferir_montagem no revisar, 17/11; 1.9.7 = nunca calmo D25: plano.posicao, abertura morna reprova, abertura.layout cheia + teste do leigo na capa, 17/11; 1.8.7 = capa: manchete 6–24% e cena 24–41%, acima do rosto, 17/11; 1.8.6 = capa chocante do Codex com prova e trava no render, 17/11; 1.7.6 = ia_motor cota ver|liberar, 17/11; 1.7.5 = crítico pelo ia.yaml + trava de cota, 17/11; 1.5.4 = Retenção: gancho.referencias (aviso) + CTA de pertencimento antes da pergunta, 13/11; 1.4.4 = chamada D20: ganchos promessa/acusação + CTA sem "me pede o link", 12/11; 1.3.3 = edição com avatar gravado remonta sem exigir prende/nota, 05/11; 1.3.2 = palavra do painel sem rigor; 1.1.0 = fecho segurado + ritmo da fala; 1.2.0 = regras do gancho, quadro 0 + 3 s; 1.3.1 = gancho provocação + entrega, 29/10/2026)

# Gancho (v1.2.0, Nei 28/10/2026: "sim, aplica no r7ex também"). O quadro 0 é a capa: a manchete já escrita, mais forte que a
# fala, um objeto com dano e uma troca de quadro a cada ~1 s até os 3 s. Tipos de gancho em GANCHO_TIPOS (8 desde a 1.4.4); lista é proibida.
GANCHO_TIPOS = {
    "contrario": "manda parar ou inverte o senso comum (\"PARA DE …\")",
    "perda": "perda hipotética (\"E SE … SUMISSE AMANHÃ?\")",
    "estatistica": "número que dá medo, com fonte conferida em gancho.fontes",
    "terceiro": "história de outra pessoa, com número",
    "noticia": "fato de ontem/desta semana, com data e fonte",
    # v1.3.1 (Nei 29/10/2026): soma, não substitui. Afirmação que cutuca, com nome ou número já na 1ª frase.
    "provocacao": "afirmação que cutuca quem assiste, com nome ou número na 1ª frase e uma pergunta deixada no ar "
                  "(\"A Hyundai contratou 25 mil funcionários. Nenhum pede aumento.\")",
    # v1.4.4 (D20, Nei 12/11/2026: "não adianta estar claro e correto se não chama atenção, não mexe na dor ou desejo").
    # Regra: ~/projetos/inema-design/regras/chamada.md. Os dois falam com a pessoa ("você") na 1ª frase.
    "promessa": "o ganho, com a garantia verdadeira, falado em 'você' (\"O seu agente nunca mais vai dizer pronto se não tiver provado. É isso que este método faz.\")",
    "acusacao": "revela o que está acontecendo com a pessoa, em 'você' (\"Seu agente mente pra você.\")",
    # v1.12.9 (D32, D20 revista, Nei 27/11/2026: "como as pessoas já sabem do assunto, não é a dor que move, e sim o
    # desejo, a provocação, a perda… 'para de perder tokens'… é a dor pelo outro lado"). chamada.md §2f.
    "fim_da_perda": "a perda pelo outro lado: o que a pessoa para de perder/pagar/esperar (\"Pare de perder tokens.\", "
                    "\"Você nunca mais vai sentir falta dos seus tokens.\")",
    "autoridade": "quem de peso resolveu + o feito, depois a promessa em 'você', com fonte (\"Os engenheiros da Anthropic "
                  "mostraram como reduzir a perda de tokens.\")",
}
# D32: quem já vive o assunto (publico_ja_sabe) não ouve a dor descrita; padrão por canal (chamada.md §2f)
SABE_CANAL = {"lives1": True, "lives4": True, "lives7": True,
              "lives2": False, "lives8": False, "lives12": False, "lives24": False}
DOR_DESCRITA = ("acusacao", "perda")
D32_DESDE = "2026-11-27"   # edições anteriores (pasta AAAA-MM-DD-…) só recebem aviso
VOCE = re.compile(r"\b(voc[eê]s?|seus?|suas?|te|teu|tua)\b", re.I)
CTA_PROIBIDO = re.compile(r"\bpe[cd]e\s+o\s+link\b|\blink\s+na\s+bio\b|\bcoment[ae]\s+a\s+palavra\b|\b(te|lhe)\s+(mando|envio)\b|"
                          r"\bno\s+(direct|privado)\b|\bfixad[oa]\b", re.I)
CTA_PALAVRA = re.compile(r"\b[Cc]oment[ae]\s+[\"'“]?[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{2,}\b")
TEM_NOME = re.compile(r"\s[A-ZÁÉÍÓÚÂÊÔÃÕ][\wáéíóúâêôãõç]+")   # nome próprio depois da 1ª palavra (Hyundai, Claude, GitHub…)
NUM_EXT = (r"um|uma|dois|duas|tr[eê]s|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|treze|quatorze|catorze|quinze|"
           r"dezesseis|dezessete|dezoito|dezenove|vinte|trinta|quarenta|cinquenta|cem|\d+")
LISTA_SUBST = (r"coisas|novidades|dicas|motivos|ferramentas|formas|jeitos|passos|erros|sinais|segredos|truques|raz[oõ]es|"
               r"maneiras|li[cç][oõ]es|ias|apps|aplicativos|sites|habilidades|skills|comandos|prompts|tend[eê]ncias|not[ií]cias|"
               r"h[aá]bitos|mudan[cç]as|lan[cç]amentos|recursos|ideias|atalhos|plugins|agentes|modelos|perguntas")
LISTA_ADJ = r"melhores|maiores|piores|principais|grandes|novas|novos|pequenas|pequenos|incr[ií]veis|simples|r[aá]pidas|r[aá]pidos"
LISTA_RE = re.compile(rf"^\W*(as|os|top)?\s*({NUM_EXT})\s+(({LISTA_ADJ})\s+)?({LISTA_SUBST})\b", re.I)
PROIBIDO_RE = re.compile(r"^\W*(voc[eê] sabia|sabia que|eu fiz|eu criei|eu testei|eu montei)\b", re.I)
TEM_NUMERO = re.compile(rf"\d|\b({NUM_EXT}|mil|milh[aã]o|milh[oõ]es|bilh[aã]o|bilh[oõ]es|metade|dobro|triplo|por cento)\b", re.I)
# D25 (Nei 17/11/2026): "nenhum vídeo tem que sair calmo; r7ex ou rtex não são vídeos calmos, são provocativos, são virais e
# têm que ter gancho, fonte de imagem e de narração". Caso: enxame-quebra-empresa abriu com "Você pensou em montar um enxame…?".
MORNA_RE = re.compile(r"^\W*(e\s+)?(voc[eê]s?\s+(j[aá]\s+)?(pensou|pensaram|imaginou|ouviu\s+falar|conhece|quer\s+saber|gostaria)|"
                      r"j[aá]\s+(pensou|imaginou|ouviu)|imagin[ae]\b|pense\s+n|neste\s+v[ií]deo|hoje\s+(vamos|eu\s+vou)|vamos\s+falar)", re.I)
TIPOS_POSICAO = ("contrario", "provocacao", "acusacao")   # D25: a opinião do Nei abre a fala com pressão
EU = re.compile(r"\b(eu|meu|minha|me|comigo)\b", re.I)
PALAVRAS_20S = 60   # ~20 s de fala a ~182 palavras/min: a prova (número com fonte) entra antes disso

PERFIL = Path(os.environ.get("R7X_HEYGEN_PERFIL", Path.home() / ".cache/inemaccbot/perfil-heygen"))   # perfil do estúdio (compartilhado: tem fila própria)
TEMPLATE_HEYGEN = os.environ.get("R7X_HEYGEN_TEMPLATE", "TEMPLATE-AVATAR16")
# Estúdio fora do spark (VPS da Tiza, 25/10/2026): R7X_HEYGEN_DIR=/root/projetos/heygen-estudio com enviar.mjs/baixar.mjs
HEYGEN_DIR = Path(os.environ.get("R7X_HEYGEN_DIR", R / "heygen"))
HEYGEN_ENVIAR = os.environ.get("R7X_HEYGEN_ENVIAR", "heygen-studio.mjs")
HEYGEN_BAIXAR = os.environ.get("R7X_HEYGEN_BAIXAR", "heygen-estudio-baixar.mjs")
TELA = ":99"                                                  # nunca a tela do Nei (memória heygen-login-na-tela)
TROCAS_PADRAO = {"inema ponto club": "inema.club", "dois mil e vinte e sete": "2027", "dois mil e trinta": "2030",
                 "dois mil e vinte e seis": "2026"}
# Imagem LIMPA (Nei, 19/10/2026: "saturadas, muita informação, não é como o eventosextremos"): um assunto só, fundo liso,
# luz neutra; o amarelo é do texto/painel (regra "imagens sem amarelado" de 12/10). A metade de baixo fica sob legenda+painel+avatar.
# 2ª calibragem (Nei, 19/10/2026: o limpo "ficou limpo demais, não tem impacto"): continua UM assunto e fundo liso,
# mas com luz dramática de cinema no assunto — o impacto vem da luz e da ação, não da quantidade de coisas.
ESTILO = ("Estilo foto cinematográfica realista de impacto, como pôster de filme: UM único objeto ou assunto principal, grande, "
          "na metade de CIMA do quadro, numa AÇÃO ou estado dramático (quebrando, acendendo, se abrindo, sendo puxado); "
          "luz dramática: foco de luz forte de cima ou contraluz com recorte brilhante na borda, sombras profundas, contraste alto. "
          "A luz do assunto pode ser amarela (#FACC15) ou, só se houver perigo, vermelha (#ff2a1f); o resto da cena é fundo "
          "liso e escuro (preto #0c0c10), sem outros objetos — a metade de baixo escura e vazia. Sem objetos espalhados, sem "
          "pilhas, sem chuva de partículas ou papéis, sem hologramas. "
          "Sem logotipo de empresa (o logo real do produto é colado depois, nunca desenhado — D13), sem marca d'água, sem pessoas reconhecíveis (rostos de lado, na sombra ou de costas). "
          "Robô, quando houver: humanoide industrial estilo Tesla Optimus, com visor preto na frente, nunca fofo ou cartoon. "
          "Nenhum texto nas imagens, EXCETO na abertura.png.")
COR = {"vermelho": "vermelho #ff2a1f", "amarelo": "amarelo #FACC15"}
# Capa chocante (v1.8.6, Nei 17/11/2026: "a imagem inicial chocante não está feita com o Codex… cria este padrão para o r7ex e o
# rtex"). A imersão saiu com capas de anúncio calmo (mão apertando botão, documentos com check) feitas fora do `imagens`.
# Regra: a abertura é SEMPRE do Codex image_gen, mostra o momento da perda/quebra ou o "depois" chocante, e o render recusa
# abertura sem capa/abertura.codex.json (sha256 igual a um arquivo de ~/.codex*/generated_images). Kit: inema-design D24.
CHOQUE = ("PADRÃO CAPA CHOCANTE: tem de parar o dedo num relance, como pôster de filme de suspense. Mostre o MOMENTO da perda, "
          "da quebra ou o \"depois\" chocante (o que dá errado se nada mudar), nunca a solução pronta, nunca anúncio calmo de produto "
          "(nada de mão apertando botão, documentos com check verde, escritório arrumado). Luz vermelha #ff2a1f no perigo. "
          "Telas e papéis sem texto legível. "
          # D25 (Nei 17/11/2026): a imagem do prédio devorado por robôs pedia para pensar; o gestor tem de entender num relance.
          "TESTE DO LEIGO: quem não sabe nada de IA (um gestor, um dono de empresa) entende a cena em 1 segundo: uma situação "
          "concreta do mundo dele (taxímetro girando em R$, fatura enorme, sala de reunião, celular travado), não metáfora abstrata.")
CAPA_MEIA = ("A manchete fica entre 6% e 24% da altura, com margem de 7% nas laterais (nada encosta na borda); a cena chocante "
             "inteira (o objeto e a ação) fica LOGO ABAIXO, entre 24% e 41% da altura, compacta; dos 42% para baixo só fundo escuro "
             "e liso, sem texto e sem nada importante (ali entram a legenda e o rosto). ")
# D25 (Nei 17/11/2026: "deveria ocupar toda a tela e eu como PiP inicialmente"): abertura.layout: cheia → a cena ocupa a tela
# inteira e o rosto fica na caixinha do canto (x 59–96%, y 67–91%) desde o quadro 0.
CAPA_CHEIA = ("TELA CHEIA: a cena ocupa a imagem inteira, de cima a baixo, sem faixa vazia. A manchete, ENORME, fica entre 5% e 30% "
              "da altura, com margem de 7% nas laterais; o assunto principal da cena fica no meio (30–62%); a faixa de 62% a 66% sem "
              "texto (legenda) e o canto de baixo à direita (de 58% da largura para a direita, de 66% da altura para baixo) sem nada "
              "importante, porque ali entra o rosto. ")
GERADAS = [Path.home() / d / "generated_images" for d in (".codex", ".codex-2")]


def reserva_imagem(parte, arq):
    """O Codex não gerou: tenta a reserva DEFINIDA em INEMA_IMAGEM_RESERVA (Nei, 22/12/2026). Vazia = não faz nada, e quem
    chamou para. Cena com texto entre aspas também não: os outros geradores erram letra."""
    cmd = Path(os.environ.get("R7X_INEMA_IMAGEM") or Path.home() / "projetos/wifi/scripts/inema-imagem")
    cena = parte["imagem"] + (". Centro da metade de cima vazio e escuro" if parte.get("logos") else "")
    if not cmd.exists() or re.search(r'["\u201c\u201d]', cena):
        return
    r = subprocess.run([str(cmd), "-o", str(arq), "--formato", "9x16"], input=f"{ESTILO}\n{cena}", text=True, capture_output=True, timeout=2400)
    log((r.stdout or r.stderr).strip()[-300:])


def prova_codex(arq, pedido):
    """Grava <arq>.codex.json se o arquivo é cópia byte a byte de uma imagem do image_gen (antes de qualquer ajuste)."""
    import hashlib
    h = hashlib.sha256(arq.read_bytes()).hexdigest()
    for g in GERADAS:
        for c in (g.rglob("*.png") if g.exists() else []):
            if c.stat().st_size == arq.stat().st_size and hashlib.sha256(c.read_bytes()).hexdigest() == h:
                arq.with_suffix(".codex.json").write_text(json.dumps(
                    {"arquivo": arq.name, "sha256_gerada": h, "origem": str(c), "gerador": "Codex image_gen · assinatura",
                     "data": dt.datetime.now().isoformat(timespec="seconds"), "pedido": pedido}, ensure_ascii=False, indent=1))
                return True
    return False


def log(*a):
    print("[r7ex]", *a, flush=True)


def falha(msg):
    sys.exit(f"[r7ex] REPROVOU: {msg}")


def ficha(pasta):
    p = Path(pasta).resolve()
    f = yaml.safe_load((p / "ficha.yaml").read_text())
    return p, f


def fala_total(f):
    return " ".join(x["fala"].strip() for x in f["partes"])


def falas(p, f):
    out = []
    for i, x in enumerate(f["partes"]):
        leg = x.get("legenda") or x["fala"].strip()
        if not x.get("legenda"):
            for a, b in {**TROCAS_PADRAO, **(f.get("trocas") or {})}.items():
                leg = leg.replace(a, b)
        out.append({"id": f"f{i + 1}", "fala": x["fala"].strip(), "legenda": leg})
    (p / "falas.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return out


# ------------------------------------------------------------------ comandos
def cmd_novo(slug):
    p = R / "edicoes" / f"{dt.date.today().isoformat()}-{slug}"
    if (p / "ficha.yaml").exists():
        sys.exit(f"já existe: {p / 'ficha.yaml'}")
    (p / "avatar").mkdir(parents=True, exist_ok=True)
    txt = (R / "modelo/ficha.yaml").read_text().replace("slug: hacker", f"slug: {slug}", 1)
    (p / "ficha.yaml").write_text(txt)
    log("criado", p / "ficha.yaml", "— reescreva plano, abertura, as 7 partes, CTA e publicar (modelo: o reel do hacker)")


def avatar_gravado(p):
    return any((p / "avatar" / n).exists() for n in ("avatar.mp4", "AVATAR_DE.txt", "video_id.txt"))


def legenda_da(f, x):
    leg = x.get("legenda") or x["fala"]
    for a, b in {**TROCAS_PADRAO, **(f.get("trocas") or {})}.items():
        leg = leg.replace(a, b)
    return leg


REF_CAMPOS = ("canal", "titulo", "abertura", "gatilho")
PERTENCE = re.compile(r"\btoda\s+semana\b|\bcomunidade\b|\ba\s+gente\b|\bjunt[oa]s?\b|\bfaz\s+parte\b", re.I)


def checar_referencias(refs):
    """v1.5.4 (Retenção, Nei 13/11/2026 "aplica"): gancho.referencias = 3–5 vídeos de quem fala do tema no YouTube
    ({canal, titulo, abertura (1ª fala 0–35 s), gatilho}). Só AVISA: é a régua do crítico, não entra no roteiro."""
    if not refs:
        log("aviso: gancho sem 'referencias' (3–5 {canal, titulo, abertura, gatilho} de quem fala do tema no YouTube: "
            "yt-dlp --flat-playlist \"ytsearch15:<termo>\" + legenda automática 0–35 s; README passo 2)")
        return
    if not isinstance(refs, list) or len(refs) < 3:
        log(f"aviso: gancho.referencias com {len(refs) if isinstance(refs, list) else 0} item(ns): levante 3–5")
        return
    for i, x in enumerate(refs, 1):
        falta = [k for k in REF_CAMPOS if not (isinstance(x, dict) and str(x.get(k) or "").strip())]
        if falta:
            log(f"aviso: gancho.referencias[{i}] sem {', '.join(falta)}")


def checar_gancho(p, f):
    """v1.2.0 (28/10/2026): o gancho é o quadro 0 + os 3 primeiros segundos. Devolve a lista de erros."""
    g, erros = f.get("gancho"), []
    if not isinstance(g, dict):
        return ["sem bloco 'gancho:' (tipo, manchete, destaque, objeto, prova, absolvicao; PADRAO.md §2.1)"]
    fala1 = f["partes"][0]["fala"].strip()
    tipo = str(g.get("tipo") or "")
    if tipo not in GANCHO_TIPOS:
        erros.append(f"gancho.tipo '{tipo}' inválido: use um destes — " + "; ".join(f"{k} = {v}" for k, v in GANCHO_TIPOS.items()))
    sv = str(g.get("publico_ja_sabe") or "").strip().lower().replace("ã", "a")
    canal = str((f.get("publicar") or {}).get("fila") or "lives7")
    sabe = {"sim": True, "nao": False}.get(sv, SABE_CANAL.get(canal))
    if sv and sv not in ("sim", "nao"):
        erros.append("gancho.publico_ja_sabe: 'sim' ou 'nao' (chamada.md §2f)")
    if sabe and tipo in DOR_DESCRITA and not str(g.get("por_que_dor") or "").strip():
        msg = (f"gancho '{tipo}' descreve a dor para quem já vive o assunto ({canal}): pegue a dor pelo outro lado — "
               "fim_da_perda ('Pare de perder tokens'), contrario ('você ainda usa do jeito antigo') ou autoridade — "
               "ou justifique em gancho.por_que_dor (chamada.md §2f, D32)")
        if re.match(r"\d{4}-\d{2}-\d{2}", p.name) and p.name[:10] < D32_DESDE:
            log("aviso: " + msg)
        else:
            erros.append(msg)
    m = str(g.get("manchete") or "").strip()
    pal = m.split()
    if not m:
        erros.append("gancho sem 'manchete' (o título desenhado no quadro 0)")
    else:
        if len(pal) > 9:   # v1.4.4 (Nei 12/11/2026): clara e completa vale mais que curta; era ≤ 6
            erros.append(f"gancho.manchete com {len(pal)} palavras ('{m}'): no máximo 9 — a informação inteira, clara, sem enfeite")
        elif len(pal) > 6:
            log(f"aviso: gancho.manchete com {len(pal)} palavras: confira na folha se cabe na capa")
        if m != m.upper():
            erros.append(f"gancho.manchete em CAIXA ALTA: '{m}'")
        if CENA.n(m) == CENA.n(fala1) or CENA.n(m) in CENA.n(fala1):
            log("aviso: gancho.manchete igual a um pedaço da fala: tudo bem se for a informação clara; a fala traz os detalhes")
    d = str(g.get("destaque") or "").strip()
    if not d or " " in d:
        erros.append("gancho.destaque: UMA palavra da manchete, a que fica em amarelo")
    elif pal and CENA.n(d) not in [CENA.n(w) for w in pal]:
        erros.append(f"gancho.destaque '{d}' não é uma palavra da manchete '{m}'")
    for nome, txt in (("manchete", m), ("fala da parte 1", fala1), ("tema", str(f.get("tema") or ""))):
        if LISTA_RE.search(txt):
            erros.append(f"gancho de LISTA na {nome} ('{txt[:60]}'): proibido ('N coisas/novidades…'). Um tema por vídeo — "
                         "escolha o mais forte e faça um vídeo para cada outro")
        if PROIBIDO_RE.search(txt):
            erros.append(f"{nome} abre com 'você sabia' / 'eu fiz' ('{txt[:60]}'): proibido no gancho — comece pela tese")
    if not str(g.get("objeto") or "").strip():
        erros.append("gancho sem 'objeto' (objeto-metáfora com dano ou ameaça no quadro 0: lixeira, risco vermelho, olhos em X…)")
    if tipo in ("estatistica", "terceiro") and not TEM_NUMERO.search(m + " " + fala1):
        erros.append(f"gancho {tipo} sem número na manchete nem na fala da parte 1")
    if tipo in ("promessa", "acusacao", "fim_da_perda") and not VOCE.search(re.split(r"(?<=[.!?])\s", fala1)[0]):
        erros.append(f"gancho {tipo} sem 'você/seu/sua' na 1ª frase ('{fala1[:60]}'): fale da dor/desejo da pessoa (chamada.md)")
    if tipo == "provocacao":
        frase1 = re.split(r"(?<=[.!?])\s", fala1)[0]
        if frase1.rstrip().endswith("?"):
            erros.append(f"gancho provocação abre com pergunta ('{frase1[:60]}'): afirme — 'Nenhum pede aumento.', não 'Seu emprego é o próximo?'")
        if not (TEM_NUMERO.search(frase1) or TEM_NOME.search(frase1)):
            erros.append(f"gancho provocação sem nome nem número na 1ª frase ('{frase1[:60]}'): diga quem (Hyundai, Claude…) ou quanto")
    # D25: nunca calmo — a 1ª frase afirma com pressão; a posição do Nei (plano.posicao) abre a fala na boca dele.
    frase1 = re.split(r"(?<=[.!?])\s", fala1)[0]
    if MORNA_RE.search(frase1):
        erros.append(f"abertura morna ('{frase1[:60]}'): a 1ª frase afirma com pressão — manda, acusa ou contradiz "
                     "(PADRAO §2.5, chamada.md §2b, D25)")
    posicao = str((f.get("plano") or {}).get("posicao") or "").strip()
    if posicao:
        if tipo not in TIPOS_POSICAO:
            erros.append(f"plano.posicao (opinião do Nei) com gancho '{tipo}': use {', '.join(TIPOS_POSICAO)}; o número vira prova "
                         "logo depois, não abertura (D25)")
        if frase1.rstrip().endswith("?"):
            erros.append(f"plano.posicao com abertura em pergunta ('{frase1[:60]}'): afirme a posição ('Esqueça os enxames.')")
        fala12 = " ".join(x["fala"] for x in f["partes"][:2])
        if not EU.search(fala12):
            erros.append("plano.posicao não aparece em 1ª pessoa nas partes 1–2: a opinião vai na boca do Nei "
                         "('faz um ano que eu falo disso…', D25)")
    else:
        log("aviso: sem plano.posicao — se a tese é opinião do Nei, escreva-a em 1ª pessoa com as palavras dele (D25)")
    lay = (f.get("abertura") or {}).get("layout")
    if lay not in (None, "meia", "cheia"):
        erros.append(f"abertura.layout '{lay}': use meia (padrão D16) ou cheia (arte em tela cheia, avatar no canto desde o quadro 0)")
    if not str(g.get("entrega") or "").strip():
        log("aviso: gancho sem 'entrega' (o que a pessoa leva do vídeo e quer ver, ex.: 'quem está trocando gente por robô e "
            "o que fazer antes'); o gitbombando bombou porque entregou conteúdo que as pessoas querem")
    fontes = g.get("fontes") or []
    if tipo in ("estatistica", "terceiro", "noticia", "provocacao", "autoridade"):
        if not fontes or not all(isinstance(x, dict) and (x.get("url") or x.get("nome")) and x.get("trecho") for x in fontes):
            erros.append(f"gancho {tipo} precisa de gancho.fontes: [{{url ou nome, trecho}}] conferidas")
    if tipo == "noticia":
        try:
            dia = dt.date.fromisoformat(str(g.get("data")))
            base = dt.date.fromisoformat(p.name[:10]) if re.match(r"\d{4}-\d{2}-\d{2}", p.name) else dt.date.today()
            if not 0 <= (base - dia).days <= 7:
                erros.append(f"gancho notícia com data {dia}: tem de ser desta semana (até 7 dias antes de {base})")
        except ValueError:
            erros.append("gancho notícia sem 'data' (aaaa-mm-dd do fato)")
    pv = g.get("prova") or {}
    if not pv.get("de"):
        erros.append("gancho sem 'prova: {parte, de}' (a palavra do número/prova com fonte, até ~20 s)")
    else:
        pn_ = int(pv.get("parte", 1))
        if pn_ not in (1, 2):
            erros.append("gancho.prova.parte: 1 ou 2 (a prova entra até ~20 s)")
        else:
            antes = sum(len(legenda_da(f, x).split()) for x in f["partes"][:pn_ - 1])
            toks = [CENA.n(w) for w in legenda_da(f, f["partes"][pn_ - 1]).split()]
            alvo = CENA.n(pv["de"])
            k = next((j for j, w in enumerate(toks) if w == alvo or (len(alvo) > 3 and alvo in w)), None)
            if " " in str(pv["de"]).strip() or k is None:
                erros.append(f"gancho.prova.de '{pv['de']}' tem de ser UMA palavra da fala/legenda da parte {pn_}")
            elif antes + k > PALAVRAS_20S:
                erros.append(f"a prova '{pv['de']}' entra na palavra {antes + k} (~{(antes + k) / 3:.0f} s): tem de ser até a {PALAVRAS_20S}ª (~20 s)")
            elif not TEM_NUMERO.search(legenda_da(f, f["partes"][pn_ - 1])) and not ((f["partes"][pn_ - 1].get("painel") or {}).get("contador")):
                erros.append(f"a parte {pn_} da prova não tem número (na fala ou no contador)")
    checar_referencias(g.get("referencias"))
    ab = CENA.n(g.get("absolvicao") or "")
    if not ab:
        erros.append("gancho sem 'absolvicao' (o problema do espectador sem culpa: 'não é falta de estudo, ninguém te deu o mapa')")
    elif not any(ab in CENA.n(x["fala"]) for x in f["partes"][1:3]):
        erros.append("gancho.absolvicao tem de estar, igual, na fala da parte 2 ou 3 (logo depois do problema)")
    return erros


def cmd_checar(pasta):
    p, f = ficha(pasta)
    erros = []
    if len(f.get("partes") or []) != 7:
        erros.append(f"são {len(f.get('partes') or [])} partes; o padrão é 7")
    tot = fala_total(f)
    # D26 (Nei, 17/11/2026): "teto pode ficar em 900, mantendo objetivo do 620; temos que ser flexíveis com algo que não
    # vai ser o fundamental". O teto de 620 forçou frase telegráfica ("Cada agente lê tudo, fala, refaz") e a fala não
    # soou como o Nei. Objetivo 620; até 900 passa com aviso (fala natural vale mais que caber). Era 450–620 (800 com motivo).
    OBJ, TETO = FALA_OBJ, FALA_TETO
    if f.get("fala_max"):   # D29: um limite só; 149 fichas tinham 760, que o código nunca leu e as sessões obedeciam
        log(f"aviso: fala_max {f['fala_max']} é ignorado; o limite é {TETO} para toda ficha (D29)")
    if not 450 <= len(tot) <= TETO:
        if (p / "avatar/AVATAR_DE.txt").exists() or (p / "avatar/avatar.mp4").exists():   # avatar já gravado: a fala não muda
            log(f"aviso: fala com {len(tot)} caracteres (450–{TETO}), aceita porque o avatar já existe")
        else:
            erros.append(f"fala com {len(tot)} caracteres (mínimo 450, objetivo {OBJ}, teto {TETO})")
    elif len(tot) > OBJ:
        log(f"aviso: fala com {len(tot)} caracteres, acima do objetivo {OBJ} (ok até {TETO} se ficou natural; ~{len(tot) / 5.6 / 195 * 60 + 9:.0f} s com o cartão)")
    vistos = {}
    for i, x in enumerate(f["partes"], 1):   # D26: o mesmo print em duas partes deixa a tela parada e repete a mensagem
        u = (x.get("print") or {}).get("url")
        if u and u in vistos and not avatar_gravado(p):
            erros.append(f"parte {i} repete o print da parte {vistos[u]} ({u}): use outra tela (imagem, diagrama ou outra página)")
        vistos.setdefault(u, i) if u else None
        pn = x.get("painel") or {}
        if pn.get("titulo") and not pn.get("de") and not avatar_gravado(p):   # D26: quadro entrava antes da palavra
            ws = [w for w in pn["titulo"].split() if len(CENA.n(w)) > 3]
            if not any(CENA.n(w) in CENA.n(legenda_da(f, x)) for w in ws):
                erros.append(f"parte {i}: painel.titulo '{pn['titulo']}' sem 'de' e sem palavra da fala — diga em que palavra ele entra")
    f7 = f["partes"][-1]["fala"]
    if "inema ponto club" not in f7:
        erros.append("a parte 7 precisa de 'inema ponto club' (onde está; 'grátis, direto na internet' se for verdade)")
    elif not PERTENCE.search(f7.split("?")[0] if "?" in f7 else f7):   # v1.5.4: pertencimento ANTES da pergunta final
        log("aviso: parte 7 sem frase de comunidade antes da pergunta (ex.: 'toda semana tem kit novo, grátis, no inema ponto "
            "club'; PADRAO §2.4)")
    # D20 (Nei 12/11/2026): "no CTA não deve pedir para a pessoa colocar palavra ou link; deve sempre criar engajamento
    # natural". Antes o CTA fixo era "Ou me pede o link aqui nos comentários". Edição com avatar gravado só recebe aviso.
    m = CTA_PROIBIDO.search(f7) or CTA_PALAVRA.search(f7)
    for prob in ([f"a parte 7 pede palavra/link ('{m.group(0)}'): pergunta de verdade + inema ponto club (chamada.md §4)"] if m else []) \
            + ([] if "?" in f7 else ["a parte 7 sem pergunta: o fecho pergunta algo da vida/opinião da pessoa, ligado à dor/desejo"]) \
            + ([] if "pede" in [CENA.n(w) for w in f7.split()] or (f.get("cta") or {}).get("de") else
               ["cta.de: sem 'pede' na fala, diga a palavra da parte 7 onde a caixa da pergunta entra (1ª palavra da pergunta)"]):
        if avatar_gravado(p):
            log(f"aviso: {prob} — aceito porque o avatar já existe")
        else:
            erros.append(prob)
    cta = f.get("cta") or {}
    pedido_re = re.compile(r"\b(quero|me\s+manda|manda\s+o|o\s+link|passo\s+a\s+passo|eu\s+quero)\b", re.I)
    extras = [f"cta.{k} pede palavra/link ('{(CTA_PROIBIDO.search(str(cta.get(k) or '')) or CTA_PALAVRA.search(str(cta.get(k) or ''))).group(0)}')"
              for k in ("a", "b") if CTA_PROIBIDO.search(str(cta.get(k) or "")) or CTA_PALAVRA.search(str(cta.get(k) or ""))]
    if pedido_re.search(str(cta.get("comentario") or "")):
        extras.append(f"cta.comentario é pedido ('{cta['comentario']}'): o texto digitado é uma RESPOSTA de opinião/experiência (§2.3)")
    for prob in extras:
        if avatar_gravado(p):
            log(f"aviso: {prob} — aceito porque o avatar já existe")
        else:
            erros.append(prob)
    if (f.get("plano") or {}).get("nota", 0) < 8 and not avatar_gravado(p):   # avatar gravado: só remonta
        erros.append("nota de potencial < 8: troque o ângulo ou o tema (PADRAO.md §1, D15)")
    for k in (("cena",) if f.get("gancho") else ("branco", "destaque", "cena")):   # com gancho, o título é gancho.manchete
        if not (f.get("abertura") or {}).get(k):
            erros.append(f"abertura sem '{k}'")
    eg = checar_gancho(p, f)
    if eg and avatar_gravado(p):   # edição com avatar já gravado: a fala não muda (mesma regra do tamanho da fala)
        for e in eg:
            log(f"aviso (gancho v1.2, aceito porque o avatar já existe): {e}")
    else:
        erros += eg
    for i, x in enumerate(f["partes"]):
        texto = CENA.n(x.get("legenda") or x["fala"])
        if x.get("clipe"):
            cl = x["clipe"]
            if i == 0:
                erros.append("clipe na parte 1 não vale: a abertura é a capa do Codex (D24)")
            elif not Path(str(cl.get("de", ""))).expanduser().exists():
                erros.append(f"parte {i + 1}: clipe.de não existe: {cl.get('de')}")
        if i > 0 and not (x.get("clipe") or x.get("imagem") or x.get("print") or x.get("diagrama") or x.get("logos")):
            erros.append(f"parte {i + 1} sem imagem, logos, print nem diagrama")
        if x.get("avatar", "pip") not in ("meia", "pip"):
            erros.append(f"parte {i + 1}: avatar deve ser meia ou pip (a parte 1 é sempre meia)")
        dg = x.get("diagrama") or {}
        if dg and dg.get("forma", "fluxo") not in ("fluxo", "hub", "terminal", "colunas"):
            erros.append(f"parte {i + 1}: diagrama.forma deve ser fluxo, hub, terminal ou colunas")
        if dg.get("forma") == "colunas" and not (2 <= len(dg.get("nos") or []) <= 3 and all(n.get("pede") and n.get("da") for n in dg["nos"])):
            erros.append(f"parte {i + 1}: colunas pede 2 ou 3 nós, cada um com pede e da")
        if dg and not 2 <= len(dg.get("nos") or dg.get("linhas") or []) <= 6:
            erros.append(f"parte {i + 1}: diagrama com 2 a 6 nós/linhas")
        if not str(x.get("prende") or "").strip():   # D15: por que um desconhecido continua aqui
            if avatar_gravado(p):   # edição antiga com avatar gravado (Nei 05/11/2026: remontar sem tanto rigor)
                log(f"aviso: parte {i + 1} sem 'prende:', aceito porque o avatar já existe")
            else:
                erros.append(f"parte {i + 1} sem 'prende:' (por que um desconhecido para e continua nesta parte)")
        for lg in sum(([y] if "id" in y else y.get("junto", []) for y in x.get("logos") or []), []):
            try:
                pecas.logo_png(lg["id"])
            except SystemExit as e:
                erros.append(f"parte {i + 1}: {e}")
        lgs = x.get("logos") or []
        if len(lgs) > 2 and not all(lg.get("de") for lg in lgs):
            erros.append(f"parte {i + 1}: mais de 2 logos só com 'de' em cada um (uma tela por produto, troca na palavra)")
        if len(lgs) > 4:
            erros.append(f"parte {i + 1}: no máximo 4 produtos numa parte")
        pb = x.get("painel") or {}
        if bool(pb.get("contador")) + bool(pb.get("titulo") or pb.get("logo")) > 1:   # logo + valor = uma coisa (marca e número)
            erros.append(f"parte {i + 1}: embaixo só UMA coisa — titulo, contador OU logo (logo + titulo juntos valem como um) (D14)")
        if pb.get("logo"):
            try:
                pecas.logo_png(pb["logo"])
            except SystemExit as e:
                erros.append(f"parte {i + 1}: {e}")
        for no in dg.get("nos") or []:
            if no.get("logo"):
                try:
                    pecas.logo_png(no["logo"])
                except SystemExit as e:
                    erros.append(f"parte {i + 1}: {e}")
        if len((x.get("lista") or {}).get("itens") or []) > 4:
            erros.append(f"parte {i + 1}: lista com mais de 4 itens")
        if re.search(r"\d", x["fala"]):
            erros.append(f"parte {i + 1}: número em algarismo na fala (o avatar lê errado): escreva por extenso e use 'trocas'")
        pn = x.get("painel") or {}
        em = str((pn.get("contador") or {}).get("em") or "")
        if pn.get("contador") and not em.strip():   # sem 'em' a montagem cai com KeyError (ia-novembro, 20/10)
            erros.append(f"parte {i + 1}: contador sem 'em' (a palavra da fala em que o número entra)")
        if " " in em.strip():   # a montagem casa o contador com UMA palavra da legenda (fim-capitalismo, 19/10)
            erros.append(f"parte {i + 1}: contador.em '{em}' tem mais de uma palavra; use só o número (ex.: '48')")
        palavras = [pn.get("de")] + [it[0] for it in pn.get("itens", [])] + [(pn.get("contador") or {}).get("em")]
        palavras += [it[0] for it in (x.get("lista") or {}).get("itens", [])]
        palavras += [lg.get("de") for lg in x.get("logos") or []]
        palavras += [it.get("de") for it in (dg.get("nos") or dg.get("linhas") or [])] + [(dg.get("centro") or {}).get("de")]
        for w in palavras:   # todo marcador de tempo casa com UMA palavra (6 reels das formações pararam na montagem, 20/10)
            if w and " " in str(w).strip() and str(w) != em:
                erros.append(f"parte {i + 1}: marcador '{w}' (de/itens) tem mais de uma palavra; use uma só (ex.: o número)")
        leg = x.get("legenda") or x["fala"]
        for a, b in {**TROCAS_PADRAO, **(f.get("trocas") or {})}.items():
            leg = leg.replace(a, b)
        for w in filter(None, palavras):
            if CENA.n(w) not in CENA.n(leg):
                erros.append(f"parte {i + 1}: '{w}' do painel/diagrama não está na fala/legenda")
    pa = (f.get("ritmo") or {}).get("pausa_antes")   # a máxima (padrão: 1ª palavra da parte 6); pausa de ~0,75 s antes dela
    if pa:
        pn_, de_ = (pa.get("parte", 6), pa.get("de")) if isinstance(pa, dict) else (6, pa)
        if not 2 <= int(pn_) <= len(f["partes"]):
            erros.append(f"ritmo.pausa_antes: parte {pn_} não existe")
        elif de_ and (" " in str(de_).strip() or CENA.n(de_) not in CENA.n(f["partes"][int(pn_) - 1]["fala"])):
            erros.append(f"ritmo.pausa_antes: '{de_}' tem de ser UMA palavra da fala da parte {pn_}")
    if not any(x.get("print") for x in f["partes"]):
        erros.append("nenhum print real (PADRAO.md: pelo menos 1)")
    if erros:
        falha("\n  - " + "\n  - ".join(erros))
    log(f"ficha OK: 7 partes, {len(tot)} caracteres, plano nota {f['plano']['nota']}")


FALA_OBJ, FALA_TETO = 620, 900   # D26; D29: o teto é este para toda ficha


def plano_aprovado(c):
    """D15 calibrado (21/10/2026): sem bloqueios objetivos E gancho ≥ 8 E média ≥ 7,5 E nenhuma parte < 6.
    (o 1º desenho, gancho ≥ 9 e todas ≥ 8, não convergiu: o crítico oscila ±1 e sempre acha algo — ia-novembro-v2, 8 rodadas)"""
    n = c["notas"]
    return not c.get("bloqueios") and n[0] >= 8 and sum(n) / len(n) >= 7.5 and min(n) >= 6


def plano_serve(c):
    """D29 (Nei, 18/11/2026): depois de 3 rodadas segue, marcada como sugestão, a versão sem bloqueio com gancho ≥ 7,
    média ≥ 7,5 e nenhuma parte < 6. O resto para para o Nei."""
    n = c["notas"]
    return not c.get("bloqueios") and n[0] >= 7 and sum(n) / len(n) >= 7.5 and min(n) >= 6


def orcamento_fala(f):
    tot = len(fala_total(f)); sobra = max(FALA_TETO - tot, 0)
    return (f"\n\nORÇAMENTO DE TAMANHO DESTA FICHA: a fala soma {tot} caracteres; objetivo {FALA_OBJ}, teto único {FALA_TETO} "
            f"(ignore `fala_max`, se houver). Somando todas as reescritas de fala que você puser em `melhorar`, o acréscimo "
            f"não pode passar de {sobra} caracteres. Sem folga, cada reescrita tem no máximo o tamanho da fala que troca.")


def cmd_plano(pasta):
    """D15 (Nei, 20/10/2026): "isso prende alguém, isso engaja alguém? validar as 7 etapas, o objetivo é ser viral".
    Crítico (producao/ia.yaml: critico_plano) dá nota por parte e lista bloqueios objetivos; regra em plano_aprovado().
    D29: quem decide se há nova crítica é producao/rodadas_critico.py (aprovado fica aprovado, teto de 3 rodadas, saída
    marcada); cada rodada fica em plano-criticas.jsonl e a ficha julgada em plano-rodadas/."""
    p, f = ficha(pasta)
    sys.path.insert(0, str(R / "producao"))
    import rodadas_critico as RC

    def criticar():
        # 17/11/2026: motor, modelo e esforço vêm de producao/ia.yaml (etapa critico_plano), com trava de cota e
        # reserva declarada. A ficha vai anexada ao pedido (texto puro, serve para Claude ou Codex).
        # R7X_CRITICO=codex (VPS só com Codex, 25/10/2026) continua valendo: põe o Codex primeiro.
        from ia_motor import executar, CotaEsgotada
        pedido = (R / "producao/critico-plano.md").read_text() + orcamento_fala(f) + banco_chamadas()
        regra = Path.home() / "projetos/inema-design/regras/chamada.md"
        anexos = [p / "ficha.yaml"] + ([regra] if regra.is_file() else [])
        try:
            res = executar("critico_plano", pedido, p, arquivos=anexos, preferir=os.environ.get("R7X_CRITICO") or None)
        except CotaEsgotada as e:
            falha(f"crítico do plano sem cota: {e}. NÃO reescreva a ficha: o plano não foi julgado; rode de novo depois.")
        except Exception as e:
            falha(f"crítico do plano não rodou: {str(e)[:200]}")
        try:
            c = json.loads(res[res.index("{"): res.rindex("}") + 1])
            c["notas"] = [int(x["nota"]) for x in sorted(c["partes"], key=lambda x: x["n"])]
            assert len(c["notas"]) == 7
        except Exception as e:
            falha(f"crítico do plano não respondeu direito: {str(e)[:200]}")
        return c

    gn = f.get("gancho") or {}
    textos = [str(gn.get("prova") or "")]
    for x in f["partes"]:
        textos += [str(x.get("legenda") or ""), json.dumps(x.get("painel") or {}, ensure_ascii=False),
                   json.dumps(x.get("lista") or {}, ensure_ascii=False)]
    nuc = RC.nucleo([x["fala"] for x in f["partes"]], gn.get("manchete") or "", textos)
    try:
        c, notas = RC.portao(p / "ficha.yaml", p / "plano-critica.json", p / "plano-criticas.jsonl", p / "plano-rodadas", nuc,
                             plano_aprovado, plano_serve, criticar, extra=os.environ.get("CRITICO_RODADA_EXTRA") == "1")
    except RC.Parado as e:
        falha(f"plano parado: {e}")
    n = c["notas"]
    log("plano: notas " + " · ".join(f"{i + 1}:{x}" for i, x in enumerate(n)) + f" (média {sum(n) / 7:.1f})"
        + (f" · bloqueios: {len(c['bloqueios'])}" if c.get("bloqueios") else "") + f" — {c.get('resumo', '')}")
    for nota in notas:
        log("plano:", nota)
    if c.get("saida") == "sugestao":
        log("plano SEGUE COM SUGESTÕES (D29): 3 rodadas sem aprovação, sem bloqueio e dentro da régua mínima")
        return c
    if not plano_aprovado(c):
        itens = [f"BLOQUEIO: {b}" for b in c.get("bloqueios") or []]
        itens += [f"parte {x['n']} ({x['nota']}): {x.get('melhorar') or x.get('porque')}" for x in c["partes"] if x.get("melhorar")]
        falha("plano não passou (D15: sem bloqueios, gancho ≥ 8, média ≥ 7,5, nenhuma < 6) — reescreva:\n  - " + "\n  - ".join(itens))
    log("plano aprovado")
    return c


def avatar_enviar(pasta):
    """manda a fala ao estúdio do HeyGen (fila/trava do estúdio) e grava avatar/video_id.txt; não espera o render"""
    p, f = ficha(pasta); av = p / "avatar"; av.mkdir(exist_ok=True)
    if (av / "avatar.mp4").exists() or (av / "video_id.txt").exists():
        return
    if not (av / "APROVADO_HEYGEN").exists():
        falha("falta avatar/APROVADO_HEYGEN (o HeyGen só roda com o OK do Nei para esta produção)")
    cmd_checar(pasta); cmd_plano(pasta)                 # D15: só grava avatar de roteiro que prende
    falas(p, f)
    (av / "fala.txt").write_text(fala_total(f) + "\n")
    with open(av / "studio.log", "w") as lg:
        subprocess.run(["node", HEYGEN_ENVIAR, "--titulo", f"R7X-{p.name}" + (f"-{(av / 'ESTUDIO_SUFIXO.txt').read_text().strip()}" if (av / 'ESTUDIO_SUFIXO.txt').exists() else ""), "--fala-arquivo", av / "fala.txt",
                        "--perfil", PERFIL, "--template", TEMPLATE_HEYGEN], cwd=HEYGEN_DIR, env=dict(os.environ, DISPLAY=TELA),
                       stdout=lg, stderr=subprocess.STDOUT, timeout=12000)
    s = (av / "studio.log").read_text()
    if "COTA_DIARIA" in s:  # código 5 do robô (20/12/2026): cota do estúdio esgotada, nada gerado
        falha("cota diária do estúdio HeyGen esgotada: nada foi gerado; o vigia heygen-cota avisa 🟥 no v3 quando voltar, aí religar o avatar")
    if "ERRO:" in s:
        falha("estúdio: " + s[s.index("ERRO:"):][:200] + "  (sessão caiu? abra o login na tela do Nei — README §HeyGen)")
    m = re.search(r"create-v4/([0-9a-f]{32})", s)
    if not m:
        falha("estúdio não devolveu o id (avatar/studio.log)")
    (av / "video_id.txt").write_text(m.group(1))
    log("avatar enviado ao estúdio:", m.group(1))


def avatar_conferir(pasta, minutos=0.02):
    """confere o avatar no HeyGen (leitura) e baixa se pronto → 'pronto' | 'processando'; erro do HeyGen = falha.
    minutos=0.02 = uma conferência só (para a produção); o fazer manual espera até 290 min."""
    av = Path(pasta).resolve() / "avatar"  # absoluto: o node roda em heygen/ (22/10: caminho relativo travou o hackers-atacam)
    if (av / "avatar.mp4").exists():
        return "pronto"
    r = subprocess.run(["node", HEYGEN_BAIXAR, "--id", (av / "video_id.txt").read_text().strip(),
                        "--saida", av / "avatar.mp4", "--minutos", str(minutos), "--intervalo", "1" if minutos < 1 else "60"],
                       cwd=HEYGEN_DIR, capture_output=True, text=True, timeout=int(minutos * 60) + 1200)
    if r.returncode == 0:
        return "pronto"
    if r.returncode == 4:
        return "processando"
    falha("avatar no HeyGen: " + (r.stdout + r.stderr)[-300:])


def cmd_avatar(pasta, de=None):
    p, f = ficha(pasta); av = p / "avatar"; av.mkdir(exist_ok=True)
    falas(p, f)
    if de:
        shutil.copy(de, av / "avatar.mp4")
        (av / "APROVADO_HEYGEN").write_text(f"Reaproveita o avatar {de} (nenhuma geração nova no HeyGen).\n")
        log("avatar reaproveitado de", de)
    elif not (av / "avatar.mp4").exists():
        if not (av / "APROVADO_HEYGEN").exists():
            falha("falta avatar/APROVADO_HEYGEN (o HeyGen só roda com o OK do Nei para esta produção)")
        avatar_enviar(pasta)
        if avatar_conferir(pasta, minutos=290) != "pronto":
            falha("download do avatar: tempo esgotado esperando o HeyGen")
    d, sem = RT.retempo(p)
    log(f"avatar {d:.1f} s · fala × roteiro {sem:.0%}")
    if sem < 0.90:
        falha(f"o avatar não fala o roteiro ({sem:.0%} < 90%)")
    log_ritmo(RITMO.aplicar(p, f))


def log_ritmo(r):
    if r:
        pz = r.get("pausa") or {}
        log(f"ritmo: {r['wpm_heygen']:.0f} → {r['wpm']:.0f} palavras/min (×{r['k']}) · pausa {pz.get('inserida', 0):.2f} s antes da máxima "
            f"({pz.get('fala')}) · cartão {r['cauda']:.1f} s depois da última palavra · {r['duracao']:.1f} s")


def cmd_imagens(pasta):
    p, f = ficha(pasta)
    capa, prints = p / "capa", p / "prints"; capa.mkdir(exist_ok=True); prints.mkdir(exist_ok=True)
    pecas.preto(capa / "preto.png")
    a, g = f["abertura"], f.get("gancho")
    if g:   # v1.2.0: a manchete do gancho (≤ 6 palavras, uma em amarelo) + o objeto com dano; é a capa, legível no quadro 0
        linhas = [f"1. abertura.png — capa de impacto (é a capa do vídeo: tem de funcionar parada, num relance): {a['cena']}. "
                  f"O objeto-metáfora com dano ou ameaça, grande e nítido: {g['objeto']}. "
                  f"Manchete ESCRITA DENTRO da arte, em CAIXA ALTA, português, fonte bold sem serifa bem grossa, enorme, em 1 a 3 linhas: "
                  f"\"{g['manchete']}\" — tudo em branco, MENOS a palavra \"{g['destaque']}\", em amarelo #FACC15. "
                  # v1.8.7: no gancho o avatar ocupa a metade de baixo e a legenda fica logo acima dela; com a cena em 33–62% a
                  # avalanche do lives3 sumiu atrás do rosto (17/11/2026). Manchete e cena cabem nos 40% de cima.
                  + (CAPA_CHEIA if a.get("layout") == "cheia" else CAPA_MEIA) +
                  "Contraste alto: letra legível em miniatura. "
                  f"Confira a grafia exata, com acentos; nenhuma outra palavra na imagem. {CHOQUE}"]
    else:
        linhas = [f"1. abertura.png — capa de impacto: {a['cena']}. Texto ESCRITO DENTRO da arte, grande, em português, fonte bold sem "
                  f"serifa: no topo, branco, \"{a['branco']}\"; logo abaixo, maior, em {COR.get(a.get('cor', 'amarelo'), a.get('cor'))}, "
                  f"\"{a['destaque']}\". Todo o texto na METADE DE CIMA da imagem; a metade de baixo sem texto. Confira a grafia exata, com acentos."]
    nome = {}                                            # D13: parte com logos → o Codex faz só o fundo, o logo real é colado
    for i, x in enumerate(f["partes"][1:], 2):
        if x.get("imagem"):
            nome[i] = f"p{i}-fundo.png" if x.get("logos") else f"p{i}.png"
            extra = (" Deixe o CENTRO da metade de cima vazio e escuro (um logo será colocado ali depois): nenhum logo, nenhum texto,"
                     " nenhum objeto no centro; o impacto vem da luz e do cenário em volta.") if x.get("logos") else ""
            linhas.append(f"{len(linhas) + 1}. {nome[i]} — {x['imagem']}.{extra}")
    falta = [n for n in ["abertura.png"] + list(nome.values()) if not (capa / n).exists()]
    # só as que faltam: com a lista inteira o Codex refazia todas e trocava a abertura aprovada (musk, 21/10/2026)
    linhas = [l for l in linhas if l.split(" — ")[0].split(". ", 1)[1] in falta]
    pedido = (f"Gere {len(linhas)} imagens com a ferramenta de geração de imagem (image_gen) e salve nesta pasta, em PNG, formato RETRATO 9:16 "
              f"(o maior tamanho vertical disponível). {ESTILO}\n\n" + "\n".join(linhas) +
              "\n\nSalve cada arquivo EXATAMENTE como o image_gen gerou (cópia byte a byte): NÃO redimensione, NÃO recorte, NÃO converta "
              "nem edite; o r7ex ajusta o tamanho depois (a capa só passa se for idêntica ao arquivo de generated_images). "
              "Não mexa em nenhum outro arquivo da pasta. Ao final, liste os arquivos salvos.\n")
    (capa / "pedido.txt").write_text(pedido)
    if falta:
        log(f"Codex: {len(falta)} imagem(ns)…")
        with open(capa / "codex.log", "w") as lg:
            try:
                subprocess.run(["codex", "exec", "--skip-git-repo-check", "--dangerously-bypass-approvals-and-sandbox"], input=pedido, text=True,
                               cwd=capa, stdout=lg, stderr=subprocess.STDOUT, timeout=2700)
            except subprocess.TimeoutExpired:
                log("Codex passou de 45 min; sigo com o que ele salvou")
        for i, n in nome.items():   # a abertura (manchete desenhada, D24) não tem reserva: sem ela o reel já para
            if n in falta and not (capa / n).exists() and (capa / "abertura.png").exists():
                reserva_imagem(f["partes"][i - 1], capa / n)
    if "abertura.png" in falta and (capa / "abertura.png").exists() and not prova_codex(capa / "abertura.png", linhas[0]):
        falha("capa/abertura.png não é cópia de uma imagem do Codex image_gen (generated_images); apague e rode de novo")
    for n in ["abertura.png"] + list(nome.values()):
        if not (capa / n).exists():
            falha(f"o Codex não gerou capa/{n} (capa/codex.log)")
        pecas.vertical(capa / n)
    pecas.abertura(capa / "abertura.png")
    for i, x in enumerate(f["partes"], 1):
        if x.get("logos"):
            fundo = capa / f"p{i}-fundo.png" if x.get("imagem") else None
            if len(x["logos"]) > 1 and all(lg.get("de") for lg in x["logos"]):   # uma tela por produto
                for k, lg in enumerate(x["logos"], 1):   # {"de", "junto": [2 logos]} = dois logos na mesma tela
                    pecas.logo_card(lg.get("junto") or [lg], capa / f"p{i}-{k}.png", fundo)
            else:
                pecas.logo_card(x["logos"], capa / f"p{i}.png", fundo)
        if (x.get("painel") or {}).get("logo"):
            pecas.logo_solto(x["painel"]["logo"], capa / f"logo-{x['painel']['logo']}.png")
        for no in (x.get("diagrama") or {}).get("nos") or []:   # logo real no nó do diagrama (28/10/2026)
            if no.get("logo"):
                pecas.logo_solto(no["logo"], capa / f"logo-{no['logo']}.png")
    for i, x in enumerate(f["partes"], 1):
        if x.get("print"):
            raw = prints / f"raw-p{i}.png"
            if not raw.exists():
                pecas.screenshot(x["print"]["url"], raw)
            from PIL import Image, ImageStat
            if ImageStat.Stat(Image.open(raw).convert("L")).stddev[0] < 8:   # print todo preto (skills15, 19/10)
                raw.rename(raw.with_name(raw.stem + "-vazio.png"))
                falha(f"print da parte {i} saiu vazio (página sem conteúdo no headless? tire âncora #…): {x['print']['url']}")
            pecas.print_card(raw, prints / f"p{i}-c.png")
    for i, x in enumerate(f["partes"], 1):               # 1.14.9: clipe: {de: <mp4>, ini: s, dur: s, selo?} → quadros a 30 fps
        if x.get("clipe"):
            cl, d = x["clipe"], p / f"clipes/p{i}"
            if not (d / "0001.jpg").exists():
                d.mkdir(parents=True, exist_ok=True)
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(cl.get("ini", 0)), "-t", str(cl.get("dur", 6)), "-i",
                                str(Path(cl["de"]).expanduser()), "-vf", "fps=30,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
                                "-q:v", "3", str(d / "%04d.jpg")], check=True)
            if not (d / "0001.jpg").exists():
                falha(f"clipe da parte {i} saiu vazio: confira clipe.ini/dur")
    log("imagens OK — LEIA capa/abertura.png e confira a grafia do título antes do render")


def cmd_cena(pasta):
    p, f = ficha(pasta)
    fl = falas(p, f)
    t = p / "avatar/tempos.json"
    if not t.exists() or t.stat().st_mtime < (p / "avatar/avatar.mp4").stat().st_mtime:
        d, sem = RT.retempo(p); log(f"retempo {d:.1f} s · {sem:.0%}")
    log_ritmo(RITMO.aplicar(p, f))                      # edição antiga também ganha o ritmo novo, sem novo avatar
    dur, nt, npn, nl = CENA.montar(p, f, fl)
    log(f"cena.js ok: {dur} s · {nt} telas · {npn} painéis · {nl} blocos de legenda")


def cmd_render(pasta):
    p, f = ficha(pasta)
    if f.get("gancho") and not (p / "capa/abertura.codex.json").exists() and os.environ.get("R7X_CAPA_ANTIGA") != "1":
        falha("capa/abertura.png sem prova do Codex (capa/abertura.codex.json): a abertura chocante sai só pelo "
              "`r7ex.py imagens` (v1.8.6). Edição antiga anterior à regra: R7X_CAPA_ANTIGA=1")
    env = dict(os.environ, DISPLAY=TELA, GEO="geo-br.js", LAYOUT="canto", MUSICA=str(R / "assets/trilha.mp3"))
    with open(p / "build-render.log", "w") as lg:
        r = subprocess.run(["bash", R / "motor/compor_avatar.sh", p, p / "video.mp4"], cwd=R, env=env, stdout=lg, stderr=subprocess.STDOUT,
                           timeout=3600)
    if r.returncode:
        txt = (p / "build-render.log").read_text()       # a linha do erro, não o fim do traceback (20/10/2026)
        chave = [l.strip() for l in txt.splitlines() if re.search(r"Error|Timeout|exceeded|NO_MEMORY|failed", l)]
        falha("render: " + (" | ".join(chave[:2]) if chave else txt[-400:]))
    d = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p / "video.mp4"]))
    lufs = re.findall(r"I:\s+(-?[\d.]+) LUFS", subprocess.run(["ffmpeg", "-nostats", "-i", p / "video.mp4", "-af", "ebur128", "-f", "null", "-"],
                                                            capture_output=True, text=True).stderr)
    log(f"vídeo {p / 'video.mp4'} · {d:.1f} s · {lufs[-1] if lufs else '?'} LUFS")
    if d >= 60:
        falha(f"{d:.0f} s: short passa de 1 min")


def conferir_montagem(p, f, v, d):
    """D26 (Nei, 17/11/2026): portão determinístico do vídeo pronto, porque a folha de 12 quadros não mostra velocidade,
    rosto congelado nem a ordem do fecho (o revisor aprovou o enxame v2 com os três defeitos). Devolve a lista de erros."""
    erros = []
    rj = p / "avatar/ritmo.json"
    r = json.loads(rj.read_text()) if rj.exists() else {}
    if r and (r.get("k", 1) != 1 or (r.get("pausa") or {}).get("inserida")) and not (f.get("ritmo") or {}).get("pausa_congelada"):
        erros.append(f"avatar esticado/pausa congelada (ritmo k={r.get('k')}, pausa {(r.get('pausa') or {}).get('inserida')}): "
                     "rode `r7ex.py cena` de novo (ritmo v2 fala na velocidade natural)")
    ult = r.get("ultima_palavra") or d
    out = subprocess.run(["ffmpeg", "-v", "info", "-t", f"{ult + .3:.2f}", "-i", v, "-vf",
                          "crop=400:453:640:1290,freezedetect=n=0.002:d=1.2", "-an", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    for m in re.finditer(r"freeze_start: ([\d.]+)", out):
        if float(m.group(1)) > 0.5:
            erros.append(f"rosto parado a partir de {float(m.group(1)):.1f} s (nada de quadro congelado com o Nei na tela)")
    cj = p / "cena.js"
    if cj.exists():
        C = json.loads(cj.read_text().split("=", 1)[1].rstrip().rstrip(";"))
        c = C.get("cta") or {}
        if c.get("fala_fim") is not None and f["partes"][-1]["fala"].rstrip().endswith("?") and c["ini"] < c["fala_fim"]:
            erros.append(f"o cartão da pergunta entra em {c['ini']:.1f} s, antes de o Nei terminar a pergunta ({c['fala_fim']:.1f} s)")
    if d > 60:
        log(f"aviso: vídeo com {d:.0f} s (passa de 1 min): enxugue a fala ou a cauda (ritmo.cauda)")
    return erros


def cmd_revisar(pasta):
    p, f = ficha(pasta); v = p / "video.mp4"; b = p / "build"; b.mkdir(exist_ok=True)
    d = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", v]))
    em = conferir_montagem(p, f, v, d)
    if em:
        falha("montagem reprovada (D26):\n  - " + "\n  - ".join(em))
    # v1.2.0: com gancho, os 3 primeiros quadros são a capa (0 s) e os dois cortes (1 s, 2 s), para o revisor ver a troca
    ts = ([0.05, 1.2, 2.2] if f.get("gancho") else [0.2, 1.5, 3.5]) + [round(5 + (d - 6) * i / 8, 2) for i in range(9)]
    qs = []
    for k, t in enumerate(ts):
        q = b / f"q{k:02d}.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", v, "-frames:v", "1", "-vf",
                        f"scale=300:-1,drawtext=text='{t}':x=6:y=6:fontsize=20:fontcolor=white:box=1:boxcolor=black@0.6", q], check=True)
        qs.append(q)
    lay = "|".join(f"{(i % 6) * 300}_{(i // 6) * 533}" for i in range(12))
    subprocess.run(["ffmpeg", "-v", "error", "-y", *sum((["-i", q] for q in qs), []), "-filter_complex", f"xstack=inputs=12:layout={lay}",
                    b / "folha.jpg"], check=True)
    log("folha", b / "folha.jpg", "— leia antes de enviar: título certo, nada cobrindo nada, prints legíveis")


def cmd_enviar(pasta):
    p, f = ficha(pasta)
    leg = f"r7ex · {f['tema']}" + (f" · {f['publicar']['titulo']}" if f.get("publicar") else "")
    if os.environ.get("R7X_BOT_ENV"):   # outro bot (VPS da Tiza: @tizaccbot), token lido desse .env
        subprocess.run(["python3", R / "ferramentas/enviar_telegram.py", p / "video.mp4", leg, "--env", os.environ["R7X_BOT_ENV"]]
                       + (["--chat", os.environ["R7X_BOT_CHAT"]] if os.environ.get("R7X_BOT_CHAT") else []), check=True, timeout=900)
        return
    subprocess.run(["node", R / "bin/enviar_bot_v3.mjs", p / "video.mp4", leg], check=True, timeout=600)


def cmd_fila(pasta):
    if os.environ.get("R7X_SEM_FILA"):
        falha("fila do canal desligada nesta máquina (R7X_SEM_FILA): nada vai para o YouTube daqui")
    p, f = ficha(pasta); pub = f["publicar"]
    if pub.get("so_v3"):
        falha("ficha de teste (publicar.so_v3: true): vai só ao v3, não entra na fila do canal")
    subprocess.run(["python3", R / "fila/fila.py", "--add", p / "video.mp4", "--nome", f["tema"], "--titulo", pub["titulo"],
                    "--contexto", pub["contexto"], "--canal", pub.get("fila", "lives7")]
                   + (["--playlist", pub["playlist"]] if pub.get("playlist") else []), check=True)


def cmd_fazer(pasta, de=None):
    cmd_checar(pasta)
    arq = Path(pasta) / "avatar/AVATAR_DE.txt"          # avatar a reaproveitar, anotado na pasta (refazer com o mesmo avatar)
    if not de and arq.exists() and not (Path(pasta) / "avatar/avatar.mp4").exists():
        de = arq.read_text().strip()
    with cf.ThreadPoolExecutor(2) as ex:
        a = ex.submit(cmd_imagens, pasta); b = ex.submit(cmd_avatar, pasta, de)
        a.result(); b.result()
    cmd_cena(pasta); cmd_render(pasta); cmd_revisar(pasta)
    log("Terminei: reel pronto — leia build/folha.jpg; depois `enviar` e `fila`")


def main(a):
    if len(a) < 2:
        sys.exit(__doc__)
    de = a[a.index("--de") + 1] if "--de" in a else None
    c = {"novo": cmd_novo, "checar": cmd_checar, "plano": cmd_plano, "imagens": cmd_imagens, "cena": cmd_cena, "render": cmd_render,
         "revisar": cmd_revisar, "enviar": cmd_enviar, "fila": cmd_fila}
    if a[0] == "avatar":
        cmd_avatar(a[1], de)
    elif a[0] == "fazer":
        cmd_fazer(a[1], de)
    elif a[0] == "avatar-enviar":
        avatar_enviar(a[1])
    elif a[0] == "avatar-conferir":
        print(avatar_conferir(a[1]))
    elif a[0] in c:
        c[a[0]](a[1])
    else:
        sys.exit(__doc__)



def banco_chamadas():
    """Nei, 01/12/2026 (trava 1): o crítico lê o banco de chamadas (Regra da manchete, aprovadas e reprovadas)."""
    b = Path.home() / "projetos/inema-design/regras/banco-chamadas.md"
    if not b.exists():
        return ""
    return ("\n\nBANCO DE CHAMADAS DO NEI (o gosto dele). A manchete do quadro 0 tem de passar na 'Regra da manchete': "
            "produto ou ator com nome + o que faz com a pessoa, entendida por um leigo em 1 s, sem metáfora "
            "('rachadura', 'no escuro'). Manchete parecida com uma reprovada = gancho com nota ≤ 6 e bloqueio.\n"
            + b.read_text()[:9000])

if __name__ == "__main__":
    main(sys.argv[1:])

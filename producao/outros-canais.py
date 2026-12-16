#!/usr/bin/env python3
"""Põe o video.mp4 já revisado de uma edição também na fila de outros canais (Nei, 16/12/2026: "lives11 lives3 lives1 lives4").
Uso: outros-canais.py <pasta> <canal> [<canal>...]   — só aceita edição em `na_fila`; repetir não duplica."""
import json, os, subprocess, sys
from pathlib import Path
import yaml
R = Path(__file__).resolve().parent.parent
p = Path(sys.argv[1]).resolve()
est = json.loads((R / "producao/estado.json").read_text()).get(str(p), {}).get("estado")
if est != "na_fila":
    sys.exit(f"{p.name} está em '{est}', não em na_fila: nada enviado")
f = yaml.safe_load((p / "ficha.yaml").read_text()); pub = f["publicar"]
erro = 0
for c in sys.argv[2:]:
    arq = p / f"video-{c}.mp4"
    if any(x["arquivo"] == str(arq) for x in json.loads((R / "fila/fila.json").read_text())):
        print(f"{c}: já estava na fila"); continue
    if not arq.exists():
        os.link(p / "video.mp4", arq)   # a fila recusa o mesmo caminho duas vezes; o link não ocupa espaço
    r = subprocess.run([sys.executable, str(R / "fila/fila.py"), "--add", str(arq), "--nome", f["tema"], "--contexto", pub["contexto"],
                        "--titulo", pub["titulo"], "--canal", c], capture_output=True, text=True)
    print(f"{c}: {(r.stdout + r.stderr).strip()[-300:]}"); erro |= r.returncode
    it = next((x for x in json.loads((R / "fila/fila.json").read_text()) if x["arquivo"] == str(arq)), {})
    erro |= it.get("estado") != "movido_x3"
sys.exit(int(bool(erro)))

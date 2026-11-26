import json, csv, io, re
from datetime import date, datetime
from zoneinfo import ZoneInfo
from decimal import Decimal
B = "case-candidato/dados/"  # rodar a partir da raiz do projeto
SP = ZoneInfo("America/Sao_Paulo")
dig = lambda s: re.sub(r"\D", "", s or "")

def dia_brasilia(s):
    if "T" not in s: return date.fromisoformat(s)
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(SP).date()
def prazo(d):
    return date(d.year + (1 if (d.month, d.day) <= (4, 2) else 2), 12, 31)

print("== prazo (hub x regra)")
hub = list(csv.DictReader(open(B + "hub.csv", encoding="utf-8")))
for i, r in enumerate(hub, start=2):
    d = dia_brasilia(r["apresentado_em"]); p = prazo(d)
    utc = r["apresentado_em"].endswith("Z")
    print(f"hub.csv:{i}", r["processo"], r["apresentado_em"], "dia BRT", d, "correto", p, "hub", r["prazo_pagamento"],
          "OK" if str(p) == r["prazo_pagamento"] else f"ERRADO ({(date.fromisoformat(r['prazo_pagamento'])-p).days:+d} dias)")
for a in json.load(open(B + "apresentacoes.json", encoding="utf-8")):
    print("apres", a["processo"], a["apresentado_em"], "->", dia_brasilia(a["apresentado_em"]), prazo(dia_brasilia(a["apresentado_em"])))
print("dias de hoje (2026-11-26) ate 2026-12-31:", (date(2026,12,31)-date(2026,11,26)).days)

print("== tribunal")
raw = open(B + "tribunal.csv", "rb").read()
try: raw.decode("utf-8"); print("utf-8 ok")
except UnicodeDecodeError as e: print("utf-8 falha:", e)
trib = list(csv.DictReader(io.StringIO(raw.decode("cp1252")), delimiter=";"))
for i, r in enumerate(trib, start=2): print(f"tribunal.csv:{i}", r)

print("== pagamentos: linha de cada objeto")
txt = open(B + "pagamentos.json", encoding="utf-8").read().splitlines()
starts = [i+1 for i, l in enumerate(txt) if l.strip() == "{"]
ev = json.load(open(B + "pagamentos.json", encoding="utf-8"))
for k, (e, ln) in enumerate(zip(ev, starts), 1):
    print(k, f"L{ln}", e["evento_id"], repr(e["processo"]), repr(e["valor"]), e["data_pagamento"], e["tipo"], e["atualizado_em"])
print("range atualizado_em", min(e["atualizado_em"] for e in ev), max(e["atualizado_em"] for e in ev))

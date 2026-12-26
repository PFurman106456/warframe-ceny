"""Udaje API warframe.market, zeby przetestowac zbieracz bez internetu. Ceny sa zmyslone."""
import json, random, sys
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
def it(n, tags, **k):
    return {"id": n, "slug": n.lower().replace(" ", "_"), "tags": tags, "i18n": {"en": {"name": n}}, **k}
ITEMS = [it(f"Test {x} Prime Set", ["set", "prime", "warframe"]) for x in ("Alfa", "Beta", "Gamma", "Delta", "Epsilon", "Omega")]
ITEMS += [it(f"Test {x} Prime Blade", ["component", "weapon", "prime"]) for x in ("Alfa", "Beta")]
ITEMS += [it("Test Mod", ["mod", "rare"], maxRank=10), it("Test Riven", ["mod", "riven_mod"], subtypes=["unrevealed", "revealed"]),
          it("Test Arcane", ["arcane_enhancement"], maxRank=5), it("Test Relic", ["relic"]), it("Test Zepsuty", ["mod"])]
def o(i, p, st="ingame", typ="sell", **k):
    return {"id": str(i), "type": typ, "platinum": p, "quantity": 1, "visible": True, "user": {"id": f"u{i}", "status": st}, **k}
def oferty(slug, r):
    if slug == "test_mod":  # wynik do sprawdzenia recznie: ranga 0 -> 12, ranga 10 -> 80
        return [o(1, 1, "offline", rank=0), o(2, 10, rank=0), o(3, 11, rank=0), o(4, 12, "online", rank=0), o(5, 13, rank=0),
                o(6, 9999, rank=0), o(7, 9999, rank=0), o(2, 500, rank=0), o(8, 2, "invisible", rank=0), o(9, 3, rank=0, visible=False),
                o(10, 4, rank=0, perTrade=6), o(11, 5, rank=5), o(12, 70, rank=10), o(13, 90, rank=10),
                o(14, 8, typ="buy", rank=0), o(15, 9, "offline", "buy", rank=0)]
    baza = 20 + sum(map(ord, slug)) % 180
    extra = [{"subtype": "unrevealed"}, {"subtype": "revealed"}] if "riven" in slug else [{"rank": 0}, {"rank": 5}] if "arcane" in slug else [{}]
    return [x for j, e in enumerate(extra) for x in [o(j*100+i, int(baza*(1+j*4)*r.uniform(.95, 1.3)), r.choice(["ingame", "online", "offline"]), **e) for i in range(20)] + [o(j*100+50, int(baza*.8), typ="buy", **e)]]
def statystyki(slug):
    if slug == "test_arcane": return []
    baza = 18 + sum(map(ord, slug)) % 180
    w = []
    for i in range(1, 90):
        d = (date.today() - timedelta(days=i)).isoformat() + "T00:00:00.000+00:00"
        if slug == "test_mod":  # ostatni tydzien 12, poprzedni 10, wczesniej 8
            w += [{"datetime": d, "median": 12 if i < 8 else 10 if i < 15 else 8, "volume": 2, "mod_rank": 0},
                  {"datetime": d, "median": 999, "volume": 1, "mod_rank": 5}]
        elif "riven" in slug: w += [{"datetime": d, "median": baza, "volume": 1, "subtype": x} for x in ("unrevealed", "revealed")]
        else: w.append({"datetime": d, "median": round(baza * (1 + (sum(map(ord, slug)) % 5 - 2) * i / 250) * S.uniform(.95, 1.05), 1), "volume": S.randint(1, 40)})
    return w
S = random.Random(7)
R = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
class H(BaseHTTPRequestHandler):
    def do_GET(s):
        if s.path.startswith("/v1/items/"):
            slug = s.path.split("/")[3]
            s.send_response(200); s.end_headers()
            return s.wfile.write(json.dumps({"payload": {"statistics_closed": {"48hours": [], "90days": statystyki(slug)}}}).encode())
        p = s.path.removeprefix("/v2")
        if p == "/items": kod, d = 200, ITEMS
        elif "zepsuty" in p: kod, d = 404, None
        else: kod, d = 200, oferty(p.rsplit("/", 1)[1], R)
        s.send_response(kod); s.end_headers(); s.wfile.write(json.dumps({"apiVersion": "test", "data": d, "error": None}).encode())
    def log_message(s, *a): pass
if __name__ == "__main__":
    HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()

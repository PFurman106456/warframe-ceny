"""Zbiera z warframe.market oferty i historie sprzedazy, zapisuje je dla strony.

Uruchomienie:  python zbieracz.py            (wszystkie przedmioty)
               python zbieracz.py --limit 50 (szybka proba)
"""
import argparse
import json
import os
import statistics
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

# ---- Ustawienia, ktore mozesz zmieniac -------------------------------------
PLATFORMA = "pc"
CROSSPLAY = False          # True doliczy oferty graczy z konsol
ILE_OFERT = 5              # mediana z tylu najtanszych ofert
MIN_DO_HISTORII = 3        # przy mniejszej liczbie sprzedajacych nie zapisuje dnia
MIN_SPRZEDANYCH = 3        # tyle sztuk w tygodniu, zeby liczyc cene sprzedazy
DNI_HISTORII = 365
ODSTEP = 0.4               # sekundy miedzy zapytaniami (limit API to 3 na sekunde)
# ----------------------------------------------------------------------------

SERWER = os.environ.get("WFM_API", "https://api.warframe.market")
REPO = os.environ.get("GITHUB_REPOSITORY", "PFurman106456/warframe-ceny")
DANE = Path(__file__).parent / "strona" / "dane"
ONLINE = {"online", "ingame"}


class Klient:
    def __init__(self, odstep):
        self.odstep = odstep
        self.ostatnie = 0.0
        self.sesja = requests.Session()
        self.sesja.headers.update({
            "User-Agent": f"WarframeCeny/1.0 (+https://github.com/{REPO})",
            "Accept": "application/json",
            "Language": "en",
            "Platform": PLATFORMA,
            "Crossplay": "true" if CROSSPLAY else "false",
        })

    def pobierz(self, sciezka, pole="data", proby=4):
        blad = None
        for nr in range(proby):
            czekaj = self.odstep - (time.monotonic() - self.ostatnie)
            if czekaj > 0:
                time.sleep(czekaj)
            self.ostatnie = time.monotonic()
            pauza = 5 * 2 ** nr
            try:
                odp = self.sesja.get(SERWER + sciezka, timeout=30)
                if odp.status_code == 200:
                    return odp.json()[pole]
                blad = f"HTTP {odp.status_code}"
                if odp.status_code not in (429, 509) and odp.status_code < 500:
                    break  # np. 403 albo 404, powtarzanie nic nie da
                if odp.headers.get("Retry-After", "").isdigit():
                    pauza = min(120, int(odp.headers["Retry-After"]))
            except (requests.RequestException, ValueError, KeyError) as e:
                blad = type(e).__name__
            if nr < proby - 1:
                time.sleep(pauza if self.odstep else 0)
        raise RuntimeError(f"{sciezka}: {blad}")


def kategoria(tagi):
    """Zwraca kategorie albo None, jesli przedmiotu nie sledzimy (np. relikty)."""
    t = set(tagi)
    if "set" in t:
        return "zestawy"
    if "arcane_enhancement" in t:
        return "arkana"
    if "mod" in t:
        return "mody"
    if t & {"component", "blueprint"}:
        return "czesci"
    if "weapon" in t:
        return "bronie"
    return None


def nazwa_wariantu(ranga, podtyp):
    czesci = [f"r{ranga}"] if ranga is not None else []
    if podtyp and podtyp != "regular":
        czesci.append(podtyp)
    return "|".join(czesci)


def warianty(oferty, max_ranga):
    """Dzieli oferty na warianty (ranga, podtyp) i liczy cene kazdego z nich."""
    grupy = {}
    for o in oferty:
        if not o.get("visible", True) or o["user"].get("status") not in ONLINE:
            continue
        if (o.get("perTrade") or 1) != 1:
            continue  # sprzedaz pakietami, cena moze byc nieporownywalna
        ranga = (o.get("rank") or 0) if max_ranga else None
        if ranga not in (None, 0, max_ranga):
            continue  # rangi posrednie pomijamy
        podtyp = o.get("subtype")
        klucz = (ranga, None if podtyp == "regular" else podtyp)
        g = grupy.setdefault(klucz, {"sell": {}, "buy": {}})
        kto = o["user"].get("id") or o["user"].get("ingameName")
        lepsza = min if o["type"] == "sell" else max
        strona = g[o["type"]]
        strona[kto] = lepsza(strona.get(kto, o["platinum"]), o["platinum"])

    wynik = {}
    for klucz, g in grupy.items():
        if not g["sell"]:
            continue
        najtansze = sorted(g["sell"].values())[:ILE_OFERT]
        wynik[klucz] = {
            "cena": round(statistics.median(najtansze), 1),
            "oferty": najtansze,
            "sprzedajacy": len(g["sell"]),
            "kupno": max(g["buy"].values(), default=None),
        }
    return wynik


def sprzedaz_z_api(payload, max_ranga):
    """Wyciaga dzienne mediany sprzedazy: {wariant: {dzien: [mediana, ile_sztuk]}}."""
    wynik = {}
    for e in payload["statistics_closed"]["90days"]:
        ranga = (e.get("mod_rank") or 0) if max_ranga else None
        if ranga not in (None, 0, max_ranga):
            continue
        w = nazwa_wariantu(ranga, e.get("subtype"))
        wynik.setdefault(w, {})[e["datetime"][:10]] = [e["median"], e["volume"]]
    return wynik


def tydzien(dni, dzis, cofnij):
    """Mediana ceny i suma sztuk z 7 dni, konczacych sie dzien przed (dzis - cofnij)."""
    pary = [dni[d] for i in range(1, 8)
            if (d := (dzis - timedelta(days=cofnij + i)).isoformat()) in dni]
    sztuk = sum(n for _, n in pary)
    if sztuk < MIN_SPRZEDANYCH:
        return None, sztuk
    # dzien z wieksza sprzedaza ma wieksza wage
    return round(statistics.median([c for c, n in pary for _ in range(n)]), 1), sztuk


def zmiany(dni, dzis):
    """Ostatni tydzien wobec poprzedniego i wobec tygodnia sprzed 30 dni, w %."""
    teraz, _ = tydzien(dni, dzis, 0)
    wynik = []
    for cofnij in (7, 30):
        baza, _ = tydzien(dni, dzis, cofnij)
        wynik.append(round((teraz - baza) / baza * 100, 1) if teraz and baza else None)
    return wynik


def wczytaj(nazwa, domyslne):
    p = DANE / nazwa
    return json.loads(p.read_text("utf-8")) if p.exists() else domyslne


def zapisz(nazwa, dane):
    (DANE / nazwa).parent.mkdir(parents=True, exist_ok=True)
    tmp = DANE / (nazwa + ".tmp")
    tmp.write_text(json.dumps(dane, ensure_ascii=False, separators=(",", ":")), "utf-8")
    tmp.replace(DANE / nazwa)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int, help="tylko tyle pierwszych przedmiotow")
    p.add_argument("--data", help=argparse.SUPPRESS)  # do testow: udawana data
    a = p.parse_args()

    teraz = datetime.now(timezone.utc)
    if a.data:
        teraz = datetime.fromisoformat(a.data).replace(tzinfo=timezone.utc)
    dzis = teraz.date()
    klient = Klient(float(os.environ.get("WFM_ODSTEP", ODSTEP)))

    katalog = [(i, kategoria(i["tags"])) for i in klient.pobierz("/v2/items")]
    katalog = [(i, k) for i, k in katalog if k][:a.limit]
    print(f"Do sprawdzenia: {len(katalog)} przedmiotow", flush=True)

    poprzednie = {}
    for w in wczytaj("ceny.json", {"pozycje": []})["pozycje"]:
        poprzednie.setdefault(w["slug"], []).append(w)

    granica = (dzis - timedelta(days=DNI_HISTORII)).isoformat()
    pozycje, bledy = [], 0
    bledy_sprzedazy = z_rzedu = 0
    znacznik = teraz.isoformat(timespec="minutes")
    wczoraj = (teraz - timedelta(hours=24)).isoformat(timespec="minutes")
    for nr, (item, kat) in enumerate(katalog, 1):
        slug = item["slug"]
        try:
            wyniki = warianty(klient.pobierz(f"/v2/orders/item/{slug}"), item.get("maxRank"))
        except Exception as e:  # jeden zepsuty przedmiot nie moze zatrzymac reszty
            bledy += 1
            print(f"  pominiety {slug}: {e}", flush=True)
            # zostaje poprzednia cena, o ile nie jest starsza niz doba
            pozycje += [w for w in poprzednie.get(slug, []) if w["kiedy"] >= wczoraj]
            if nr == bledy == 20:
                sys.exit("Pierwsze 20 zapytan sie nie udalo. API nas blokuje albo lezy. "
                         "Stare dane zostaja bez zmian.")
            continue
        plik = f"historia/{slug}.json"
        h = wczytaj(plik, {"pobrano": "", "sprzedaz": {}, "oferty": {}, "probki": {}})

        # Historia sprzedazy zmienia sie raz dziennie, wiec raz dziennie ja pobieramy.
        # To stare API v1, ktore moze zniknac. Wtedy zostaje to, co juz mamy.
        if h["pobrano"] != dzis.isoformat() and z_rzedu < 20:
            try:
                nowe = sprzedaz_z_api(klient.pobierz(f"/v1/items/{slug}/statistics", "payload"),
                                      item.get("maxRank"))
                for wariant, dni in nowe.items():
                    h["sprzedaz"].setdefault(wariant, {}).update(dni)
                h["pobrano"] = dzis.isoformat()
                z_rzedu = 0
            except Exception as e:
                bledy_sprzedazy += 1
                z_rzedu += 1
                print(f"  brak historii {slug}: {e}", flush=True)
                if z_rzedu == 20:
                    print("Historia sprzedazy nie dziala, dalej zbieram same oferty.", flush=True)

        for (ranga, podtyp), w in wyniki.items():
            wariant = nazwa_wariantu(ranga, podtyp)
            if w["sprzedajacy"] >= MIN_DO_HISTORII:
                if h["probki"].get("dzien") != dzis.isoformat():
                    h["probki"] = {"dzien": dzis.isoformat(), "ceny": {}}
                lista = h["probki"]["ceny"].setdefault(wariant, [])
                lista.append(w["cena"])
                h["oferty"].setdefault(wariant, {})[dzis.isoformat()] = round(statistics.median(lista), 1)
            sprzedaz = h["sprzedaz"].get(wariant, {})
            sprzedano_po, sztuk = tydzien(sprzedaz, dzis, 0)
            z7, z30 = zmiany(sprzedaz, dzis)
            zrodlo = "sprzedaz"
            if sprzedano_po is None:  # nikt nie kupuje albo v1 nie dziala: liczymy z ofert
                z7, z30 = zmiany({d: [c, 1] for d, c in h["oferty"].get(wariant, {}).items()}, dzis)
                zrodlo = "oferty"
            pozycje.append({
                "klucz": f"{slug}|{wariant}", "slug": slug, "wariant": wariant,
                "nazwa": item["i18n"]["en"]["name"],
                "kat": kat, "prime": "prime" in item["tags"],
                "ranga": ranga, "max": ranga is not None and ranga == item["maxRank"],
                "podtyp": podtyp, **w,
                "sprzedano": sprzedano_po, "dziennie": round(sztuk / 7, 1),
                "z7": z7, "z30": z30, "zrodlo": zrodlo, "kiedy": znacznik,
            })
        for grupa in ("sprzedaz", "oferty"):
            h[grupa] = {k: {d: c for d, c in v.items() if d > granica} for k, v in h[grupa].items()}
        zapisz(plik, h)
        if nr % 250 == 0:
            print(f"  {nr}/{len(katalog)}", flush=True)

    if not katalog or bledy > len(katalog) / 2:
        sys.exit(f"Za duzo bledow ({bledy}/{len(katalog)}). Nic nie zapisuje.")

    zapisz("ceny.json", {"kiedy": znacznik, "bledy": bledy, "bledySprzedazy": bledy_sprzedazy,
                         "pozycje": pozycje})
    print(f"Gotowe: {len(pozycje)} pozycji, bledy ofert: {bledy}, bledy historii: {bledy_sprzedazy}")


if __name__ == "__main__":
    main()

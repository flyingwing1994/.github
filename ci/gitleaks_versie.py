"""Zet de nieuwste Gitleaks-versie en checksum in `checks.yml`.

    python ci/gitleaks_versie.py

Alleen stabiele releases van minstens 7 dagen oud, nooit naar een lagere versie.
Geeft `versie=x.y.z` in GITHUB_OUTPUT als het bestand is aangepast. Bij twijfel: fout.
"""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = "gitleaks/gitleaks"
BESTAND = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "checks.yml"
WACHTTIJD = timedelta(days=7)
VERSIE = r"[0-9]+\.[0-9]+\.[0-9]+"


def getallen(versie):
    if not re.fullmatch(VERSIE, versie):
        raise ValueError(f"geen versie x.y.z: {versie!r}")
    return tuple(int(deel) for deel in versie.split("."))


def kies_release(releases, nu):
    """Hoogste stabiele versie die oud genoeg is, of None."""
    kandidaten = []
    for release in releases:
        if release["draft"] or release["prerelease"]:
            continue
        gepubliceerd = datetime.fromisoformat(release["published_at"].replace("Z", "+00:00"))
        if nu - gepubliceerd < WACHTTIJD:
            continue
        tag = release["tag_name"]
        if not tag.startswith("v"):
            raise ValueError(f"onverwachte tag: {tag!r}")
        getallen(tag[1:])
        kandidaten.append(tag[1:])
    return max(kandidaten, key=getallen, default=None)


def lees_checksum(tekst, versie):
    naam = f"gitleaks_{versie}_linux_x64.tar.gz"
    gevonden = [r.split()[0] for r in tekst.splitlines() if r.split()[1:] == [naam]]
    if len(gevonden) != 1 or not re.fullmatch(r"[0-9a-f]{64}", gevonden[0]):
        raise ValueError(f"geen eenduidige SHA256 voor {naam}")
    return gevonden[0]


def _regel(tekst, sleutel, vorm):
    patroon = re.compile(rf"^([ \t]*{sleutel}: )({vorm})(?=\r?$)", re.MULTILINE)
    if len(patroon.findall(tekst)) != 1:
        raise ValueError(f"verwacht precies één regel {sleutel} in de juiste vorm")
    return patroon


def huidige_versie(tekst):
    return _regel(tekst, "GITLEAKS_VERSION", VERSIE).search(tekst)[2]


def vervang(tekst, versie, sha):
    for sleutel, vorm, waarde in (("GITLEAKS_VERSION", VERSIE, versie),
                                  ("GITLEAKS_SHA256", "[0-9a-f]{64}", sha)):
        tekst = _regel(tekst, sleutel, vorm).sub(lambda m: m[1] + waarde, tekst)
    return tekst


def haal(url, headers=None):
    verzoek = urllib.request.Request(url, headers={"User-Agent": "gitleaks-versie", **(headers or {})})
    with urllib.request.urlopen(verzoek, timeout=30) as antwoord:
        return antwoord.read().decode("utf-8")


def werk_bij(bestand, ophalen, nu):
    """Past het bestand aan als er een nieuwere versie is; geeft die versie of None."""
    with open(bestand, encoding="utf-8", newline="") as f:
        tekst = f.read()
    huidig = huidige_versie(tekst)
    token = os.environ.get("GH_TOKEN")
    releases = json.loads(ophalen(f"https://api.github.com/repos/{REPO}/releases?per_page=30",
                                  {"Authorization": f"Bearer {token}"} if token else None))
    nieuw = kies_release(releases, nu)
    if nieuw is None or getallen(nieuw) <= getallen(huidig):
        print(f"Gitleaks {huidig} is bij.")
        return None
    sha = lees_checksum(
        ophalen(f"https://github.com/{REPO}/releases/download/v{nieuw}/gitleaks_{nieuw}_checksums.txt"), nieuw)
    with open(bestand, "w", encoding="utf-8", newline="") as f:
        f.write(vervang(tekst, nieuw, sha))
    print(f"Gitleaks {huidig} -> {nieuw}")
    return nieuw


def main():
    versie = werk_bij(BESTAND, haal, datetime.now(timezone.utc))
    uitvoer = os.environ.get("GITHUB_OUTPUT")
    if versie and uitvoer:
        with open(uitvoer, "a", encoding="utf-8") as f:
            f.write(f"versie={versie}\n")


if __name__ == "__main__":
    sys.exit(main())

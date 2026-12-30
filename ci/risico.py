#!/usr/bin/env python3
"""Proces-check voor PR's: issue-koppeling en de vaste risicoregels uit WORKFLOW.md §5.

Herzien 04-12: alleen regels die op een thuisserver echt iets kapot kunnen maken (1, 3, 4, 5 en
regel 6 alleen nog voor grote versiesprongen). Geschrapt: verwijderen (2), >400 regels (7),
Claude-instructies/beheerscripts (8) en nieuwe packages. Issue-koppeling is een waarschuwing.

Gebruik (lokaal of in GitHub Actions, vanuit de root van de repo die de PR bevat):
    python risico.py --base BASE_SHA --head HEAD_SHA

De PR-tekst en -auteur komen uit de omgevingsvariabelen PR_BODY en PR_AUTHOR
(nooit via de opdrachtregel, zodat tekst uit de PR niet als code kan worden uitgevoerd).

Uitkomst:
- Uitleg in de log en, in Actions, in de job-samenvatting.
- GITHUB_OUTPUT krijgt `risico=true|false`.
- Exitcode altijd 0: een ontbrekende issue-koppeling is een waarschuwing, een risicovlag
  blokkeert alleen de auto-merge (via het label `risico`).

Alleen de standaardbibliotheek (Python 3.11+).
"""
from __future__ import annotations

import argparse
import codecs
import json
import os
import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from typing import Callable


BOTS = {"dependabot[bot]", "github-actions[bot]"}

RE_ISSUE = re.compile(
    r"\b(close[sd]?|fix(e[sd])?|resolve[sd]?)\s*:?\s+([\w.-]+/[\w.-]+)?#\d+", re.IGNORECASE
)

# Regel 3: geheimen, auth of login (op pad; de inhoud beoordeelt de Claude-review).
RE_GEHEIM = re.compile(
    r"(^|[/._-])(secrets?|geheim\w*|auth\w*|oauth\w*|login\w*|passw\w*|wachtwoord\w*|credentials?|tokens?)([/._-]|$)"
    r"|(^|/)\.env(\.[\w.-]+)?$|\.(pem|key|p12|pfx)$",
    re.IGNORECASE,
)
# Regel 4: database-schema's of migraties.
RE_DATABASE = re.compile(
    r"(^|/)(migrations?|alembic|prisma)(/|$)|(^|/)schema\.(sql|prisma|rb)$|\.sql$", re.IGNORECASE
)
# Regel 5: deploy- of infraconfig.
RE_INFRA = re.compile(
    r"(^|/)(dockerfile[^/]*|[^/]*\.dockerfile|(docker-)?compose[^/]*\.ya?ml|caddyfile|nginx[^/]*\.conf"
    r"|[^/]*\.tf|fly\.toml|wrangler\.toml|vercel\.json|netlify\.toml|cloudflared[^/]*|[^/]*tunnel[^/]*)$"
    r"|(^|/)(infra|deploy|k8s|kubernetes|cloudflared|nginx|network|netwerk)/",
    re.IGNORECASE,
)

REGELS = {
    1: "raakt `.github/workflows/`",
    3: "raakt geheimen, auth of login",
    4: "raakt database-schema's of migraties",
    5: "raakt deploy- of infraconfig",
    6: "grote versiesprong van een package",
}


@dataclass
class Wijziging:
    status: str  # A, M, D, R, C, T
    pad: str
    oud_pad: str | None = None
    toegevoegd: int = 0
    verwijderd: int = 0


# --------------------------------------------------------------------------- versies
def major(versie: str) -> tuple[int, int] | None:
    """Geeft (major, minor) van een versiespecificatie, of None als die niet te lezen is.

    Bij 0.x telt de minor als 'major', want daar is elke minor-sprong mogelijk brekend.
    """
    m = re.search(r"(\d+)(?:\.(\d+|x|\*))?", versie or "")
    if not m:
        return None
    hoofd = int(m.group(1))
    sub = m.group(2)
    minor = int(sub) if sub and sub.isdigit() else 0
    return (hoofd, minor if hoofd == 0 else 0)


def is_sprong(oud: str, nieuw: str) -> bool:
    a, b = major(oud), major(nieuw)
    return a is not None and b is not None and a != b


def npm_deps(tekst: str) -> dict[str, str]:
    try:
        data = json.loads(tekst) if tekst.strip() else {}
    except json.JSONDecodeError:
        return {}
    deps: dict[str, str] = {}
    for sectie in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
        deps.update({k: str(v) for k, v in (data.get(sectie) or {}).items()})
    return deps


RE_PEP508 = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*(.*)$")


def pep508(regel: str) -> tuple[str, str] | None:
    regel = regel.split("#", 1)[0].strip()
    if not regel or regel.startswith("-"):
        return None
    m = RE_PEP508.match(regel)
    if not m:
        return None
    naam = re.sub(r"[-_.]+", "-", m.group(1)).lower()
    return naam, m.group(3).split(";", 1)[0].strip()


def py_deps_requirements(tekst: str) -> dict[str, str]:
    return dict(filter(None, (pep508(r) for r in tekst.splitlines())))


def py_deps_pyproject(tekst: str) -> dict[str, str]:
    try:
        data = tomllib.loads(tekst) if tekst.strip() else {}
    except tomllib.TOMLDecodeError:
        return {}
    project = data.get("project") or {}
    regels = list(project.get("dependencies") or [])
    for groep in (project.get("optional-dependencies") or {}).values():
        regels.extend(groep)
    for groep in (data.get("dependency-groups") or {}).values():
        regels.extend(r for r in groep if isinstance(r, str))
    return dict(filter(None, (pep508(r) for r in regels)))


def lezer_voor(pad: str) -> Callable[[str], dict[str, str]] | None:
    naam = pad.rsplit("/", 1)[-1]
    if naam == "package.json":
        return npm_deps
    if re.fullmatch(r"requirements[\w.-]*\.(txt|in)", naam):
        return py_deps_requirements
    if naam == "pyproject.toml":
        return py_deps_pyproject
    return None


def package_bevindingen(w: Wijziging, lees_base: Callable[[str], str], lees_head: Callable[[str], str]) -> list[str]:
    lezer = lezer_voor(w.pad)
    if lezer is None or w.status == "D":
        return []
    oude_tekst = lees_base(w.oud_pad or w.pad) if w.status != "A" else ""
    nieuwe_tekst = lees_head(w.pad)
    if "\0" in oude_tekst + nieuwe_tekst:  # geen leesbare tekst, bv. UTF-16 zonder BOM
        return [f"`{w.pad}` is niet te lezen; versiesprongen niet te controleren"]
    oud, nieuw = lezer(oude_tekst), lezer(nieuwe_tekst)
    uit: list[str] = []
    for naam, versie in sorted(nieuw.items()):
        if naam in oud and is_sprong(oud[naam], versie):
            uit.append(f"versiesprong `{naam}` {oud[naam]} → {versie} in `{w.pad}`")
    return uit


# --------------------------------------------------------------------------- beoordeling
def beoordeel(
    wijzigingen: list[Wijziging],
    lees_base: Callable[[str], str],
    lees_head: Callable[[str], str],
) -> dict[int, list[str]]:
    """Past de vaste risicoregels toe. Geeft per geraakte regel de redenen."""
    vlag: dict[int, list[str]] = {}

    def zet(regel: int, reden: str) -> None:
        vlag.setdefault(regel, []).append(reden)

    for w in wijzigingen:
        paden = [w.pad] + ([w.oud_pad] if w.oud_pad else [])
        if any(p.startswith(".github/workflows/") for p in paden):
            zet(1, f"`{w.pad}`")
        if any(RE_GEHEIM.search(p) for p in paden):
            zet(3, f"`{w.pad}`")
        if any(RE_DATABASE.search(p) for p in paden):
            zet(4, f"`{w.pad}`")
        if any(RE_INFRA.search(p) for p in paden):
            zet(5, f"`{w.pad}`")
        for reden in package_bevindingen(w, lees_base, lees_head):
            zet(6, reden)
    return vlag


def heeft_issue(body: str) -> bool:
    return bool(RE_ISSUE.search(body or ""))


# --------------------------------------------------------------------------- git
def decodeer(ruw: bytes) -> str:
    """Decodeert git-uitvoer zonder te crashen: UTF-16 met BOM, anders UTF-8 (met of zonder BOM).

    Onleesbare bytes worden vervangen, zodat de overige regels en bestandsnamen blijven tellen.
    """
    codering = "utf-16" if ruw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)) else "utf-8-sig"
    return ruw.decode(codering, errors="replace")


def git(*args: str) -> str:
    return decodeer(subprocess.run(["git", *args], check=True, capture_output=True).stdout)


def git_velden(*args: str) -> list[str]:
    """Velden van git-uitvoer met `-z`: namen staan er ongewijzigd in, gescheiden door NUL.

    Niet via `decodeer`: surrogateescape houdt elke byte van een naam intact voor `git show`.
    """
    ruw = subprocess.run(["git", *args, "-z"], check=True, capture_output=True).stdout
    return ruw.decode("utf-8", errors="surrogateescape").split("\0")[:-1]


def lees(sha: str) -> Callable[[str], str]:
    def _lees(pad: str) -> str:
        try:
            return git("show", f"{sha}:{pad}")
        except subprocess.CalledProcessError:
            return ""
    return _lees


def wijzigingen(base: str, head: str) -> list[Wijziging]:
    uit: dict[str, Wijziging] = {}
    velden = iter(git_velden("diff", "--name-status", "-M", f"{base}...{head}"))
    for veld in velden:  # status, pad; bij R en C: status, oud, nieuw
        status = veld[0]
        oud = next(velden) if status in "RC" else None
        pad = next(velden)
        uit[pad] = Wijziging(status, pad, oud)
    velden = iter(git_velden("diff", "--numstat", "-M", f"{base}...{head}"))
    for veld in velden:  # "plus\tmin\tpad"; bij hernoemen is pad leeg en volgen oud en nieuw
        plus, min_, pad = veld.split("\t", 2)
        if not pad:
            next(velden)
            pad = next(velden)
        w = uit.get(pad)
        if w and plus != "-":
            w.toegevoegd, w.verwijderd = int(plus), int(min_)
    return list(uit.values())


# --------------------------------------------------------------------------- uitvoer
def toonbaar(tekst: str) -> str:
    """Escapet regeleinden en andere onzichtbare tekens, zodat een bestandsnaam geen uitvoerregels maakt."""
    return "".join(c if c.isprintable() else repr(c)[1:-1] for c in tekst)


def schrijf(bestand_var: str, tekst: str) -> None:
    pad = os.environ.get(bestand_var)
    if pad:
        with open(pad, "a", encoding="utf-8") as f:
            f.write(tekst)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--base", required=True)
    p.add_argument("--head", required=True)
    args = p.parse_args()

    body = os.environ.get("PR_BODY", "")
    auteur = os.environ.get("PR_AUTHOR", "")

    vlag = beoordeel(wijzigingen(args.base, args.head), lees(args.base), lees(args.head))
    issue_ok = auteur in BOTS or heeft_issue(body)

    regels = ["## Proces-check", ""]
    if issue_ok:
        regels.append("✅ Issue-koppeling aanwezig" + (" (bot, niet nodig)" if auteur in BOTS else "") + ".")
    else:
        regels.append("⚠️ Geen issue-koppeling (`Closes #<nr>`); het bord wordt dan niet bijgewerkt.")
        print("::warning::Geen issue-koppeling in de PR-beschrijving (Closes #nr).")
    regels.append("")
    if vlag:
        regels.append("⚠️ **Risicovlag**: label `risico` gezet. Michiel merget zelf.")
        regels.append("")
        for nr in sorted(vlag):
            regels.append(f"- Regel {nr}: {REGELS[nr]}")
            for reden in vlag[nr][:20]:
                regels.append(f"  - {toonbaar(reden)}")
            if len(vlag[nr]) > 20:
                regels.append(f"  - … en nog {len(vlag[nr]) - 20}")
    else:
        regels.append("✅ Geen van de vaste risicoregels geraakt.")
    tekst = "\n".join(regels) + "\n"

    print(tekst)
    schrijf("GITHUB_STEP_SUMMARY", tekst)
    schrijf("GITHUB_OUTPUT", f"risico={'true' if vlag else 'false'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Tests voor ci/risico.py. Draaien met: python -m unittest discover -s ci"""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from risico import Wijziging, beoordeel, heeft_issue, is_sprong, lees, toonbaar, wijzigingen


def lezer(bestanden: dict[str, str]):
    return lambda pad: bestanden.get(pad, "")


def vlag(wijzigingen, base=None, head=None):
    return beoordeel(wijzigingen, lezer(base or {}), lezer(head or {}))


class IssueKoppeling(unittest.TestCase):
    def test_varianten(self):
        for body in ("Closes #12", "fixes #3", "Resolved: #7", "closes flyingwing1994/.github#4"):
            self.assertTrue(heeft_issue(body), body)

    def test_ontbreekt(self):
        for body in ("", "Closes #", "Zie #12", "Closes\n"):
            self.assertFalse(heeft_issue(body), body)


class Regels(unittest.TestCase):
    def test_geen_vlag(self):
        self.assertEqual(vlag([Wijziging("M", "src/app.js", toegevoegd=10)]), {})

    def test_workflows(self):
        self.assertIn(1, vlag([Wijziging("M", ".github/workflows/pr.yml")]))

    def test_geschrapte_regels_geen_vlag(self):
        """Sinds 04-12 geen vlag meer voor verwijderen, grote PR's en Claude-instructies/scripts."""
        for w in (Wijziging("D", "docs/oud.md"), Wijziging("M", "a.js", toegevoegd=900),
                  Wijziging("M", "CLAUDE.md"), Wijziging("M", "scripts/repo-inrichten.ps1"),
                  Wijziging("M", "skills/dev-workflow/SKILL.md")):
            self.assertEqual(vlag([w]), {}, w.pad)

    def test_geheimen(self):
        for pad in ("src/auth/login.js", ".env.example", "config/secrets.yaml", "certs/server.key"):
            self.assertIn(3, vlag([Wijziging("M", pad)]), pad)
        self.assertNotIn(3, vlag([Wijziging("M", "src/game.js")]))

    def test_database(self):
        for pad in ("db/migrations/001.sql", "prisma/schema.prisma"):
            self.assertIn(4, vlag([Wijziging("M", pad)]), pad)

    def test_infra(self):
        for pad in ("Dockerfile", "docker/ha-mcp/docker-compose.yml", "infra/main.tf", "fly.toml"):
            self.assertIn(5, vlag([Wijziging("M", pad)]), pad)


class Packages(unittest.TestCase):
    def test_sprong(self):
        self.assertTrue(is_sprong("^4.2.0", "^5.0.0"))
        self.assertFalse(is_sprong("^4.2.0", "^4.9.1"))
        self.assertTrue(is_sprong("0.3.1", "0.4.0"))
        self.assertFalse(is_sprong("latest", "^5.0.0"))

    def test_npm(self):
        base = {"package.json": json.dumps({"dependencies": {"react": "^18.2.0"}})}
        head = {"package.json": json.dumps({"dependencies": {"react": "^19.0.0", "zod": "^3.0.0"}})}
        uit = vlag([Wijziging("M", "package.json")], base, head)
        self.assertEqual(uit[6], ["versiesprong `react` ^18.2.0 → ^19.0.0 in `package.json`"])  # zod (nieuw) niet

    def test_npm_kleine_update(self):
        base = {"package.json": json.dumps({"devDependencies": {"vite": "^5.1.0"}})}
        head = {"package.json": json.dumps({"devDependencies": {"vite": "^5.4.2"}})}
        self.assertNotIn(6, vlag([Wijziging("M", "package.json")], base, head))

    def test_requirements(self):
        base = {"requirements.txt": "requests==2.31.0\n"}
        head = {"requirements.txt": "requests==2.32.0\nPyYAML>=6\n"}
        self.assertEqual(vlag([Wijziging("M", "requirements.txt")], base, head), {})  # nieuw package: geen vlag meer

    def test_pyproject(self):
        base = {"pyproject.toml": '[project]\ndependencies = ["httpx>=0.27"]\n'}
        head = {"pyproject.toml": '[project]\ndependencies = ["httpx>=0.28"]\n'}
        self.assertIn(6, vlag([Wijziging("M", "pyproject.toml")], base, head))


class NietUtf8(unittest.TestCase):
    """Issue 45, met een echte git-repo: de codering mag de beoordeling niet breken of verlagen."""

    def vlag_van(self, oud: bytes, nieuw: bytes, pad="requirements.txt"):
        hier = os.getcwd()
        with tempfile.TemporaryDirectory() as map_:
            os.chdir(map_)
            try:
                def git(*args):
                    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.autocrlf=false",
                                    "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)
                git("init", "-q")
                shas = []
                for inhoud in (oud, nieuw):
                    Path(pad).write_bytes(inhoud)
                    git("add", pad)
                    git("commit", "-q", "-m", "x")
                    shas.append(subprocess.check_output(["git", "rev-parse", "HEAD"]).decode().strip())
                return beoordeel(wijzigingen(*shas), lees(shas[0]), lees(shas[1]))
            finally:
                os.chdir(hier)

    def test_sprong_blijft_zichtbaar(self):
        nieuw = b"flask==3.0.0\n"
        for oud in ("flask==2.0.0\r\n".encode("utf-16"),  # met BOM, zoals PowerShell schrijft
                    b"\xfe\xff" + "flask==2.0.0\n".encode("utf-16-be"),
                    "flask==2.0.0\n".encode("utf-8-sig"),
                    b"# caf\xe9\nflask==2.0.0\n"):
            self.assertIn("2.0.0", str(self.vlag_van(oud, nieuw).get(6)), oud)

    def test_onleesbaar_geeft_vlag(self):
        oud = "flask==2.0.0\n".encode("utf-16-le")  # zonder BOM
        self.assertIn(6, self.vlag_van(oud, b"flask==3.0.0\n"))
        self.assertIn(6, self.vlag_van(b"flask==2.0.0\n", oud))



class BijzonderePaden(unittest.TestCase):
    """Issue: git zet zulke namen zonder -z tussen aanhalingstekens, waardoor padregels missen.

    De bomen worden via de index opgebouwd, zodat ook namen kunnen die Windows niet als bestand toelaat.
    """

    def wijzig(self, oud: dict[str, str], nieuw: dict[str, str]):
        hier = os.getcwd()
        with tempfile.TemporaryDirectory() as map_:
            os.chdir(map_)
            try:
                def git(*args, invoer=None):
                    return subprocess.run(
                        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.protectNTFS=false", *args],
                        check=True, capture_output=True, input=invoer).stdout.decode().strip()
                git("init", "-q")
                shas: list[str] = []
                for bestanden in (oud, nieuw):
                    git("read-tree", "--empty")
                    for pad, inhoud in bestanden.items():
                        blob = git("hash-object", "-w", "--stdin", invoer=inhoud.encode())
                        git("update-index", "--add", "--cacheinfo", f"100644,{blob},{pad}")
                    ouder = ["-p", shas[0]] if shas else []
                    shas.append(git("commit-tree", git("write-tree"), "-m", "x", *ouder))
                gevonden = wijzigingen(*shas)
                return gevonden, beoordeel(gevonden, lees(shas[0]), lees(shas[1]))
            finally:
                os.chdir(hier)

    REGELS = "".join(f"regel {i}\n" for i in range(10))

    def test_nieuw(self):
        for naam in ("é.yml", "a\tb.yml", 'a"b.yml', "a\nb.yml", "gewoon.yml"):
            pad = f".github/workflows/{naam}"
            gevonden, vlaggen = self.wijzig({}, {pad: self.REGELS})
            self.assertEqual(gevonden, [Wijziging("A", pad, toegevoegd=10)])
            self.assertIn(1, vlaggen, naam)

    def test_hernoemd_van_en_naar(self):
        bijzonder, gewoon = ".github/workflows/é.yml", "docs/oud.yml"
        for oud, nieuw in ((bijzonder, gewoon), (gewoon, bijzonder)):
            gevonden, vlaggen = self.wijzig({oud: self.REGELS}, {nieuw: self.REGELS + "extra\n"})
            self.assertEqual(gevonden, [Wijziging("R", nieuw, oud, toegevoegd=1)])
            self.assertIn(1, vlaggen)

    def test_versiesprong_in_map_met_accent(self):
        pad = "é/requirements.txt"
        _, vlaggen = self.wijzig({pad: "flask==2.0.0\n"}, {pad: "flask==3.0.0\n"})
        self.assertIn(6, vlaggen)

    def test_uitvoer_houdt_namen_op_een_regel(self):
        self.assertEqual(toonbaar("`é\n::x\udce9`"), "`é\\n::x\\udce9`")

if __name__ == "__main__":
    unittest.main()

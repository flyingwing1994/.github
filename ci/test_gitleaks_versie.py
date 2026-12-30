"""Tests voor gitleaks_versie.py, zonder netwerk."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import gitleaks_versie as gv

NU = datetime(2026, 6, 15, tzinfo=timezone.utc)
OUD_SHA = "a" * 64
NIEUW_SHA = "b" * 64
YML = f"    env:\r\n      GITLEAKS_VERSION: 8.30.1\r\n      GITLEAKS_SHA256: {OUD_SHA}\r\n    steps: []\r\n"


def release(tag, dagen=30, draft=False, prerelease=False):
    datum = (NU - timedelta(days=dagen)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"tag_name": tag, "published_at": datum, "draft": draft, "prerelease": prerelease}


class TestKiesRelease(unittest.TestCase):
    def test_hoogste_stabiele_versie_als_getal(self):
        releases = [release("v8.9.0"), release("v8.31.0"), release("v9.0.0", draft=True),
                    release("v9.0.0-rc1", prerelease=True)]
        self.assertEqual(gv.kies_release(releases, NU), "8.31.0")

    def test_wachttijd_van_zeven_dagen(self):
        releases = [release("v8.32.0", dagen=6), release("v8.31.0", dagen=7)]
        self.assertEqual(gv.kies_release(releases, NU), "8.31.0")

    def test_vreemde_tag_is_een_fout(self):
        for tag in ("8.31.0", "v8.31", "v8.31.0-rc1", "v8.31.0\n"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                gv.kies_release([release(tag)], NU)


class TestChecksum(unittest.TestCase):
    NAAM = "gitleaks_8.31.0_linux_x64.tar.gz"

    def test_juiste_regel(self):
        tekst = f"{OUD_SHA}  gitleaks_8.31.0_linux_arm64.tar.gz\n{NIEUW_SHA}  {self.NAAM}\n"
        self.assertEqual(gv.lees_checksum(tekst, "8.31.0"), NIEUW_SHA)

    def test_twijfel_is_een_fout(self):
        for tekst in ("", f"{'b' * 63}  {self.NAAM}", f"{'g' * 64}  {self.NAAM}",
                      f"{NIEUW_SHA}  {self.NAAM}\n{OUD_SHA}  {self.NAAM}"):
            with self.subTest(tekst=tekst), self.assertRaises(ValueError):
                gv.lees_checksum(tekst, "8.31.0")


class TestWerkBij(unittest.TestCase):
    def setUp(self):
        tijdelijk = tempfile.TemporaryDirectory()
        self.addCleanup(tijdelijk.cleanup)
        self.bestand = Path(tijdelijk.name) / "checks.yml"
        self.bestand.write_bytes(YML.encode())

    def werk_bij(self, tag):
        def ophalen(url, headers=None):
            if "api.github.com" in url:
                return json.dumps([release(tag)])
            return f"{NIEUW_SHA}  gitleaks_{tag[1:]}_linux_x64.tar.gz\n"
        return gv.werk_bij(self.bestand, ophalen, NU)

    def test_nieuwer_vervangt_alleen_de_twee_waarden(self):
        self.assertEqual(self.werk_bij("v8.31.0"), "8.31.0")
        verwacht = YML.replace("8.30.1", "8.31.0").replace(OUD_SHA, NIEUW_SHA)
        self.assertEqual(self.bestand.read_bytes(), verwacht.encode())

    def test_gelijk_of_lager_verandert_niets(self):
        for tag in ("v8.30.1", "v8.29.0"):
            with self.subTest(tag=tag):
                self.assertIsNone(self.werk_bij(tag))
                self.assertEqual(self.bestand.read_bytes(), YML.encode())

    def test_ontbrekende_of_dubbele_regel_is_een_fout(self):
        for tekst in ("niets\n", YML + YML):
            with self.subTest(tekst=tekst), self.assertRaises(ValueError):
                gv.vervang(tekst, "8.31.0", NIEUW_SHA)

    def test_echte_checks_yml_heeft_de_verwachte_vorm(self):
        tekst = gv.BESTAND.read_text(encoding="utf-8")
        self.assertIn("8.31.0", gv.vervang(tekst, "8.31.0", NIEUW_SHA))
        gv.getallen(gv.huidige_versie(tekst))


if __name__ == "__main__":
    unittest.main()

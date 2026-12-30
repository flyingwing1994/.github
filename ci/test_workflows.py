"""Controles op de workflowbestanden zelf."""
import re
import unittest
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"

# Namen die de Docker-CLI zelf uitleest; als eigen variabele breken ze `docker build`.
GERESERVEERD = re.compile(r"^\s*(DOCKER_(?:CONTEXT|HOST|CONFIG))\s*:", re.MULTILINE)


class TestTekstAanpassen(unittest.TestCase):
    """Titel of tekst van een PR aanpassen mag geen lopende run afbreken (issue 32)."""

    ALS = "github.event.action != 'edited' || github.event.changes.base"

    def test_alleen_basisbranch_start_checks(self):
        root = WORKFLOWS.parent.parent
        for bestand in (WORKFLOWS / "pr.yml", root / "templates" / "pr.yml"):
            with self.subTest(bestand=str(bestand.relative_to(root))):
                tekst = bestand.read_text(encoding="utf-8")
                self.assertRegex(tekst, r"types: \[[^\]]*\bedited\b")
                self.assertIn("!github.event.changes.base && '-tekst' || ''", tekst)
                self.assertIn(f"  checks:\n    if: {self.ALS}\n", tekst)
                self.assertIn(f"if: ${{{{ !cancelled() && ({self.ALS}) }}}}", tekst)


class TestWorkflows(unittest.TestCase):
    def test_geen_gereserveerde_docker_variabelen(self):
        bestanden = sorted(WORKFLOWS.glob("*.yml"))
        self.assertTrue(bestanden)
        for bestand in bestanden:
            with self.subTest(bestand=bestand.name):
                self.assertEqual(GERESERVEERD.findall(bestand.read_text(encoding="utf-8")), [])


    def test_centrale_jobs_kiezen_runner_en_openbaar_blijft_op_github(self):
        # Zonder deze keuze kost een privé-repo Actions-tegoed; zonder de private-voorwaarde
        # kan code uit een openbare repo op het thuisnetwerk draaien. Zie CHECKS.md (Runner).
        keuze = "${{ github.event.repository.private && vars.RUNNER || 'ubuntu-latest' }}"
        for naam in ("automerge", "bord", "checks", "review"):
            tekst = (WORKFLOWS / f"{naam}.yml").read_text(encoding="utf-8")
            waarden = re.findall(r"^\s*runs-on:\s*(.+?)\s*$", tekst, re.MULTILINE)
            with self.subTest(workflow=naam):
                self.assertTrue(waarden)
                self.assertEqual(set(waarden), {keuze})


if __name__ == "__main__":
    unittest.main()

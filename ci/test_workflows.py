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


if __name__ == "__main__":
    unittest.main()

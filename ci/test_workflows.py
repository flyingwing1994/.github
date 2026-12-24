"""Controles op de workflowbestanden zelf."""
import re
import unittest
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"

# Namen die de Docker-CLI zelf uitleest; als eigen variabele breken ze `docker build`.
GERESERVEERD = re.compile(r"^\s*(DOCKER_(?:CONTEXT|HOST|CONFIG))\s*:", re.MULTILINE)


class TestWorkflows(unittest.TestCase):
    def test_geen_gereserveerde_docker_variabelen(self):
        bestanden = sorted(WORKFLOWS.glob("*.yml"))
        self.assertTrue(bestanden)
        for bestand in bestanden:
            with self.subTest(bestand=bestand.name):
                self.assertEqual(GERESERVEERD.findall(bestand.read_text(encoding="utf-8")), [])


if __name__ == "__main__":
    unittest.main()

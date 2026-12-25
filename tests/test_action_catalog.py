from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "salad_studio"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from salad_studio.web import action_catalog


class ActionCatalogTest(unittest.TestCase):
    def test_explicit_server_and_gated_specs(self):
        specs = action_catalog.build_specs([("studio.view", ("page",))])
        self.assertEqual(specs["server.identity"].effect_class, "selection")
        self.assertEqual(specs["config.rent_offer"].confirmation_class, "confirm")
        self.assertEqual(specs["config.rent_offer"].effect_class, "spend_destructive")
        self.assertEqual(specs["tokens.reveal"].caller_scope, "page")
        self.assertEqual(specs["shell.generate"].is_async, True)
        self.assertEqual(specs["studio.view"].required, ("page",))
        self.assertEqual(len(action_catalog.catalogue()), len(specs))
        self.assertEqual(len(specs), 101)

    def test_registry_strict_specs_requires_spec(self):
        from salad_studio.web.actions import Registry
        table = Registry(strict_specs=True)
        with self.assertRaises(ValueError):
            table.action("unknown.action")(lambda p: {})


if __name__ == "__main__":
    unittest.main()

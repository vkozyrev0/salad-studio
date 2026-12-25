from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "salad_studio"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import provider_adapters as pa
import vast


class FakeSender:
    def __init__(self, status: int = 200, body: bytes = b"{}") -> None:
        self.status = status
        self.body = body
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append(request)
        return self.status, self.body


class ProviderAdapterTest(unittest.TestCase):
    def test_salad_matches_profiles_by_checkpoint(self):
        request = {"prompt": {"1": {"class_type": "UNETLoader", "inputs": {"unet_name": "m1.safetensors"}}}}
        p1 = SimpleNamespace(name="p1", mode="salad", gateway="https://g1", checkpoints=["m1.safetensors"])
        p2 = SimpleNamespace(name="p2", mode="salad", gateway="https://g2", checkpoints=["other.safetensors"])
        matched = pa.SaladProvider().matches(request, {"p1": p1, "p2": p2})
        self.assertEqual([t.profile for t in matched], ["p1"])
        self.assertEqual(matched[0].provider, "salad")

    def test_fake_provider_scripts_outcomes_and_capabilities(self):
        out = pa.AttemptOutcome(failure_class="busy", provider_status=503)
        fake = pa.FakeProvider(outcomes={"rent": out}, targets=[pa.TargetDescriptor("fake", "r1", "p", "e")])
        self.assertIn("rent", fake.capabilities())
        self.assertEqual(fake.matches({}, {}), [pa.TargetDescriptor("fake", "r1", "p", "e")])
        self.assertEqual(fake.rent({"id": 1}, {}).failure_class, "busy")
        self.assertEqual(fake.calls, ["rent"])

    def test_vast_delete_contract_fixture_is_valid(self):
        fixture = json.loads((ROOT / "tests" / "fixtures" / "vast_delete_contract.json").read_text(encoding="utf-8"))
        self.assertEqual(fixture["schema"], 1)
        self.assertEqual(fixture["delete"]["method"], "DELETE")
        self.assertIn("instance", fixture["delete"]["endpoint"].lower())
        self.assertIn(fixture["expected_fallback"], ("provider_confirmed", "already_absent", "outcome_unknown", "alert_only"))

    def test_vast_delete_outcome_mapping(self):
        sender = FakeSender(status=200, body=b"{}")
        result = vast.delete_instance("k", 42, sender=sender)
        self.assertEqual(result["outcome"], "provider_confirmed")
        self.assertEqual(sender.requests[0].get_method(), "DELETE")
        self.assertIn("/instances/42/", sender.requests[0].full_url)
        self.assertEqual(vast.delete_instance("k", 42, sender=FakeSender(status=404))["outcome"], "already_absent")
        self.assertEqual(vast.delete_instance("k", 42, sender=FakeSender(status=503))["outcome"], "outcome_unknown")

    def test_vast_adapter_destroy_maps_result(self):
        adapter = pa.VastProvider(sender=FakeSender(status=200))
        outcome = adapter.destroy({"contract_id": 42, "resource_id": "42"}, {"vast": "k"})
        self.assertTrue(outcome.accepted)
        self.assertEqual(outcome.side_effect, "accepted")

    def test_adapter_for_unknown_provider_raises(self):
        with self.assertRaises(pa.AdapterError):
            pa.adapter_for("nope")


if __name__ == "__main__":
    unittest.main()

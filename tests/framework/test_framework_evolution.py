import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("framework_evolution", ROOT / "tools/framework_evolution.py")
fe = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(fe)


class FrameworkEvolutionTests(unittest.TestCase):
    def setUp(self):
        self.manifest = {
            "version": 1,
            "channel_id": "wayslate-framework-evolution",
            "generation": 2,
            "previous_generation": 1,
            "status": "PUBLISHED",
            "published_at": "2025-01-01",
            "source": {
                "repository": "example/framework",
                "transport_ref": "framework-evolution",
                "transport_ref_role": "SEMANTIC_EVOLUTION_CHANNEL_REF",
            },
            "compatibility": {"class": "ADDITIVE", "adoption_required": True},
            "features": ["source-remote-coherence-preflight"],
            "surfaces": [{"path": "policy.md", "blob_sha": "a" * 40, "role": "POLICY"}],
            "consumer_contract": {
                "observe_latest": True,
                "adopt_explicitly": True,
                "regression_precheck": "CHECK_EVOLUTION_BEFORE_NEW_REGRESSION",
                "main_sha_is_baseline": False,
                "live_freshness_required_for_new_regression": True,
                "observation_failure_action": "BLOCK_NEW_FRAMEWORK_REGRESSION",
                "consumer_frontdoor_enforcement_required": True,
                "consumer_frontdoor_removal_must_fail_ci": True,
                "evidence_layer_claim_gate_required": True,
                "evidence_layer_claim_gate_failure_action": "BLOCK_OR_WEAKEN_CLAIM",
            },
        }
        fixture = Path(__file__).with_name("fixtures") / "evolution.schema.json"
        self.schema = json.loads(fixture.read_text(encoding="utf-8"))

    def _make_live_remote(self, manifest: dict) -> Path:
        temp = tempfile.TemporaryDirectory(prefix="framework-evolution-test-")
        self.addCleanup(temp.cleanup)
        repo = Path(temp.name) / "remote"
        repo.mkdir()
        subprocess.run(["git", "init", "--quiet", "-b", "framework-evolution"], cwd=repo, check=True)
        (repo / "framework").mkdir()
        (repo / "framework/evolution.json").write_text(json.dumps(manifest), encoding="utf-8")
        subprocess.run(["git", "add", "framework/evolution.json"], cwd=repo, check=True)
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Framework Test",
                "-c",
                "user.email=framework-test@example.invalid",
                "commit",
                "--quiet",
                "-m",
                "publish evolution",
            ],
            cwd=repo,
            check=True,
        )
        return repo

    def test_manifest_validates(self):
        errors = list(Draft202012Validator(self.schema, format_checker=FormatChecker()).iter_errors(self.manifest))
        self.assertEqual(errors, [])

    def test_local_manifest_uses_the_same_protocol_as_live_observation(self):
        repo = self._make_live_remote(self.manifest)
        self.assertEqual(fe.read_manifest(repo), self.manifest)

    def test_legacy_channel_id_remains_compatible(self):
        self.manifest["channel_id"] = "ai-context-framework-evolution"
        self.assertEqual(fe.validate_manifest(self.manifest), self.manifest)

    def test_positive_upstream_knowledge_survives_stale_snapshot(self):
        solved = fe.classify(
            self.manifest,
            0,
            "source-remote-coherence-preflight",
            freshness_state="UNVERIFIED",
        )
        self.assertEqual(solved["status"], "PASS")
        self.assertEqual(solved["classification"], "ALREADY_SOLVED_UPSTREAM")
        self.assertTrue(solved["adoption_required"])

    def test_negative_novelty_claim_requires_live_freshness(self):
        stale = fe.classify(
            self.manifest,
            self.manifest["generation"],
            "future-unknown-feature",
            freshness_state="UNVERIFIED",
        )
        self.assertEqual(stale["status"], "BLOCK")
        self.assertEqual(stale["classification"], "NOVELTY_UNRESOLVED")
        self.assertEqual(stale["reason"], "BLOCK_NEW_FRAMEWORK_REGRESSION")

    def test_live_observer_reads_published_ref_without_consumer_ref_mutation(self):
        remote = self._make_live_remote(self.manifest)
        observed = fe.observe_live(str(remote))
        self.assertEqual(observed["status"], "PASS")
        self.assertEqual(observed["freshness_state"], "LIVE_VERIFIED")
        self.assertEqual(observed["transport_ref"], "framework-evolution")
        self.assertEqual(observed["manifest"]["generation"], self.manifest["generation"])
        self.assertRegex(observed["ref_sha"], r"^[0-9a-f]{40}$")

    def test_classify_live_can_make_negative_novelty_claim(self):
        remote = self._make_live_remote(self.manifest)
        result = fe.classify_live(
            str(remote),
            self.manifest["generation"],
            "future-unknown-feature",
        )
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["classification"], "NO_KNOWN_UPSTREAM_RESOLUTION")
        self.assertEqual(result["freshness_state"], "LIVE_VERIFIED")
        self.assertRegex(result["observed_ref_sha"], r"^[0-9a-f]{40}$")

    def test_live_observation_failure_fails_closed(self):
        with self.assertRaises(fe.EvolutionError):
            fe.observe_live("/definitely/missing/evolution/remote", timeout=2)

    def test_bool_generation_is_rejected(self):
        for bad in (True, False):
            bad_manifest = dict(self.manifest, generation=bad)
            with self.subTest(kind="manifest", value=bad), self.assertRaises(fe.EvolutionError):
                fe.validate_manifest(bad_manifest)
            with self.subTest(kind="previous", value=bad), self.assertRaises(fe.EvolutionError):
                fe.validate_manifest(dict(self.manifest, previous_generation=bad))
            with self.subTest(kind="classify_adopted", value=bad), self.assertRaises(fe.EvolutionError):
                fe.classify(self.manifest, bad, None)
            with self.subTest(kind="classify_observed", value=bad), self.assertRaises(fe.EvolutionError):
                fe.classify(bad_manifest, 1, None)


if __name__ == "__main__":
    unittest.main()

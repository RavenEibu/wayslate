import argparse
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("execution_plan", ROOT / "tools" / "execution_plan.py")
assert SPEC and SPEC.loader
ep = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ep)

from tools.wayslate import plan as wayslate_plan  # noqa: E402


def _base_policy() -> dict:
    return {
        "version": 1,
        "policy_id": "default-user-policy",
        "scope": "USER",
        "preferred_backends": ["local_python", "native_subagent"],
        "max_cost_class": "HIGH",
        "allowed_fallbacks": [
            {
                "from_backend": "local_python",
                "to_backend": "remote_gpu",
                "requires_confirmation": True,
                "reason": "Escalate only when user confirms scarce GPU cost",
            }
        ],
        "silent_expensive_fallback": False,
        "max_fan_out": 4,
    }


def _env_caps() -> list[dict]:
    return [
        {
            "backend": "local_python",
            "provider": "local",
            "layer": "LOCAL_SCRIPT",
            "cost_class": "LOW",
            "capabilities": ["python", "tests"],
            "available": True,
        },
        {
            "backend": "native_subagent",
            "provider": "host-a",
            "layer": "NATIVE_SUBAGENT",
            "cost_class": "MEDIUM",
            "capabilities": ["python", "tests", "reasoning"],
            "available": True,
            "attribution_verified": True,
        },
        {
            "backend": "remote_gpu",
            "provider": "cloud-b",
            "layer": "REMOTE_ENVIRONMENT",
            "cost_class": "HIGH",
            "capabilities": ["python", "tests", "gpu"],
            "available": False,
        },
    ]


class ExecutionPlanTests(unittest.TestCase):
    def test_plans_without_seat_context_and_picks_lowest_sufficient_layer(self):
        task = {
            "task_id": "t-101",
            "required_capabilities": ["python", "tests"],
            "min_layer": "DIRECT_TOOL",
            "fan_out": 1,
            "host_provider": "host-a",
        }
        res = ep.plan_execution(
            policy=_base_policy(),
            env_capabilities=_env_caps(),
            task_requirements=task,
            seat_context=None,
        )
        self.assertTrue(res["ok"], res)
        self.assertFalse(res["seat_context_used"])
        self.assertEqual("LOCAL_SCRIPT", res["selected_layer"])
        prov = res["provenance"]
        for key in ("worker_id", "execution_backend", "provider", "cost_class", "input_contract_hash", "output_hash"):
            self.assertIn(key, prov)
            self.assertTrue(str(prov[key]).strip())
        self.assertTrue(prov["input_contract_hash"].startswith("sha256:"))
        self.assertTrue(prov["output_hash"].startswith("sha256:"))

    def test_silent_expensive_fallback_blocked(self):
        caps = _env_caps()
        caps[0]["available"] = False  # local_python (LOW) unavailable
        caps[1]["available"] = False  # native_subagent unavailable
        caps[2]["available"] = True   # remote_gpu (HIGH) available via fallback
        task = {
            "task_id": "t-102",
            "required_capabilities": ["python"],
            "fan_out": 1,
            "allow_expensive_fallback_confirmed": False,
        }
        res = ep.plan_execution(policy=_base_policy(), env_capabilities=caps, task_requirements=task)
        self.assertFalse(res["ok"])
        self.assertEqual("BLOCKED", res["status"])
        self.assertEqual("SILENT_EXPENSIVE_FALLBACK_BLOCKED", res["error_code"])

    def test_confirmed_expensive_fallback_allowed_when_explicitly_confirmed(self):
        caps = _env_caps()
        caps[0]["available"] = False
        caps[1]["available"] = False
        caps[2]["available"] = True
        task = {
            "task_id": "t-103",
            "required_capabilities": ["python", "gpu"],
            "fan_out": 1,
            "allow_expensive_fallback_confirmed": True,
        }
        res = ep.plan_execution(policy=_base_policy(), env_capabilities=caps, task_requirements=task)
        self.assertTrue(res["ok"], res)
        self.assertEqual("REMOTE_ENVIRONMENT", res["selected_layer"])
        self.assertEqual("FALLBACK", res["selection_mode"])

    def test_misattributed_native_subagent_blocked(self):
        caps = [
            {
                "backend": "native_subagent",
                "provider": "external-provider-x",
                "layer": "NATIVE_SUBAGENT",
                "cost_class": "MEDIUM",
                "capabilities": ["reasoning"],
                "available": True,
                "delegated_as_native": True,
            }
        ]
        task = {
            "task_id": "t-104",
            "required_capabilities": ["reasoning"],
            "host_provider": "host-a",
            "fan_out": 1,
        }
        res = ep.plan_execution(policy=_base_policy(), env_capabilities=caps, task_requirements=task)
        self.assertFalse(res["ok"])
        self.assertEqual("MISATTRIBUTED_NATIVE_SUBAGENT_BLOCKED", res["error_code"])

    def test_max_fan_out_exceeded_blocked(self):
        task = {"task_id": "t-105", "required_capabilities": ["python"], "fan_out": 8}
        res = ep.plan_execution(policy=_base_policy(), env_capabilities=_env_caps(), task_requirements=task)
        self.assertFalse(res["ok"])
        self.assertEqual("MAX_FAN_OUT_EXCEEDED", res["error_code"])

    def test_wayslate_plan_cli_register(self):
        parser = argparse.ArgumentParser(prog="wayslate")
        commands = parser.add_subparsers(required=True)
        wayslate_plan.register(commands)
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "policy.json").write_text(json.dumps(_base_policy()), encoding="utf-8")
            (d / "env.json").write_text(json.dumps(_env_caps()), encoding="utf-8")
            (d / "task.json").write_text(
                json.dumps({"task_id": "t-cli", "required_capabilities": ["python"], "fan_out": 1}),
                encoding="utf-8",
            )
            args = parser.parse_args([
                "plan",
                "--policy", str(d / "policy.json"),
                "--env", str(d / "env.json"),
                "--task", str(d / "task.json"),
                "--json",
            ])
            self.assertEqual(0, args.run(args))

    def test_environment_schema_reconciles_with_execution_plan_payloads(self):
        from jsonschema import Draft202012Validator, FormatChecker, ValidationError

        schema = json.loads((ROOT / "contracts" / "environment.schema.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema, format_checker=FormatChecker())

        # 1. Backend capability list accepted directly by tools/execution_plan.py validates cleanly
        caps = _env_caps()
        validator.validate(caps)

        # 2. Full ExecutionEnvironment record with optional backends validates cleanly and plans cleanly
        env_obj = {
            "version": 1,
            "deployment_id": "sample-project",
            "seat_id": "owner",
            "environment_id": "local-dev-1",
            "environment_class": "LOCAL_DEVICE",
            "status": "AVAILABLE",
            "profile_ref": "profiles/local.json",
            "capability_refs": ["cap:python", "cap:tests"],
            "observed_at": "2026-12-20T00:00:00Z",
            "freshness": "RUNTIME_SNAPSHOT",
            "authority": "deployment.json",
            "backends": caps,
        }
        validator.validate(env_obj)
        task = {"task_id": "t-env-obj", "required_capabilities": ["python", "tests"], "fan_out": 1}
        planned = ep.plan_execution(policy=_base_policy(), env_capabilities=env_obj, task_requirements=task)
        self.assertTrue(planned["ok"], planned)
        self.assertEqual("LOCAL_SCRIPT", planned["selected_layer"])

        # 3. UNAVAILABLE ExecutionEnvironment disables its backends
        unavailable_env = dict(env_obj, status="UNAVAILABLE")
        validator.validate(unavailable_env)
        blocked = ep.plan_execution(policy=_base_policy(), env_capabilities=unavailable_env, task_requirements=task)
        self.assertFalse(blocked["ok"])
        self.assertEqual("NO_SUFFICIENT_EXECUTION_BACKEND", blocked["error_code"])

        # 4. Malformed backend capability is rejected by schema
        with self.assertRaises(ValidationError):
            validator.validate([{"backend": "bad", "layer": "UNKNOWN_LAYER", "cost_class": "LOW", "capabilities": [], "available": True}])

    def test_all_23_contract_schemas_have_metadata_and_readme_entries(self):
        from jsonschema import Draft202012Validator

        contracts_dir = ROOT / "contracts"
        schemas = sorted(contracts_dir.glob("*.schema.json"))
        self.assertEqual(len(schemas), 23)
        readme = (contracts_dir / "README.md").read_text(encoding="utf-8")
        for path in schemas:
            data = json.loads(path.read_text(encoding="utf-8"))
            Draft202012Validator.check_schema(data)
            for field in ("$id", "title", "description"):
                self.assertIsInstance(data.get(field), str, f"{path.name} missing {field}")
                self.assertTrue(data[field].strip(), f"{path.name} empty {field}")
            self.assertIn(f"`{path.name}`", readme, f"{path.name} missing from contracts/README.md")


if __name__ == "__main__":
    unittest.main()

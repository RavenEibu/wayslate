import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from storage_connector import validate_connector_manifest


def manifest(**settings):
    return {
        "schema_version": "wayslate-storage-connector/v1",
        "connector_id": "storage",
        "backend_type": "git",
        "root_locator": "storage",
        "approval_mode": "git_pr",
        "capabilities": dict.fromkeys(("versioning", "atomic_cas", "offline_cache",
                                      "branch_review", "binary_attachments"), False),
        "auth": {"mode": "none"},
        **settings,
    }


class StorageBoundaryTests(unittest.TestCase):
    def test_default_and_invalid_boundary(self):
        self.assertEqual([], validate_connector_manifest(manifest()))
        for invalid in ("unknown", None, ["LOCAL_ONLY"]):
            self.assertTrue(any("invalid storage_boundary" in error for error in
                                validate_connector_manifest(manifest(storage_boundary=invalid))))

    def test_cloud_only_denies_cache_and_local_backends(self):
        config = manifest(storage_boundary="CLOUD_ONLY", root_locator="https://example.invalid/storage")
        self.assertEqual([], validate_connector_manifest(config))
        config["local_cache_dir"] = ""
        config["capabilities"]["offline_cache"] = True
        for backend in ("local_fs", "obsidian_vault"):
            config["backend_type"] = backend
            self.assertEqual(3, len(validate_connector_manifest(config)))

    def test_local_only_denies_remote_locators_and_push(self):
        config = manifest(storage_boundary="LOCAL_ONLY")
        self.assertEqual([], validate_connector_manifest(config))
        self.assertTrue(validate_connector_manifest(config, push_target="ref:remote"))
        for locator in ("https://example.invalid/repo", "git@example.invalid:repo", "//host/share",
                        "file://host/share", r"\\host\share"):
            with self.subTest(locator=locator):
                self.assertTrue(validate_connector_manifest({**config, "root_locator": locator}))
        self.assertTrue(validate_connector_manifest({**config, "backend_type": "s3_compatible"}))
        self.assertEqual([], validate_connector_manifest({**config, "root_locator": r"C:\store"}))

    def test_removable_detection_can_flag_root_and_cache_independently(self):
        config = manifest(storage_boundary="NO_REMOVABLE_MEDIA", local_cache_dir="cache")
        observed = []

        def detector(candidate):
            observed.append(candidate)
            return candidate.name == "cache"

        errors = validate_connector_manifest(config, removable_detector=detector)
        self.assertEqual([Path("storage"), Path("cache")], observed)
        self.assertEqual(["NO_REMOVABLE_MEDIA forbids local_cache_dir on removable media"], errors)
        config["root_locator"] = "https://example.invalid/repo"
        observed.clear()
        validate_connector_manifest(config, removable_detector=detector)
        self.assertEqual([Path("cache")], observed)

    def test_file_localhost_url_treated_as_local_for_boundary(self):
        errors = validate_connector_manifest(
            manifest(
                root_locator="file://localhost/media/usb/repo",
                storage_boundary="NO_REMOVABLE_MEDIA",
            ),
            removable_detector=lambda p: "usb" in str(p),
        )
        self.assertTrue(errors)

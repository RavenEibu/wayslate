"""Exercise cleanup errors without retrying or hiding the test itself."""
import errno
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tests._env import TemporaryWorkspace


class TemporaryWorkspaceTests(unittest.TestCase):
    def test_late_file_is_removed_after_partial_cleanup(self):
        with patch("tests._env.sys.platform", "darwin"), patch("tests._env.time.sleep") as pause:
            workspace = TemporaryWorkspace()
            root = Path(workspace.name)
            self.addCleanup(workspace.cleanup)
            home = root / "home"
            home.mkdir()
            original = tempfile.TemporaryDirectory.cleanup

            def late_file(directory):
                if not pause.called:
                    (home / "late").touch()
                    home.rmdir()  # raises ENOTEMPTY
                return original(directory)

            with patch.object(tempfile.TemporaryDirectory, "cleanup", late_file):
                workspace.cleanup()
            self.assertFalse(root.exists())
            pause.assert_called_once()

    def test_persistent_or_unrelated_errors_propagate(self):
        for platform, code, calls in (("darwin", errno.ENOTEMPTY, 4), ("linux", errno.ENOTEMPTY, 1),
                                      ("darwin", errno.EACCES, 1)):
            with self.subTest(platform=platform, code=code):
                workspace = TemporaryWorkspace()
                self.addCleanup(workspace.cleanup)
                with patch("tests._env.sys.platform", platform), patch("tests._env.time.sleep"), \
                        patch.object(tempfile.TemporaryDirectory, "cleanup", side_effect=OSError(code, "test")) as clean:
                    with self.assertRaises(OSError) as error:
                        workspace.cleanup()
                    self.assertEqual(error.exception.errno, code)
                    self.assertEqual(clean.call_count, calls)

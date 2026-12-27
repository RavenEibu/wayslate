import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_zipapp  # noqa: E402
from tools.wayslate import outputscan  # noqa: E402

CONTROLS = '[controls]\ndeny_terms = ["moonlight project", "internal-codename"]\nscan_output = true\n'


# Every value below is synthetic and put together here, so no file of this repository holds one: a scanner that reads
# the source, ours or a code host's, finds nothing.
VISA = "4" + "1" * 15
GROUPED = " ".join([VISA[:4], *["1" * 4] * 3])
CARDS = (VISA, GROUPED, GROUPED.replace(" ", "-"), GROUPED.replace(" ", "\u00a0"), GROUPED.replace(" ", "\u2011"),
         "4" + "2" * 12, "5" * 12 + "4" * 4, "22" + "21" + "0" * 11 + "9",
         "37" + "82822463" + "10005", "37" + "82 822463 " + "10005", "60" + "11" + "1" * 11 + "7", "30" + "5693" + "09025904")
MASK4 = ("x" * 4, "X" * 4, "*" * 4, "\u2022" * 4)
MASKED = (*("45" + f"32-{m}-1234" for m in MASK4), *(f"{m} {m} {m} 1234" for m in MASK4), *(f"{m}-{m}-{m}-1234" for m in MASK4),
          *("45" + f"32 {m} {m} 1234" for m in MASK4), "4532" + "12" + "*" * 6 + "1234", "X" * 12 + "1234",
          "37" + "82 " + "*" * 6 + " *0005", "**" + "45" + "32-xxxx-1234" + "**")
SECRETS = ("gh" + "p_" + "aB3" * 12, "github" + "_pat_" + "11AB" * 6, "gl" + "pat-" + "aB3_" * 5, "s" + "k-" + "aB3d" * 8,
           "s" + "k-ant-" + "api03-" + "aB3_" * 6, "s" + "k-proj-" + "aB3_" * 6, "AK" + "IA" + "Q7Z3" * 4,
           "AI" + "za" + "aB3d5" * 7, "xo" + "xb-" + "1234567890-abcd", "h" + "f_" + "aB3d5" * 7, "s" + "k_live_" + "aB3d" * 5)
LITERAL = "Tr0ub4dor" + "-and-3"  # a made-up password
KEYS = tuple("-----BEGIN " + f"{kind}PRIVATE KEY{tail}-----" for kind, tail in
             (("", ""), ("RSA ", ""), ("OPENSSH ", ""), ("ENCRYPTED ", ""), ("PGP ", " BLOCK")))


def git(repo, *args, check=True):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=T", "-c", "user.email=t@example.invalid", *args],
                          check=check, capture_output=True, text=True)


class Scan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.repo = self.base / "repo"
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.repo)], check=True)
        (self.repo / "keep.txt").write_text("fine\n", encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "seed")
        (self.base / "home" / "rules").mkdir(parents=True)
        (self.base / "home" / "rules" / "controls.toml").write_text(CONTROLS, encoding="utf-8")
        self.env = {"PATH": os.environ["PATH"], "HOME": str(self.base), "USERPROFILE": str(self.base), "WAYSLATE_HOME": str(self.base / "home"),
                    "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}

    def scan(self, *argv, command=None, **kwargs):
        command = command or [sys.executable, str(ROOT / "tools/bin/wayslate")]
        return subprocess.run([*command, "rules", "scan-output", *argv], cwd=self.repo, env=kwargs.pop("env", self.env),
                              capture_output=True, text=True, **kwargs)

    def stage(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        git(self.repo, "add", "-A")

    def test_a_term_in_an_added_line_fails_without_being_shown(self):
        self.stage("notes.md", "intro\nthe Moonlight Project is next\n")
        result = self.scan("--staged")
        self.assertEqual(result.returncode, 1)
        self.assertIn("diff notes.md:2", result.stderr)
        for stream in (result.stdout, result.stderr):
            self.assertNotIn("moonlight", stream.lower())

    def test_a_term_in_a_file_name_is_reported_without_the_name(self):
        self.stage("plans/internal-codename.md", "harmless\n")
        result = self.scan("--staged")
        self.assertEqual(result.returncode, 1)
        self.assertIn("name file 1", result.stderr)
        self.assertNotIn("codename", result.stderr.lower())

    def test_a_term_in_a_commit_message_fails(self):
        message = self.base / "msg"
        message.write_text("feat: add parser\n\nSee the moonlight project for context\n", encoding="utf-8")
        result = self.scan("--message", str(message))
        self.assertEqual(result.returncode, 1)
        self.assertIn("message line 3", result.stderr)
        self.assertNotIn("moonlight", result.stderr.lower())

    def test_clean_changes_and_lookalike_words_pass(self):
        self.stage("a.md", "moonlighting and project plans, a code name\n")
        self.assertEqual(self.scan("--staged").returncode, 0)

    def test_only_added_lines_count_and_removed_ones_do_not(self):
        self.stage("old.md", "the moonlight project\n")
        git(self.repo, "commit", "-qm", "old")
        (self.repo / "old.md").write_text("clean now\n", encoding="utf-8")
        git(self.repo, "add", "-A")
        self.assertEqual(self.scan("--staged").returncode, 0)

    def test_it_does_nothing_unless_the_control_is_on(self):
        self.stage("n.md", "moonlight project\n")
        (self.base / "home" / "rules" / "controls.toml").write_text(CONTROLS.replace("scan_output = true", ""),
                                                                    encoding="utf-8")
        self.assertEqual(self.scan("--staged", "--if-enabled").returncode, 0)
        self.assertEqual(self.scan("--staged").returncode, 1)  # asked for by hand, it still scans

    @unittest.skipIf(shutil.which("sh") is None, "needs a POSIX shell")
    def test_the_commit_hooks_stop_a_commit_from_the_portable_archive(self):
        pyz = build_zipapp.build_zipapp(self.base / "wayslate.pyz")
        hooks = self.repo / ".git" / "hooks"
        for name in ("pre-commit", "commit-msg"):
            shutil.copy(ROOT / "modules/product-guard/hooks" / name, hooks / name)
            (hooks / name).chmod(0o755)
        env = {**self.env, "PATH": "/usr/bin:/bin", "WAYSLATE": f"{sys.executable} -I {pyz}",
               "WAYSLATE_GATE_STATE": str(self.base / "state"), "XDG_CACHE_HOME": str(self.base / "cache")}
        self.stage("n.md", "the moonlight project\n")
        blocked = subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=T", "-c", "user.email=t@example.invalid",
                                  "commit", "-qm", "feat: add notes"], env=env, capture_output=True, text=True)
        self.assertNotEqual(blocked.returncode, 0)
        self.assertNotIn("moonlight", (blocked.stdout + blocked.stderr).lower())
        self.assertEqual(git(self.repo, "rev-list", "--count", "HEAD").stdout.strip(), "1")


    def test_cards_and_secrets_are_caught_with_no_terms_configured(self):
        (self.base / "home" / "rules" / "controls.toml").unlink()
        for value, kind in ((GROUPED, "payment-card"), (MASKED[0], "masked-card"), (SECRETS[0], "secret-token"),
                            (KEYS[1], "private-key")):
            with self.subTest(kind):
                self.stage("notes.md", f"intro\n\nsee {value} here\n")
                result = self.scan("--staged")
                self.assertEqual(result.returncode, 1)
                self.assertRegex(result.stderr, rf"diff notes\.md:3 \[{kind}:[0-9a-f]{{8}}\]")
                self.assertEqual(self.scan("--staged", "--if-enabled").returncode, 0)  # still only on request
        (self.base / "home" / "rules" / "controls.toml").write_text("[controls]\nscan_output = true\n", encoding="utf-8")
        self.assertEqual(self.scan("--staged", "--if-enabled").returncode, 1)

    def test_no_part_of_a_card_or_a_guessable_hash_is_shown(self):
        self.stage(f"invoices/{VISA}.md", f"card {GROUPED}\nagain {VISA}\n")
        message = self.base / "msg"
        message.write_text(f"add {GROUPED.replace(' ', '-')}\n", encoding="utf-8")
        reports = [self.scan("--staged", "--message", str(message)) for _ in range(2)]
        for report in reports:
            self.assertEqual((report.returncode, report.stdout), (1, ""))
            self.assertIn("name file 1", report.stderr)
            self.assertIn("(file name withheld):1", report.stderr)
            for part in ("1111", "invoices", hashlib.sha256(VISA.encode()).hexdigest()[:8]):
                self.assertNotIn(part, report.stderr)
        # One card is one fingerprint in a report, however it was written, and another one in the next report.
        prints = [set(re.findall(r"payment-card:([0-9a-f]{8})", report.stderr)) for report in reports]
        self.assertEqual([len(found) for found in prints], [1, 1])
        self.assertNotEqual(*prints)

    def test_a_line_that_looks_like_a_diff_header_is_still_scanned(self):
        self.stage("a.md", f"++ {GROUPED}\n@@ -1 +1 @@ {GROUPED}\nold\rmac {GROUPED}\npage\x0c {GROUPED}\n"
                           "++ the moonlight project\n")
        result = self.scan("--staged")
        for number in range(1, 6):
            self.assertIn(f"diff a.md:{number} ", result.stderr)

    def test_changes_that_git_cannot_read_are_an_error_and_not_a_clean_result(self):
        for argv in (("--range", "missing..HEAD"), ("--staged", "--repo", str(self.base))):
            result = self.scan(*argv)
            self.assertEqual((result.returncode, result.stdout), (2, ""), argv)
            self.assertIn("error: Git could not read the changes", result.stderr)
        self.assertEqual(self.scan("--range", "HEAD..HEAD").returncode, 0)

    def test_a_scan_that_read_nothing_is_an_error_and_not_a_clean_result(self):
        draft = self.base / "draft.md"
        draft.write_text("nothing private\n", encoding="utf-8")
        latin, archive = self.base / "latin.txt", self.base / "scan.docx"
        latin.write_bytes("se\u00f1or".encode("latin-1"))
        archive.write_bytes(b"PK\x03\x04\0\0text")
        layer = self.base / "case.toml"
        layer.write_text('[controls.audience.cloud]\ndeny_terms = ["harbor hall"]\n', encoding="utf-8")
        for argv, said in (((), "Nothing to scan"), (("--staged", "--identifiers"), "reads only --text or --message"),
                           (("--audience", "partner"), "Nothing to scan"),
                           (("--text", str(draft), "--project", str(self.base / "typo.toml")), "--project file does not exist"),
                           (("--text", str(draft), "--project", str(layer), "--audience", "clod"), "No controls define this"),
                           (("--text", str(latin)), "error:"), (("--text", str(archive)), "Not plain text")):
            with self.subTest(argv=argv[:1], said=said):
                result = self.scan(*argv)
                self.assertEqual((result.returncode, result.stdout), (2, ""), result.stderr)
                self.assertIn(said, result.stderr)
        self.assertEqual(self.scan("--text", str(draft), "--project", str(layer), "--audience", "cloud").returncode, 0)
        # A hook that is switched off still does nothing, whatever it was given.
        (self.base / "home" / "rules" / "controls.toml").unlink()
        self.assertEqual(self.scan("--if-enabled").returncode, 0)

    def test_identifiers_are_reported_only_on_request_and_never_shown(self):
        values = {"email": "sam" + "@example.invalid", "ip-address": "203.0.113.7", "numeric-date": "12/24/2026",
                  "long-number": "+1 (555) 010-0199"}
        text = self.base / "case.md"
        text.write_text("Notes\n" + "".join(f"{kind}: {value}\n" for kind, value in values.items()), encoding="utf-8")
        self.assertEqual(self.scan("--text", str(text)).returncode, 0)
        result = self.scan("--identifiers", "--text", str(text))
        self.assertEqual(result.returncode, 1)
        for line, (kind, value) in enumerate(values.items(), 2):
            self.assertRegex(result.stderr, rf"message line {line} \[{kind}:[0-9a-f]{{8}}\]")
            self.assertNotIn(value, result.stderr)
        self.assertEqual(self.scan("--identifiers", "--message", str(text)).returncode, 1)
        text.write_text("On day 12 [PARTY_1] paid about 40 thousand in the north, at 10:30, under section 4.2.\n", encoding="utf-8")
        self.assertEqual(self.scan("--identifiers", "--text", str(text)).returncode, 0)
        dotted = self.base / "host_time.txt"
        dotted.write_text("endpoint 192.0.2.1:443 at 2026-12-24T12:01:02Z\n", encoding="utf-8")
        hit = self.scan("--identifiers", "--text", str(dotted))
        self.assertEqual(hit.returncode, 1)
        self.assertRegex(hit.stderr, r"\[ip-address:[0-9a-f]{8}\]")
        self.assertRegex(hit.stderr, r"\[numeric-date:[0-9a-f]{8}\]")
        self.assertNotIn("192.0.2.1", hit.stderr)
        self.assertNotIn("2026-12-24", hit.stderr)

    def test_the_commit_scan_blocks_a_literal_password_when_it_is_on(self):
        self.stage("config.ini", f"[db]\nuser = sam\npassword = {LITERAL}\n")
        result = self.scan("--staged", "--if-enabled")
        self.assertEqual(result.returncode, 1)
        self.assertRegex(result.stderr, r"diff config\.ini:3 \[secret-value:[0-9a-f]{8}\]")
        self.assertNotIn(LITERAL[:6], result.stderr)

    def test_a_very_long_line_without_terms_is_scanned_and_not_an_error(self):
        (self.base / "home" / "rules" / "controls.toml").unlink()
        self.stage("bundle.js", "a " * 600_000 + "\n")
        self.assertEqual(self.scan("--staged").returncode, 0)


class BuiltIn(unittest.TestCase):
    def kinds(self, text):
        return [found.split(":")[0] for found, _ in outputscan.builtin_hits(text)]

    def test_each_value_is_found_once_with_its_line(self):
        for kind, values in (("payment-card", CARDS), ("masked-card", MASKED), ("secret-token", SECRETS), ("private-key", KEYS)):
            for index, value in enumerate(values):
                with self.subTest(kind=kind, index=index):
                    self.assertEqual(self.kinds(value), [kind])
                    found = outputscan.builtin_hits(f"first\r\nthe value is: {value}, noted\r\n")
                    self.assertEqual([number for _, number in found], [2])

    def test_what_stands_next_to_a_card_does_not_hide_it(self):
        for text in (f"{GROUPED} 123", f"{GROUPED} 12/29", f"2027 {GROUPED}", f"1234 {GROUPED} 999", f"card_{VISA}.txt",
                     f'"pan":"{VISA}",', f"**{GROUPED}**", f"No.{GROUPED}", f"({VISA})"):
            self.assertEqual(self.kinds(text), ["payment-card"], text.replace("1", "#"))
        self.assertEqual(self.kinds(f"{GROUPED}, {GROUPED}"), ["payment-card"] * 2)

    def test_other_long_numbers_are_not_cards(self):
        for text in (VISA[:-1] + "2",  # wrong check digit
                     "1766534400000", "1766534400000000", "1766534400000000000",  # milliseconds, micro, nano
                     VISA + "1" * 4, "a" + VISA, VISA + "f", "0." + VISA, VISA + ".5",
                     "1234 5678 1234 5670",  # passes the check digit, and no network issues it
                     "4" + "0" * 11 + "6",  # a barcode that also passes the check digit
                     "550e8400-4111-1111-1111-111111111111", "0" * 16, "4,111,111,111,111,111", "+1 415 555 0100",
                     "2026-12-24 10:20:30", "192.168.100.100", "1111 1111 1111 1111"):
            self.assertEqual(self.kinds(text), [], text)

    def test_placeholders_and_ordinary_code_pass(self):
        x4 = "X" * 4
        for text in ("-".join([x4] * 4), " ".join(["*" * 4] * 4), "xxx-xxx-1234", "XXX-XX-1234", "**** 1234", "**bold** 1234",
                     "555-0100", f"2026-{x4}-0001", f"{x4}-{x4}-1234", "*" * 40, "# 1234", "#### 1234", "x1234", "0xffff1234",
                     "|----|----|----|1234", "gh" + "p_" + "x" * 36, "AK" + "IA" + "X" * 16, "AK" + "IA" + "IOSFODNN7" + "EXAMPLE",
                     "s" + "k-" + "x" * 40, "s" + "k-learn-contrib-examples-and-more", "task-" + "a1" * 12,
                     "token = read_token()", "password: ask the owner", "-----BEGIN PUBLIC KEY-----",
                     "-----BEGIN CERTIFICATE-----", "the prefix is gh" + "p_ or s" + "k-"):
            self.assertEqual(self.kinds(text), [], text)

    def test_a_literal_password_or_key_next_to_its_name_is_found(self):
        for name in ("password", "Passwd", "PWD", "passphrase", "contrase\u00f1a", "contrasena", "api_key", "API-KEY", "apikey",
                     "access_key", "client-secret", "SECRET_KEY", "DB_PASSWORD"):
            for shape in ("{}={}", "{}: {}", '{} = "{}"', "**{}**: `{}`", '{{"{}": "{}"}}', "{} = '{}',"):
                text = shape.format(name, LITERAL)
                self.assertEqual(self.kinds(text), ["secret-value"], shape + " " + name)
        plain = "Abcd" + "ef12"  # letters and digits alone, and a sentence that ends right behind them
        for text in (f"The password: {plain}.", f"password: {plain}. Use it today", f"password: {plain}, thanks", f"password = {plain}..."):
            self.assertEqual(self.kinds(text), ["secret-value"], text.replace(plain, "VALUE"))
        self.assertEqual(self.kinds("pass" + "word = " + "abc" + "1234."), [])  # 7 chars before the dot: too short
        one, two = outputscan.builtin_hits(f"password={LITERAL}\napi_key: '{LITERAL}'\n")
        self.assertEqual((one[0], one[1], two[1]), (two[0], 1, 2))  # one value is one fingerprint, whatever its name
        dotted = "abcd" + "." + "1234"
        for sample in (f'password = "{dotted}"', f"password = {dotted}", f"api_key: '{dotted}'"):
            self.assertEqual(self.kinds(sample), ["secret-value"], sample.replace("1", "#"))
        q1, q2 = outputscan.builtin_hits(f'password = "{dotted}"\npassword = {dotted}\n')
        self.assertEqual(q1[0], q2[0])

    def test_a_value_with_dots_counts_when_the_parts_look_like_one(self):
        name, parts = "secret" + "_key", ("demo" + "123", "sample" + "456", "ghi" + "7890")
        for value in (".".join(parts[:2]), ".".join(parts)):
            for shape in ("{}={}", "{}: {}", '{} = "{}"'):
                self.assertEqual(self.kinds(shape.format(name, value)), ["secret-value"], shape)
        self.assertEqual(self.kinds("pass" + "word = " + "Alpha1." + "beta2"), ["secret-value"])  # short, and no name in code
        # Attributes, methods and file names, which have a digit on one side or little behind the dot.
        for rest in (" = s3.key1", " = config2.db1", " = env1.pass1", " = self.icinga2_secret", " = settings1.secret", " = backup1.p12", " = config1.read22222()", ": see page12.section"):
            self.assertEqual(self.kinds(name + rest), [], rest)

    def test_code_and_prose_about_passwords_pass(self):
        name = "pass" + "word"
        for rest in (" = read_secret1()", " = settings1.value", " = config2[key]", "=$DB_PASS1", "=${DB_PASS1}", ": ask the owner",
                     ": use 12 letters", " = None", "_hash1 = digest2(value)", "less login: enabled2024", " = <your-value-1>",
                     ": 1234567890", ": onlyletters", " = os.environ['DB_PASS1']", "=short1", " policy: rotate every90days"):
            self.assertEqual(self.kinds(name + rest), [], rest)

    def test_the_source_and_this_file_hold_no_value(self):
        for path in (Path(__file__), Path(outputscan.__file__)):
            self.assertEqual(outputscan.builtin_hits(path.read_text(encoding="utf-8")), [], path.name)


class Portable(unittest.TestCase):
    def test_the_archive_scans_without_an_installation(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            pyz = build_zipapp.build_zipapp(base / "wayslate.pyz")
            (base / "home" / "rules").mkdir(parents=True)
            (base / "home" / "rules" / "controls.toml").write_text(CONTROLS, encoding="utf-8")
            text = base / "t.txt"
            text.write_text("about the moonlight project\n", encoding="utf-8")
            env = {"PATH": "/nonexistent", "HOME": str(base), "USERPROFILE": str(base), "WAYSLATE_HOME": str(base / "home"),
                   "XDG_CACHE_HOME": str(base / "cache"), "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}
            run = subprocess.run([sys.executable, "-I", str(pyz), "rules", "scan-output", "--text", str(text)],
                                 cwd=base, env=env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 1, run.stderr)
            self.assertNotIn("moonlight", run.stderr.lower())


if __name__ == "__main__":
    unittest.main()

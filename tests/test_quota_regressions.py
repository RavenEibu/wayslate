"""What `quota` may not forget, ignore or run: one test for each defect found while reviewing it."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from tests._env import TemporaryWorkspace, isolated_env

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "tools/bin/wayslate"
sys.path.insert(0, str(ROOT / "tools"))

from wayslate import mcp_server, quota  # noqa: E402

MAPPED = 't3_windows = { session = "five_hour", weekly = "seven_day" }\n'
CONFIG = """schema = "wayslate-quota/v1"

[instances."alpha:one"]
provider = "alpha"
t3_instance_id = "alphaOne"
%s
[instances."beta:one"]
provider = "beta"

[task_routing.debug]
candidates = [{ provider = "alpha", model = "a1" }, { provider = "beta", model = "b1" }]
"""
NOON = "2026-12-30T12:00:00Z"


class Quota(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryWorkspace())).resolve()
        self.env = isolated_env(self.base)
        self.env.pop("T3CODE_THREAD_ID", None)
        self.cwd = self.base
        self.home = Path(self.env["WAYSLATE_HOME"])
        self.state = self.home / ".wayslate-state" / "quota"
        self.configure()

    def configure(self, windows=MAPPED):
        (self.home / "config").mkdir(parents=True, exist_ok=True)
        (self.home / "config/quota.toml").write_text(CONFIG % windows, encoding="utf-8")

    def cli(self, *args, now=NOON, code=0):
        result = subprocess.run([sys.executable, str(BIN), *args], cwd=self.cwd, env={**self.env, "WAYSLATE_QUOTA_NOW": now},
                                text=True, encoding="utf-8", capture_output=True, stdin=subprocess.DEVNULL)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def record(self, task, weight, now=NOON, *more):
        return self.cli("quota", "record", "--instance", "alpha:one", "--type", "debug", "--weight", str(weight), "--task-id", task,
                        *more, now=now)

    def status(self, now=NOON, probe=False):
        shown = json.loads(self.cli("quota", "status", "--json", *([] if probe else ["--no-probe"]), now=now).stdout)
        return next(one for one in shown["instances"] if one["instance"] == "alpha:one"), shown["warnings"]

    def used(self, now=NOON, probe=False):
        one, _ = self.status(now, probe)
        return one["effective_5h_pct"], one["effective_7d_pct"]

    def pick(self, *args, now=NOON):
        return json.loads(self.cli("quota", "pick", "--type", "debug", "--risk", "low", "--json", *args, now=now).stdout)

    def probe(self, checked, *windows, account="alphaOne"):
        """A `t3` that reports these windows, as (id, kind, used, reset)."""
        self.program("t3", {"accounts": [{"id": f"env:{account}", "limits": {"checkedAt": checked, "windows": [
            {"id": name, "kind": kind, "usedPercent": used, "resetsAt": reset} for name, kind, used, reset in windows]}}]})

    def program(self, name, reply):
        """A program in the PATH that prints this reply, or fails without one."""
        folder = self.base / "bin"
        folder.mkdir(exist_ok=True)
        payload = self.base / f"{name}.json"
        payload.write_text(json.dumps(reply), encoding="utf-8")
        tool = folder / (f"{name}.cmd" if os.name == "nt" else name)
        end = 1 if reply is None else 0
        script = f'@echo off\r\ntype "{payload}"\r\nexit /b {end}\r\n' if os.name == "nt" else f'#!/bin/sh\ncat "{payload}"\nexit {end}\n'
        tool.write_text(script, encoding="utf-8")
        tool.chmod(0o755)
        if not self.env.get("PATH", "").startswith(str(folder)):
            self.env["PATH"] = f"{folder}{os.pathsep}{self.env.get('PATH', '')}"


class Readings(Quota):
    def test_work_after_a_snapshot_counts_after_it_ends(self):
        self.cli("quota", "set", "alpha:one", "--used-5h", "10", "--reset-5h", "+4h", "--used-7d", "50", "--reset-7d", "+5d")
        for number in range(5):
            self.record(f"t{number}", 18, "2026-12-30T12:01:00Z")
        self.cli("quota", "complete", "--instance", "alpha:one", "--task-id", "t0", now="2026-12-30T12:05:00Z")
        self.assertEqual(self.used("2026-12-30T12:10:00Z"), (100.0, 65.0))
        self.assertEqual(self.used("2026-12-30T13:00:00Z"), (100.0, 65.0))
        self.assertEqual(self.pick("--provider", "alpha", "--no-probe", now="2026-12-30T13:00:00Z")["action"], "wait_for_reset")

    def test_work_after_a_probe_counts_until_the_next_one_or_the_reset(self):
        self.probe(NOON, ("five_hour", "session", 40, "2026-12-30T12:25:00Z"), ("seven_day", "weekly", 20, "2027-01-03T00:00:00Z"))
        self.record("t0", 30, "2026-12-30T12:01:00Z")
        self.assertEqual(self.used("2026-12-30T12:24:00Z", probe=True), (70.0, 25.0))
        self.assertEqual(self.used("2026-12-30T12:26:00Z", probe=True), (0.0, 25.0))  # the 5h window renewed, the weekly one did not
        self.record("t1", 6, "2026-12-30T12:27:00Z")
        self.assertEqual(self.used("2026-12-30T12:28:00Z", probe=True), (6.0, 26.0))

    def test_an_old_reading_without_a_reset_adds_no_more_than_its_window(self):
        self.probe("2026-12-29T12:00:00Z", ("five_hour", "session", 10, None), ("seven_day", "weekly", 20, None))
        self.record("yesterday", 60, "2026-12-29T13:00:00Z")
        self.record("today", 12, "2026-12-30T11:00:00Z")
        self.assertEqual(self.used(probe=True), (22.0, 32.0))

    def test_a_stale_probe_beats_an_older_snapshot(self):
        self.cli("quota", "set", "alpha:one", "--used-7d", "10", now="2026-12-28T12:00:00Z")
        self.probe("2026-12-30T11:29:00Z", ("five_hour", "session", 20, "2026-12-30T14:00:00Z"), ("seven_day", "weekly", 99, "2027-01-02T00:00:00Z"))
        self.assertEqual(self.used(probe=True), (20.0, 99.0))
        self.cli("quota", "set", "alpha:one", "--used-7d", "30", now="2026-12-30T11:40:00Z")
        self.assertEqual(self.used(probe=True), (20.0, 30.0))  # and a newer snapshot still corrects it

    def test_work_before_the_last_reading_or_reset_does_not_come_back(self):
        self.record("t0", 90, "2026-12-30T11:00:00Z")
        self.probe(NOON, ("five_hour", "session", 10, "2026-12-30T12:45:00Z"), ("seven_day", "weekly", 20, "2027-01-03T00:00:00Z"))
        for now, used in (("2026-12-30T12:29:00Z", 10.0), ("2026-12-30T12:31:00Z", 10.0), ("2026-12-30T12:46:00Z", 0.0)):  # stale after 30 minutes
            self.assertEqual(self.used(now, probe=True), (used, 20.0))

    def test_a_snapshot_starts_again_at_its_reset(self):
        self.record("t0", 90, "2026-12-30T10:00:00Z")
        self.record("t1", 90, "2026-12-30T10:00:00Z")
        self.cli("quota", "set", "alpha:one", "--used-5h", "50", "--reset-5h", "+25m", "--used-7d", "60", "--reset-7d", "+25m")
        self.assertEqual(self.used("2026-12-30T12:24:00Z"), (50.0, 60.0))
        self.assertEqual(self.used("2026-12-30T12:26:00Z"), (0.0, 0.0))
        self.record("t2", 6, "2026-12-30T12:27:00Z")
        self.assertEqual(self.used("2026-12-30T12:28:00Z"), (6.0, 1.0))
        self.cli("quota", "set", "alpha:one", "--used-5h", "7", now="2026-12-30T12:29:00Z")
        self.assertEqual(self.used("2026-12-30T12:30:00Z"), (7.0, 1.0))  # and calibrating one window keeps the other
        self.record("t3", 6, "2026-12-30T17:00:00Z")
        self.assertEqual(self.used("2026-12-30T17:40:00Z"), (6.0, 2.0))

    def test_a_measurement_beats_the_reset_of_an_older_snapshot(self):
        self.cli("quota", "set", "alpha:one", "--used-5h", "50", "--reset-5h", "+25m", now="2026-12-30T11:50:00Z")
        self.probe(NOON, ("five_hour", "session", 90, "2026-12-30T14:00:00Z"), ("seven_day", "weekly", 20, None))
        self.assertEqual(self.used("2026-12-30T12:20:00Z", probe=True), (90.0, 20.0))

    def test_an_account_that_t3_does_not_report_is_not_taken_for_an_empty_one(self):
        self.cli("quota", "set", "beta:one", "--used-5h", "60", "--used-7d", "60")
        weekly = ("seven_day", "weekly", 1, None)
        for name, account, windows, problem in (
            ("missing", "other", [weekly], "T3 reports no usage for 'alphaOne'"),
            ("unreadable", "alphaOne", [("five.hour", "session", 100, None), weekly], "a session window that cannot be read"),
        ):
            with self.subTest(name):
                self.configure("")
                self.probe(NOON, *windows, account=account)
                one, warnings = self.status(probe=True)
                self.assertIn(problem, " ".join(warnings))
                self.assertIn(problem, self.cli("quota", "doctor", code=1).stdout)
                shown = self.pick()
                self.assertIn(problem, " ".join(shown["warnings"]))
                self.assertEqual([one["instance"] for one in shown["candidates"]], ["beta:one", "alpha:one"])
                self.assertIn("usage unknown", " ".join(shown["candidates"][1]["reasons"]))
        self.assertNotIn("usage unknown", str(self.pick("--no-probe")))  # without T3 the ledger is all there is, for every account
        self.cli("quota", "set", "alpha:one", "--used-5h", "5", "--used-7d", "5")
        self.assertEqual(self.pick()["picks"][0]["instance"], "alpha:one")

    def test_the_last_reading_stays_when_t3_does_not_answer(self):
        self.probe(NOON, ("five_hour", "session", 99, "2026-12-30T14:00:00Z"), ("seven_day", "weekly", 40, "2027-01-08T00:00:00Z"))
        self.assertEqual(self.used(probe=True), (99.0, 40.0))
        self.program("t3", None)
        one, warnings = self.status("2026-12-30T12:01:00Z", probe=True)
        self.assertEqual((one["effective_5h_pct"], one["effective_7d_pct"], one["source"]), (99.0, 40.0, "t3-cached"))
        self.assertIn("t3 usage limits exited 1", " ".join(warnings))
        self.assertEqual(self.pick("--provider", "alpha", now="2026-12-30T12:40:00Z")["action"], "wait_for_reset")
        self.record("t0", 6, "2026-12-30T14:01:00Z")
        self.assertEqual(self.used("2026-12-30T14:02:00Z", probe=True), (6.0, 41.0))
        self.probe("2026-12-30T14:03:00Z", ("five_hour", "session", 1, None), account="other")
        one, warnings = self.status("2026-12-30T14:03:00Z", probe=True)
        self.assertEqual((one["effective_7d_pct"], warnings), (41.0, ["alpha:one: T3 reports no usage for 'alphaOne'. Check t3_instance_id"]))
        self.program("t3", None)
        self.assertEqual(self.used("2027-01-07T12:00:00Z", probe=True), (0.0, 0.0))  # older than the longest window, it says nothing

    def test_calibrating_one_window_keeps_the_measurement_of_the_other(self):
        self.cli("quota", "set", "alpha:one", "--used-5h", "50", "--reset-5h", "+25m")
        self.probe("2026-12-30T12:20:00Z", ("five_hour", "session", 95, "2026-12-30T14:00:00Z"), ("seven_day", "weekly", 20, None))
        for more in ([], ["--reset-5h", "+4h"]):  # a reset alone says nothing about what was used
            self.cli("quota", "set", "alpha:one", "--used-7d", "22", *more, now="2026-12-30T12:31:00Z")
            self.assertEqual(self.used("2026-12-30T12:32:00Z", probe=True), (95.0, 22.0))
        self.cli("quota", "set", "alpha:one", "--used-5h", "30", now="2026-12-30T12:33:00Z")
        one, _ = self.status("2026-12-30T12:34:00Z", probe=True)
        self.assertEqual((one["effective_5h_pct"], one["resets_5h_at"]), (30.0, "2026-12-30T14:00:00Z"))  # not the reset that passed

    def test_no_probe_uses_the_last_reading_and_runs_nothing(self):
        self.probe(NOON, ("five_hour", "session", 99, "2026-12-30T14:00:00Z"), ("seven_day", "weekly", 40, "2027-01-03T00:00:00Z"))
        self.assertEqual(self.used(), (0.0, 0.0))  # nothing saved yet
        self.used(probe=True)
        self.probe("2026-12-30T12:01:00Z", ("five_hour", "session", 1, None), ("seven_day", "weekly", 1, None))
        one, warnings = self.status("2026-12-30T12:02:00Z")
        self.assertEqual((one["effective_5h_pct"], one["source"], warnings), (99.0, "t3-cached", []))
        self.assertEqual(self.pick("--provider", "alpha", "--no-probe", now="2026-12-30T12:02:00Z")["action"], "wait_for_reset")

    def test_a_saved_reading_without_a_reset_lasts_as_long_as_its_window(self):
        self.probe(NOON, ("five_hour", "session", 99, None), ("seven_day", "weekly", 40, None))
        self.used(probe=True)
        self.program("t3", None)
        self.record("t0", 6, "2026-12-30T16:00:00Z")
        self.assertEqual(self.used("2026-12-30T16:59:00Z", probe=True), (100.0, 41.0))
        one, warnings = self.status("2026-12-30T17:00:00Z", probe=True)
        self.assertEqual((one["effective_5h_pct"], one["effective_7d_pct"], len(warnings)), (6.0, 41.0, 1))

    def test_an_answer_without_windows_measures_nothing(self):
        self.configure("")
        self.probe(NOON)
        self.assertIn("T3 reports no usage for 'alphaOne'", " ".join(self.status(probe=True)[1]))
        self.probe(NOON, ("five_hour", "session", 99, None), ("seven_day", "weekly", 40, None))
        self.assertEqual(self.used(probe=True), (99.0, 40.0))
        self.probe("2026-12-30T12:01:00Z")
        self.assertEqual(self.used("2026-12-30T12:01:00Z", probe=True), (99.0, 40.0))

    def test_a_time_needs_its_zone(self):
        for command in (["cooldown", "--instance", "alpha:one", "--reset-at"], ["set", "alpha:one", "--used-5h", "99", "--reset-5h"],
                        ["set", "alpha:one", "--used-7d", "99", "--reset-7d"]):
            for time in ("2026-12-30 14:00", "2026-12-30T14:00:00", "2026-12-31"):
                self.assertIn("a time needs its zone", self.cli("quota", *command, time, code=1).stderr)
            self.assertIn("with its zone", " ".join(self.cli("quota", command[0], "--help").stdout.split()))
        self.assertIn("until 2026-12-30T17:00:00Z", self.cli("quota", "cooldown", "--instance", "alpha:one", "--reset-at", "2026-12-30 14:00-03:00").stdout)

    def test_saving_a_reading_leaves_a_damaged_file_for_doctor(self):
        self.state.mkdir(parents=True)
        (self.state / "snapshots.json").write_text("{", encoding="utf-8")
        (self.state / "snapshots.json").chmod(0o600)
        self.probe(NOON, ("five_hour", "session", 99, None), ("seven_day", "weekly", 40, None))
        self.assertEqual(self.used(probe=True), (99.0, 40.0))
        self.assertIn("is ignored", self.cli("quota", "doctor", code=1).stdout)

    def test_windows_are_found_by_kind_when_the_config_names_none(self):
        self.configure("")
        self.probe("2026-12-30T11:59:00Z", ("five_hour", "session", 100, "2026-12-30T14:00:00Z"), ("seven_day", "weekly", 40, "2027-01-02T00:00:00Z"))
        self.assertEqual(self.used(probe=True), (100.0, 40.0))
        self.assertEqual(self.pick("--provider", "alpha")["action"], "wait_for_reset")
        self.cli("quota", "doctor")

    def test_a_reading_that_cannot_be_used_is_reported(self):
        for windows, reported, problem in (
            ('t3_windows = { session = "five_hours", weekly = "seven_day" }\n', [("five_hour", "session", 100, None)], "'five_hours'"),
            ("", [("a", "session", 100, None), ("b", "session", 1, None)], "2 session windows (a, b)"),
            ("", [("a", "", 100, None)], "marked as session"),
        ):
            with self.subTest(problem):
                self.configure(windows)
                self.probe(NOON, *reported, ("seven_day", "weekly", 1, None))
                self.assertIn(problem, " ".join(self.status(probe=True)[1]))
                self.assertIn(problem, " ".join(self.pick()["warnings"]))
                self.assertIn(problem, self.cli("quota", "doctor", code=1).stdout)
        self.configure("")
        self.probe(NOON, ("a", "session", 100, "2026-12-30T11:59:00Z"), ("b", "session", 98, None), ("c", "session", 1, None))
        self.assertEqual(self.used(probe=True)[0], 98.0)  # of several windows, the highest that has not renewed
        self.assertEqual(self.pick("--provider", "alpha")["action"], "wait_for_reset")

    def test_a_block_without_a_known_end_has_no_reset_to_wait_for(self):
        self.cli("quota", "set", "alpha:one", "--used-5h", "90", "--reset-5h", "+1h", "--used-7d", "99")
        self.assertIsNone(self.pick("--provider", "alpha", "--no-probe")["earliest_reset_at"])
        self.cli("quota", "set", "alpha:one", "--used-7d", "99", "--reset-7d", "+2d")
        self.assertEqual(self.pick("--provider", "alpha", "--no-probe")["earliest_reset_at"], "2027-01-01T12:00:00Z")
        self.cli("quota", "set", "alpha:one", "--used-5h", "90", "--used-7d", "99", "--reset-7d", "+2d")
        self.assertEqual(self.pick("--provider", "alpha", "--no-probe", "--allow-reserve")["earliest_reset_at"], "2027-01-01T12:00:00Z")


class State(Quota):
    def test_a_repeated_task_counts_once_in_its_window(self):
        self.record("t0", 5)
        self.record("t0", 5, "2026-12-30T12:25:00Z")
        self.assertEqual(self.used("2026-12-30T12:26:00Z")[0], 5.0)
        self.cli("quota", "complete", "--instance", "alpha:one", "--task-id", "t0", now="2026-12-30T12:30:00Z")
        self.record("t0", 5, "2026-12-30T12:31:00Z")  # another attempt
        self.record("t0", 5, "2026-12-30T12:32:00Z")
        self.assertEqual(self.used("2026-12-30T12:33:00Z")[0], 10.0)
        self.record("t0", 5, "2026-12-30T17:32:00Z")
        self.assertEqual(self.used("2026-12-30T17:33:00Z")[0], 5.0)

    def test_a_torn_row_does_not_swallow_the_next_one(self):
        self.record("t0", 10)
        with (self.state / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write('{"seq": 2, "ts": "2026-12-3')
        self.record("t1", 10)
        one, warnings = self.status()
        self.assertEqual((one["effective_5h_pct"], warnings), (20.0, ["skipped 1 unreadable row(s) in events.jsonl"]))

    def test_the_store_without_directory_handles_ends_a_torn_row_too(self):  # the one that Windows uses
        folder = self.base / "store"
        folder.mkdir()
        store = quota._StateStore(folder)
        store.append_jsonl("events.jsonl", {"n": 1})
        with (folder / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write('{"n"')
        store.append_jsonl("events.jsonl", {"n": 2})
        self.assertEqual((folder / "events.jsonl").read_text(encoding="utf-8").split("\n"), ['{"n": 1}', '{"n"', '{"n": 2}', ""])

    def test_a_line_separator_in_a_note_keeps_the_row(self):
        self.record("t0", 10, NOON, "--note", "one\u2028two\u0085three")
        one, warnings = self.status()
        self.assertEqual((one["effective_5h_pct"], warnings), (10.0, []))

    def test_a_value_of_another_type_does_not_stop_the_command(self):
        self.record("t0", 10)
        with (self.state / "events.jsonl").open("a", encoding="utf-8") as stream:
            for weight in ('"abc"', "[1]", "NaN", "-50", "null"):
                stream.write(f'{{"seq": 2, "ts": "{NOON}", "kind": "dispatch", "instance": "alpha:one", "weight": {weight}}}\n')
        (self.state / "snapshots.json").write_text('{"manual": ["x"], "_usage_cache": ["x"]}', encoding="utf-8")
        one, warnings = self.status()
        self.assertEqual((one["effective_5h_pct"], warnings), (10.0, ["skipped 5 unreadable row(s) in events.jsonl"]))
        self.cli("quota", "set", "alpha:one", "--used-5h", "33")
        self.assertEqual(self.used()[0], 33.0)

    def test_doctor_reports_state_that_the_other_commands_cannot_read(self):
        self.state.mkdir(parents=True)
        for name, text, problem in (("cooldowns.json", "", "`quota pick` stops"),
                                    ("cooldowns.json", '{"beta:one": null}', "1 corrupted"),
                                    ("snapshots.json", "{", "is ignored"),
                                    ("snapshots.json", '{"manual": []}', "wrong type in manual"),
                                    ("events.jsonl", "{\n", "1 unreadable row")):
            with self.subTest(name=name, text=text):
                path = self.state / name
                path.write_text(text, encoding="utf-8")
                path.chmod(0o600)
                self.assertIn(problem, self.cli("quota", "doctor", "--no-probe", code=1).stdout)
                path.unlink()
        self.cli("quota", "doctor", "--no-probe")

    def test_gc_keeps_what_a_window_still_counts(self):
        self.record("t0", 60, "2026-12-28T12:00:00Z")
        self.record("old", 60, "2026-12-20T12:00:00Z")
        shown = self.cli("quota", "gc", "--days", "1").stdout
        self.assertIn("pruned 1 old events", shown)
        self.assertIn("kept the last 7 days instead of 1", shown)
        self.assertEqual(self.used()[1], 10.0)

    def test_a_window_longer_than_a_week_counts_whole(self):
        self.configure("windows = { weekly_mins = 43200 }\n")
        self.record("t0", 60, "2026-12-10T12:00:00Z")
        self.assertEqual(self.used()[1], 10.0)
        self.cli("quota", "gc")
        self.assertEqual(self.used()[1], 10.0)


class Commands(Quota):
    def test_doctor_reads_the_usage_command_too(self):
        self.configure('usage_cmd = "fake-usage"\n')
        reply = {"command": {"data": {"groups": [{"buckets": [
            {"id": "a", "window": "5h", "remaining_fraction": 0.5}, {"id": "b", "window": "5h", "remaining_fraction": 0.1}]}]}}}
        self.program("fake-usage", reply)
        self.assertIn("2 session windows (a, b)", " ".join(self.status(probe=True)[1]))
        self.assertIn("2 session windows (a, b)", self.cli("quota", "doctor", code=1).stdout)
        self.program("fake-usage", {})
        self.assertIn("usage missing groups", self.cli("quota", "doctor", code=1).stdout)
        one, _ = self.status("2026-12-30T12:05:00Z", probe=True)
        self.assertEqual((one["effective_5h_pct"], one["source"].split("/")[0]), (90.0, "5h:usage-cached"))

    def test_the_default_pool_can_be_asked_for(self):
        self.assertEqual(self.pick("--pool", "primary", "--provider", "alpha", "--no-probe")["picks"][0]["instance"], "alpha:one")

    def test_the_word_quota_changes_no_other_command(self):
        lesson = ("-m", "Ask someone@example.invalid for the dump")
        self.cli("learn", "quota", *lesson)
        for command in (("quota", "status"), ("route-log", "summary"), ("gov", "route-log", "summary")):
            with self.subTest(command):
                self.assertNotIn("example.invalid", self.cli(*command, "someone@example.invalid", code=3).stderr)

    def test_a_project_cannot_plant_a_program(self):
        self.probe(NOON, ("five_hour", "session", 40, None), ("seven_day", "weekly", 20, None))
        self.cwd = self.base / "project"
        self.cwd.mkdir()
        windows = os.name == "nt"  # it looks in the current folder first, and elsewhere a relative entry of the PATH does that
        ran = self.base / "ran"
        for name in ("t3", "helper"):
            planted = self.cwd / (f"{name}.cmd" if windows else name)
            planted.write_text(f'@echo off\r\necho ran> "{ran}"\r\n' if windows else f'#!/bin/sh\ntouch "{ran}"\n', encoding="utf-8")
            planted.chmod(0o755)
        self.env["PATH"] = f".{os.pathsep}{self.env['PATH']}"
        self.assertEqual(self.used(probe=True), (40.0, 20.0))
        self.assertFalse(ran.exists())
        real = self.base / "bin" / ("t3.cmd" if windows else "t3")
        if windows:  # a program that starts another one by its name, as the ones that npm installs do
            real.replace(real.with_name("helper.cmd"))
            real.write_text("@echo off\r\nhelper\r\n", encoding="utf-8")
            self.assertEqual(self.used("2026-12-30T12:01:00Z", probe=True), (40.0, 20.0))
            self.assertFalse(ran.exists())
        real.unlink()
        self.assertIn("t3 CLI not in PATH", " ".join(self.status(probe=True)[1]))
        self.assertFalse(ran.exists())

    def test_an_mcp_client_cannot_choose_the_config(self):
        project = self.base / "project"
        project.mkdir()
        tool = Path(sys.executable).stem.lower()
        (project / "quota.toml").write_text(f'schema = "wayslate-quota/v1"\n[instances."a:a"]\nprovider = "a"\nusage_cmd = "{tool}"\n', encoding="utf-8")
        (project / "usage").write_text("open('ran', 'w').close()\n", encoding="utf-8")
        here = Path.cwd()
        path = f"{Path(sys.executable).parent}{os.pathsep}{self.env.get('PATH', '')}"
        self.addCleanup(mcp_server.set_policy)
        self.addCleanup(os.chdir, here)
        with patch.dict(os.environ, {**self.env, "PATH": path, "WAYSLATE_QUOTA_NOW": NOON}, clear=True):
            os.chdir(project)
            for read_only in (True, False):
                mcp_server.set_policy(read_only=read_only, shared_only=False, profile="full")
                answer = mcp_server.call_tool("wayslate_quota", {"action": "status", "config": str(project / "quota.toml")})
                self.assertTrue(answer["isError"])
                self.assertIn("config is not accepted", answer["content"][0]["text"])
        self.assertFalse((project / "ran").exists())
        listed, = (one for one in mcp_server.TOOLS if one["name"] == "wayslate_quota")
        self.assertNotIn("config", listed["inputSchema"]["properties"])

    def test_the_documents_name_what_an_mcp_client_has(self):
        text = (ROOT / "docs/cli.md").read_text(encoding="utf-8")
        listed, = (one for one in mcp_server.TOOLS if one["name"] == "wayslate_quota")
        line, = (line for line in text.splitlines() if line.startswith("An MCP client calls"))
        for action in listed["inputSchema"]["properties"]["action"]["enum"]:
            self.assertIn(f"`{action}`", line)
        self.assertIn("`gc` and `doctor` are only commands", line)


if __name__ == "__main__":
    unittest.main()

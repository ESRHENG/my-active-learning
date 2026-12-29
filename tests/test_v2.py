"""Acceptance tests for the five v1.1 review findings and the v2 workflow."""

import json
import os
import sqlite3
import sys
import unittest
from contextlib import closing

import test_cli

NOTE = dict(test_cli.NOTE, symptom="导出后中文文件名乱码", fix="用 UTF-8 重新导出")


class LearningV2(unittest.TestCase):
    setUp = test_cli.CliTest.setUp
    cli = test_cli.CliTest.cli
    check = test_cli.CliTest.check
    passing = test_cli.CliTest.passing

    def seed(self):
        self.passing()
        return self.cli("save", "encoding", "trial", data=NOTE)

    def test_check_for_unrelated_method_cannot_grant_success(self):
        self.seed()
        self.check("other", "assert 2 + 3 == 5")
        self.cli("confirm", "encoding", "other", "--version", "1", data="加法通过", rc=2)
        self.assertEqual(self.cli("find")[0]["uses"], 1)
        self.assertEqual(self.cli("find")[0]["evidence"], NOTE["evidence"])

    def test_newer_failures_invalidate_older_pass_with_another_id(self):
        first = self.seed()
        self.passing("old")
        (self.a / "fixed").unlink()
        for n in range(3):
            self.check("bad-" + str(n), rc=1)
        self.cli("confirm", "encoding", "old", "--version", "1", data="过去的结果", rc=2)
        record = self.cli("find", "--all")[0]
        self.assertEqual(record["failures"], 3)
        self.assertEqual(record["state"], "recheck")
        self.assertLess(record["confidence"], first["confidence"])
        self.assertFalse(self.cli("find"))
        self.passing("restored")
        current = self.cli("confirm", "encoding", "restored", "--version", "1", data="复测通过")
        self.assertEqual(current["state"], "active")

    def test_same_directory_new_repository(self):
        self.seed()
        moved = self.base / "moved"
        self.a.rename(moved)
        (self.a / ".git").mkdir(parents=True)
        self.assertFalse(self.cli("find"))
        self.assertEqual(self.cli("find", cwd=moved)[0]["name"], "encoding")

    def test_search_variants_and_aliases(self):
        self.seed()
        for term in ("导出中文文件名乱码", "中文文件名变成问号", "utf8", "UTF-8", "导出后中文文件名乱码"):
            self.assertEqual(self.cli("find", term)[0]["name"], "encoding", term)
        self.assertFalse(self.cli("find", "大象搬家"))

    def test_cosmetic_changes_and_reverts_do_not_count(self):
        self.seed()
        self.passing("rev")
        for fix in (NOTE["fix"] + "。", "  用   UTF-8 重新导出！"):
            self.cli(
                "save", "encoding", "rev", "--version", "1", data=dict(NOTE, fix=fix, reason="排版"), rc=2
            )
        self.cli(
            "save",
            "encoding",
            "rev",
            "--version",
            "1",
            data=dict(NOTE, fix="先识别文件编码，再以 UTF-8 导出", reason="支持混合文件"),
        )
        self.passing("revert")
        rollback = self.cli("save", "encoding", "revert", "--version", "2", data=dict(NOTE, reason="回退"))
        self.assertEqual(rollback["improvements"], 1)
        self.assertFalse(rollback["suggest_skill"])

    def test_failed_and_successful_reflections_and_costs(self):
        command = ["check", "--method", "encoding", "example", "--", sys.executable, "-c", test_cli.TEST]
        self.cli(*command, rc=1)
        reflection = {"tried": "修改输入", "why": "格式错误", "next": "检查编码"}
        self.cli("reflect", "example", data=dict(reflection, saved_minutes=15, basis="对照计时"), rc=2)
        self.cli("reflect", "example", data=reflection)
        self.assertEqual(self.cli("lessons", "格式")[0]["status"], "fail")
        self.assertFalse(self.cli("find"))
        (self.a / "fixed").touch()
        self.cli(*command)
        self.cli("save", "encoding", "example", data=NOTE)
        self.assertIsNone(self.cli("report", "--json")["reported_minutes_saved"])
        self.cli("reflect", "example", data=dict(reflection, saved_minutes=15, basis="20 分钟降至 5 分钟"))
        report = self.cli("report", "--days", "7", "--json")
        self.assertEqual(report["reported_minutes_saved"], 15)
        self.assertEqual(report["reflections"], 2)
        self.assertEqual(report["failed_checks"], 1)
        self.assertEqual(report["reproduced_then_passed"], 1)
        self.assertEqual(self.cli("find")[0]["failures"], 0)
        self.cli("forget", "encoding", "--yes")
        self.assertFalse(self.cli("lessons"))
        self.assertEqual(self.cli("report", "--json")["successful_tasks"], 0)

    def test_pending_transfer_needs_local_retest(self):
        self.seed()
        packet = self.cli("export", "encoding")
        self.assertEqual(set(packet), {"format", "name", "note"})
        b = self.b
        command = ["check", "--method", "encoding", "before", "--", sys.executable, "-c", test_cli.TEST]
        (b / "fixed").touch()
        self.cli(*command, cwd=b)
        self.cli("import", data=packet, cwd=b)
        self.cli("import", data=packet, cwd=b)
        self.assertEqual(len(self.cli("pending", cwd=b)), 1)
        self.assertFalse(self.cli("find", cwd=b))
        self.cli("save", "encoding", "before", data=NOTE, cwd=b, rc=2)
        self.cli("export", "encoding", cwd=b, rc=2)
        self.cli(*command, cwd=b)
        self.assertEqual(self.cli("save", "encoding", "before", data=NOTE, cwd=b)["uses"], 1)
        self.assertFalse(self.cli("pending", cwd=b))
        self.cli("import", data=packet, cwd=b, rc=2)
        self.assertEqual(self.cli("find")[0]["uses"], 1)

    def test_import_validation_and_no_command_execution(self):
        packet = {"format": "my-active-learning/2", "name": "sample", "note": NOTE}
        for data in [
            dict(packet, command="run"),
            dict(packet, uses=999),
            dict(packet, note=dict(NOTE, source="token=sample")),
            dict(packet, note=dict(NOTE, review="unchecked")),
            dict(packet, name="../bad"),
        ]:
            self.cli("import", data=data, rc=2)
        self.assertFalse(self.cli("pending"))
        self.cli("import", data=dict(packet, note=dict(NOTE, fix="touch forbidden")))
        self.assertFalse((self.a / "forbidden").exists())
        self.cli("forget", "sample", "--yes")
        self.assertFalse(self.cli("pending"))

    def test_expired_method_and_environment(self):
        self.seed()
        good = self.cli("find", "--env", "Python 3")[0]
        bad = self.cli("find", "--env", "Swift")[0]
        self.assertLess(bad["confidence"], good["confidence"])
        with closing(sqlite3.connect(next(self.home.rglob("*.db")))) as db, db:
            db.execute("UPDATE notes SET updated=updated-181*86400")
        self.assertEqual(self.cli("find"), [])
        self.assertEqual(self.cli("report", "--json")["current"]["recheck"], ["encoding"])
        self.cli("export", "encoding", rc=2)

    def test_optional_local_vectors(self):
        self.seed()
        vectors = {"query": [1, 0], "items": {"encoding": {"version": 1, "vector": [1, 0.15]}}}
        self.assertEqual(self.cli("find", "--vectors", data=vectors)[0]["name"], "encoding")
        vectors["items"]["encoding"]["version"] = 2
        self.assertFalse(self.cli("find", "--vectors", data=vectors))
        vectors["query"] = [1]
        self.cli("find", "--vectors", data=vectors, rc=2)

    def test_v1_import_is_opt_in_read_only_and_untrusted(self):
        import hashlib

        key = hashlib.sha256(json.dumps(os.path.normcase(str(self.a.resolve()))).encode()).hexdigest()[:32]
        old = self.home / "v1" / (key + ".db")
        old.parent.mkdir(parents=True)
        with closing(sqlite3.connect(old)) as db, db:
            db.executescript("""CREATE TABLE notes(name TEXT,retired TEXT);
                                CREATE TABLE journal(seq INTEGER,name TEXT,snapshot TEXT,evidence TEXT);
                                INSERT INTO notes VALUES('encoding',NULL),('retired','obsolete');""")
            for name in ("encoding", "retired"):
                db.execute(
                    "INSERT INTO journal VALUES(1,?,?,?)",
                    (
                        name,
                        json.dumps({k: v for k, v in NOTE.items() if k != "evidence"}),
                        NOTE["evidence"],
                    ),
                )
        original = old.read_bytes()
        self.assertTrue(self.cli("doctor")["legacy_available"])
        self.assertFalse(self.cli("find"))
        self.cli("migrate", rc=2)
        self.assertEqual(self.cli("migrate", "--yes"), {"pending": 1})
        self.assertEqual(self.cli("migrate", "--yes"), {"already-pending": 1})
        self.assertFalse(self.cli("find"))
        self.assertEqual(self.cli("pending")[0]["unverified"], NOTE)
        self.assertEqual(original, old.read_bytes())

    def test_shareable_svg_omits_identifying_data(self):
        import subprocess
        import xml.etree.ElementTree as ET

        self.seed()
        output = subprocess.check_output(
            [sys.executable, str(test_cli.CLI), "report", "--svg"], env=self.env, cwd=self.a
        ).decode("utf-8")
        self.assertEqual(ET.fromstring(output).tag, "{http://www.w3.org/2000/svg}svg")
        for secret in ["encoding", NOTE["symptom"], NOTE["evidence"], str(self.a), "trial"]:
            self.assertNotIn(secret, output)

    def test_wrong_method_and_failed_attempt_are_not_exportable(self):
        self.seed()
        self.cli("check", "--method", "encoding", "new", "--", sys.executable, "-c", "pass", rc=2)
        (self.a / "fixed").unlink()
        self.check("regression", rc=1)
        self.cli("export", "encoding", rc=2)
        self.cli("card", "encoding", rc=2)
        self.passing("regression")
        self.cli("export", "encoding", rc=2)
        self.cli("confirm", "encoding", "regression", "--version", "1", data="复测正常")
        self.assertEqual(self.cli("export", "encoding")["name"], "encoding")

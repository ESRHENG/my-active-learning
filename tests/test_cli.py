"""Black-box tests. Every invocation uses a disposable project and data directory."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / "skills/my-active-learning/scripts/learn.py"
NOTE = dict(symptom="CSV 读取字段名时出现 BOM", environment="Python 3", fix="用 utf-8-sig 读取",
            source="本地复现", evidence="带 BOM 和不带 BOM 的文件都读到正确表头")
TEST = "from pathlib import Path; assert Path('fixed').exists()"


class CliTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.home = self.base / "personal data #1"
        self.a, self.b = self.base / "project A", self.base / "另一个项目"
        for repo in (self.a, self.b):
            (repo / ".git").mkdir(parents=True)
        self.env = dict(os.environ, MY_ACTIVE_LEARNING_HOME=str(self.home), PYTHONUTF8="1")

    def cli(self, *args, cwd=None, data="", rc=0):
        text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
        p = subprocess.run([sys.executable, str(CLI), *args], cwd=cwd or self.a, env=self.env,
                           input=text, capture_output=True, text=True, encoding="utf-8", timeout=20)
        self.assertEqual(p.returncode, rc, p.stderr + p.stdout)
        self.assertNotIn("Traceback", p.stderr if rc == 2 else "")
        if rc or not p.stdout:
            return p.stderr
        return json.loads(p.stdout)

    def check(self, run="trial", code=TEST, **kwargs):
        return self.cli("check", run, "--", sys.executable, "-c", code, **kwargs)

    def passing(self, run="trial"):
        (self.a / "fixed").touch()
        self.check(run)

    def create(self):
        self.passing()
        return self.cli("save", "csv", "trial", data=NOTE)

    def test_empty_search_and_git_root(self):
        self.assertEqual(self.cli("find"), [])
        self.assertFalse(self.home.exists())
        self.create()
        sub = self.a / "child"
        sub.mkdir()
        self.assertEqual(self.cli("find", "bom", cwd=sub)[0]["name"], "csv")
        self.assertEqual(self.cli("find", "表头"), [])
        self.assertEqual(self.cli("find", "读取")[0]["uses"], 1)
        self.assertFalse(self.cli("find", cwd=self.b))
        self.assertFalse(self.cli("--shared", "find"))
        self.assertFalse(self.cli("--project", str(sub), "find", cwd=sub))

    def test_reproduction_and_deduplication(self):
        self.check(rc=1)
        self.cli("save", "csv", "trial", data=NOTE, rc=2)
        self.check(code="pass", rc=2)
        self.passing()
        self.assertEqual(self.cli("save", "csv", "trial", data=NOTE)["reproduced"], 1)
        duplicate = self.cli("save", "csv", "trial", data=NOTE)
        self.assertEqual(duplicate["status"], "already-recorded")
        self.cli("save", "copy", "trial", data=NOTE, rc=2)
        self.check(rc=2)
        self.assertEqual(len(self.cli("history", "csv")), 1)

    def test_failed_rerun_invalidates_pass(self):
        self.passing()
        (self.a / "fixed").unlink()
        self.check(rc=1)
        self.cli("save", "csv", "trial", data=NOTE, rc=2)
        self.assertFalse(self.cli("find"))

    def test_expired_check(self):
        self.passing()
        with closing(sqlite3.connect(next(self.home.rglob("*.db")))) as db, db:
            db.execute("UPDATE checks SET checked=checked-86401")
        self.cli("save", "csv", "trial", data=NOTE, rc=2)
        self.passing()
        self.assertEqual(self.cli("save", "csv", "trial", data=NOTE)["uses"], 1)

    def test_shared_proof_is_bound_to_its_project(self):
        self.cli("--shared", "check", "trial", "--", sys.executable, "-c", "pass")
        self.cli("--shared", "save", "csv", "trial", data=NOTE, cwd=self.b, rc=2)
        self.cli("--shared", "save", "csv", "trial", data=NOTE)
        self.assertEqual(self.cli("--shared", "find", cwd=self.b)[0]["name"], "csv")
        self.assertFalse(self.cli("find"))
        self.assertFalse(self.cli("find", cwd=self.b))

    def test_sensitive_text_and_bad_json(self):
        self.passing()
        for value in ["Bearer example-credential", "https://example.org/?key=private",
                      "/Users/example/private", "10.1.2.3", "user@example.org", "password=private"]:
            error = self.cli("save", "csv", "trial", data=dict(NOTE, source=value), rc=2)
            self.assertNotIn(value, error)
        for value in ["{", "[]", {"symptom": "x"}, dict(NOTE, source=1)]:
            self.cli("save", "csv", "trial", data=value, rc=2)
        self.assertFalse(self.cli("find"))
        self.cli("save", "csv", "trial", data=NOTE)

    def test_privacy_of_storage(self):
        self.check(code="import sys; print('transient-output', file=sys.stderr)")
        self.cli("save", "csv", "trial", data=NOTE)
        path = next(self.home.rglob("*.db"))
        for value in (b"transient-output", str(self.a).encode(), str(sys.executable).encode()):
            self.assertNotIn(value, path.read_bytes())
        if os.name == "posix":
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertFalse(list(self.a.rglob("*.db")))

    def test_revision_control_and_promotion(self):
        self.create()
        for version in (1, 2):
            task = "revision-" + str(version)
            self.passing(task)
            data = dict(NOTE, environment="Python 3." + str(version + 9), reason="补充一个实测版本")
            self.cli("save", "csv", task, "--version", "0", data=data, rc=2)
            self.cli("save", "csv", task, "--version", str(version), data=data)
        for i in (4, 5):
            task = "task-" + str(i)
            self.passing(task)
            current = self.cli("confirm", "csv", task, "--version", "3", data="原回归测试通过")
            self.assertEqual(current["suggest_skill"], i == 5)
        self.assertFalse(self.cli("promotion", "csv", "declined")["suggest_skill"])
        history = self.cli("history", "csv")
        self.assertEqual([h["version"] for h in history], [3, 3, 3, 2, 1])
        self.assertEqual(history[-1]["snapshot"]["fix"], NOTE["fix"])

    def test_retire_and_forget(self):
        self.create()
        self.cli("retire", "csv", data="已不适用")
        self.assertFalse(self.cli("find"))
        self.assertTrue(self.cli("find", "--all")[0]["retired"])
        self.passing("new")
        self.cli("confirm", "csv", "new", "--version", "1", data="不应通过", rc=2)
        self.cli("save", "csv", "new", "--version", "1",
                 data=dict(NOTE, fix="先检查文件编码", reason="排除错误编码"))
        self.assertFalse(self.cli("find")[0]["retired"])
        self.cli("forget", "csv", rc=2)
        self.cli("forget", "csv", "--yes")
        self.assertEqual(self.cli("history", "csv"), [])
        with closing(sqlite3.connect(next(self.home.rglob("*.db")))) as db, db:
            self.assertEqual(db.execute("SELECT count(*) FROM checks").fetchone()[0], 0)
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_concurrent_writers_do_not_double_count(self):
        self.create()
        self.passing("retry")
        def confirm(_):
            return self.cli("confirm", "csv", "retry", "--version", "1", data="复测通过")
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(confirm, range(8)))
        self.assertEqual(sum(r.get("status") == "already-recorded" for r in results), 7)
        self.assertEqual(self.cli("find")[0]["uses"], 2)


if __name__ == "__main__":
    unittest.main()

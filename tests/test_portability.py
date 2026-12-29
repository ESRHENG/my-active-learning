"""Exercise the distributed files from fresh installs, not from the working tree."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "install.py"
SOURCE = ROOT / "skills/my-active-learning"
INPUT = {"symptom": "输入为空", "environment": "本地测试", "fix": "检查输入长度",
         "evidence": "非空和空输入均符合预期", "source": "受控测试"}


class Portability(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.home = Path(box.name).resolve() / "测试 home"
        self.project = self.home / "work"
        self.project.mkdir(parents=True)
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home), PYTHONUTF8="1")
        for name in ("CODEX_HOME", "MY_ACTIVE_LEARNING_HOME"):
            self.env.pop(name, None)

    def call(self, *args, rc=0, data="", env=None):
        p = subprocess.run([sys.executable, *map(str, args)], env=env or self.env, cwd=self.project,
                           text=True, encoding="utf-8", capture_output=True, input=data, timeout=30)
        self.assertEqual(p.returncode, rc, p.stderr)
        return p.stdout

    def install(self, *args):
        entry = Path(self.call(INSTALLER, *args).strip())
        self.assertEqual(entry.read_bytes(), (SOURCE / "SKILL.md").read_bytes())
        self.assertTrue((entry.parent / "references/portable.md").is_file())
        return entry.parent / "scripts/learn.py"

    def save(self, tool, env=None):
        self.call(tool, "check", "demo", "--", sys.executable, "-c", "assert len('') == 0", env=env)
        result = self.call(tool, "save", "blank", "demo", data=json.dumps(INPUT), env=env)
        self.assertEqual(json.loads(result)["uses"], 1)

    def test_host_layouts_and_private_scopes(self):
        for label, namespace in (("claude-code", "claude"), ("cursor", "cursor"), ("openclaw", "openclaw"),
                                 ("workbuddy", "workbuddy"), ("agents", "agents"), ("codex", "codex")):
            with self.subTest(label=label):
                tool = self.install(label)
                self.assertEqual(tool.parents[3], self.home / ("." + namespace))
                diagnostics = json.loads(self.call(tool, "doctor"))
                self.assertEqual(diagnostics["mode"], "cli")
                self.assertEqual(diagnostics["storage"], namespace)
                self.assertFalse(diagnostics["has_database"])
                self.assertEqual(json.loads(self.call(tool, "find")), [])
                self.save(tool)
                self.assertEqual(json.loads(self.call(tool, "find", "为空"))[0]["fix"], INPUT["fix"])
                if label != "codex":
                    self.assertFalse((self.home / ".codex").exists())

    def test_custom_install_and_no_clobber(self):
        directory = self.home / "another agent" / "skills"
        cmd = [INSTALLER, "custom", "--dir", directory]
        self.call(*cmd, "--dry-run")
        self.assertFalse(directory.exists())
        tool = self.install(*cmd[1:])
        self.assertEqual(json.loads(self.call(tool, "doctor"))["storage"], "portable")
        tool.write_text("private edits", encoding="utf-8")
        self.call(*cmd, rc=2)
        self.assertEqual(tool.read_text(encoding="utf-8"), "private edits")
        self.assertFalse(list(self.home.rglob("*.db")))

    def test_card_is_readonly_scoped_and_skips_retired_notes(self):
        tool = self.install("agents")
        self.call(tool, "card", "blank", rc=2)
        self.assertFalse(list(self.home.rglob("*.db")))
        self.save(tool)
        md = self.call(tool, "card", "blank")
        for text in INPUT.values():
            self.assertIn(text, md)
        self.assertNotIn(str(self.home), md)
        self.assertNotIn("demo", md)
        self.call(tool, "--shared", "card", "blank", rc=2)
        self.assertEqual(json.loads(self.call(tool, "find"))[0]["uses"], 1)
        self.call(tool, "retire", "blank", data="已过期")
        self.call(tool, "card", "blank", rc=2)

    def test_explicit_data_directory_can_bridge_tools(self):
        a, b = self.install("claude-code"), self.install("cursor")
        env = dict(self.env, MY_ACTIVE_LEARNING_HOME=str(self.home / "chosen"))
        self.save(a, env=env)
        self.assertEqual(json.loads(self.call(b, "find")), [])
        self.assertEqual(json.loads(self.call(b, "find", env=env))[0]["name"], "blank")
        self.call(a, "find", env=dict(self.env, MY_ACTIVE_LEARNING_HOME="relative"), rc=2)

    def test_codex_isolated_v2_layout(self):
        self.env["CODEX_HOME"] = str(self.home / "legacy")
        cli = self.install("codex")
        self.save(cli)
        self.assertEqual(len(list((self.home / "legacy/skill-data/my-active-learning/v2").glob("*.db"))), 1)
        other = self.install("openclaw")
        self.assertEqual(json.loads(self.call(other, "find")), [])

    def test_missing_sqlite_advises_portable_without_writing(self):
        tool = self.install("claude-code")
        code = "import runpy,sys; sys.modules['sqlite3']=None; sys.argv=sys.argv[1:]; runpy.run_path(sys.argv[0],run_name='__main__')"
        out = json.loads(self.call("-c", code, tool, "doctor"))
        self.assertEqual(out["mode"], "portable")
        self.assertIsNone(out["sqlite"])
        self.assertFalse(list(self.home.rglob("*.db")))


if __name__ == "__main__":
    unittest.main()

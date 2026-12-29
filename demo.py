"""A local demonstration using transient data, without editing the caller's project."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

CLI = Path(__file__).resolve().parent / "skills/my-active-learning/scripts/learn.py"
TEST = """from pathlib import Path
from subprocess import run
import sys
expected = "blue"
for folder in [Path.cwd() / "app", Path.cwd()]:
    p = run([sys.executable, str(Path.cwd() / "app/read.py")], cwd=folder,
            text=True, capture_output=True)
    if p.returncode or p.stdout.strip() != expected:
        sys.exit("Could not read the bundled file from " + folder.name)
"""


def main():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        project = root / "project"
        app = project / "app"
        app.mkdir(parents=True)
        (app / "color.txt").write_text("blue", encoding="utf-8")
        (project / "color.txt").write_text("red", encoding="utf-8")
        (project / "test.py").write_text(TEST, encoding="utf-8")
        program = app / "read.py"
        program.write_text("from pathlib import Path\nprint(Path('color.txt').read_text())\n", encoding="utf-8")

        def run(*args, expect=0, data=None):
            p = subprocess.run(
                [sys.executable, str(CLI), *args], cwd=project, capture_output=True,
                env=dict(os.environ, MY_ACTIVE_LEARNING_HOME=str(root / "home"), PYTHONUTF8="1"),
                text=True, encoding="utf-8", input=json.dumps(data) if data else "",
            )
            if p.returncode != expect:
                raise RuntimeError(p.stderr or p.stdout)
            return json.loads(p.stdout) if p.stdout else None

        check = ("check", "--method", "bundled-file", "demo-one", "--", sys.executable, "test.py")
        run(*check, expect=1)
        print("1  FAIL   从父目录启动时读到了同名的错误文件")
        run("reflect", "demo-one", data={"tried":"从启动目录读取", "why":"同名文件内容不同", "next":"按脚本所在位置读取"})
        program.write_text("from pathlib import Path\nprint(Path(__file__).with_name('color.txt').read_text())\n",
                           encoding="utf-8")
        run(*check)
        print("2  PASS   同一测试通过，两个目录下都读到了 blue")
        note = dict(symptom="启动目录改变时误读同名文件", environment="Python，数据随脚本存放",
                    fix="用脚本路径定位内置文件，避免依赖启动目录", source="本地双目录回归测试",
                    evidence="项目目录和脚本目录都返回 blue，同名的 red 文件未被误读")
        run("save", "bundled-file", "demo-one", data=note)
        found = run("find", "同名文件")
        if len(found) != 1 or found[0]["reproduced"] != 1:
            raise RuntimeError("Expected one reproduced fix")
        print("3  FOUND  " + found[0]["fix"])
        if not run("lessons", "同名文件"):
            raise RuntimeError("Missing failure review")
        packet = run("export", "bundled-file")
        run("--shared", "import", data=packet)
        if run("--shared", "find") or len(run("--shared", "pending")) != 1:
            raise RuntimeError("Imported evidence must remain pending")
        stats = run("report", "--json")
        if stats["failed_checks"] != 1 or stats["successful_tasks"] != 1:
            raise RuntimeError("Unexpected report counts")
        print("4  REVIEW 失败有记录，导入后需重新验证，报告只计 1 次成功")
    print("5  CLEAN  演示项目和临时记录均已清理")


if __name__ == "__main__":
    main()

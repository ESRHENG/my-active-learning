"""Install one fresh copy of the skill without modifying any agent configuration."""
import argparse
import os
from pathlib import Path
import shutil
import sys

NAME = "my-active-learning"
SOURCE = Path(__file__).resolve().parent / "skills" / NAME
TARGETS = {"claude-code": ".claude", "cursor": ".cursor", "openclaw": ".openclaw",
           "workbuddy": ".workbuddy", "agents": ".agents", "codex": ".codex"}
FILES = ("SKILL.md", "LICENSE", "agents/openai.yaml", "references/commands.md",
         "references/portable.md", "scripts/learn.py")


def install():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=sorted(TARGETS) + ["custom"])
    parser.add_argument("--dir", type=Path, help="Parent skills directory for the custom target")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if (args.target == "custom") != (args.dir is not None):
        parser.error("Use --dir only with custom, e.g. install.py custom --dir /path/to/skills")
    if args.dir is not None:
        base = args.dir.expanduser()
    else:
        root = Path.home() / TARGETS[args.target]
        if args.target == "codex" and os.environ.get("CODEX_HOME"):
            root = Path(os.environ["CODEX_HOME"]).expanduser()
        base = root / "skills"
    dest = base.resolve() / NAME
    if dest.exists() or dest.is_symlink():
        parser.error(f"Already exists. No changes made. Back up your copy first: {dest}")
    if not all((SOURCE / f).is_file() for f in FILES):
        parser.error("Incomplete repository. No changes made.")
    if args.dry_run:
        print(dest)
        return
    dest.mkdir(parents=True, exist_ok=False)
    try:
        for filename in FILES:
            target = dest / filename
            target.parent.mkdir(exist_ok=True)
            shutil.copyfile(SOURCE / filename, target)
    except Exception:
        shutil.rmtree(dest)
        raise
    print(dest / "SKILL.md")


if __name__ == "__main__":
    try:
        install()
    except OSError as error:
        sys.exit(str(error))

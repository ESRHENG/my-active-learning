#!/usr/bin/env python3
"""Project-local, evidence-backed troubleshooting notes. Python 3.9+."""

import argparse
from contextlib import closing, contextmanager
import hashlib
import html
import json
import os
from pathlib import Path
import re
try:
    import sqlite3
except ImportError:
    sqlite3 = None
import subprocess
import sys
import time
import unicodedata
import uuid

TTL = 24 * 60 * 60
FIELDS = {"symptom", "environment", "fix", "evidence", "source"}
BLOCKED = re.compile(
    r"(?i)(?:github_pat_|gh[pousr]_|sk-|AKIA)[a-z0-9_-]{12,}|"
    r"-----BEGIN [^\n]*PRIVATE KEY|(?:bearer|basic)\s+[\w+./=-]{8,}|"
    r"(?:api[-_]?key|token|secret|password|cookie|authorization)[\"']?\s*[:=]\s*\S+|"
    r"(?:/Users/|/home/|[a-z]:[\\/]Users[\\/])|[\w.+-]+@[\w.-]+\.\w{2,}|"
    r"https?://(?:[^/\s]*@|\S*[?#]\S*=)|"
    r"\b(?:127|10)\.\d+\.\d+\.\d+|\b(?:192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+"
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS checks(
    run TEXT PRIMARY KEY, project TEXT NOT NULL, signature TEXT NOT NULL,
    nonce TEXT NOT NULL, checked INTEGER NOT NULL, status TEXT NOT NULL,
    failed INTEGER NOT NULL, consumed_by TEXT
);
CREATE TABLE IF NOT EXISTS notes(
    name TEXT PRIMARY KEY, retired TEXT, promotion TEXT, updated INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS journal(
    seq INTEGER PRIMARY KEY, name TEXT NOT NULL REFERENCES notes ON DELETE CASCADE,
    run TEXT UNIQUE NOT NULL REFERENCES checks, version INTEGER NOT NULL,
    snapshot TEXT, evidence TEXT NOT NULL, rationale TEXT, recorded INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS journal_by_name ON journal(name, seq);
"""


class InputError(Exception):
    """A message safe to display without echoing untrusted content."""


def require(condition, message):
    if not condition:
        raise InputError(message)


def clean(value, limit=1600):
    require(isinstance(value, str) and 1 <= len(value.strip()) <= limit, "Empty or oversized text.")
    value = value.strip()
    require(not BLOCKED.search(unicodedata.normalize("NFKC", value)), "Sensitive-looking text. Rewrite the input without private details.")
    require(not any(unicodedata.category(c) in ("Cc", "Cf") and c not in "\n\t" for c in value),
            "Unexpected control character.")
    return value


def key(value):
    require(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value), "Use lowercase words, digits and hyphens.")
    return clean(value, 64)


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=True).encode()).hexdigest()


def storage():
    """Prefer an explicit private location. Preserve v1.0 data for Codex installations."""
    if os.environ.get("MY_ACTIVE_LEARNING_HOME"):
        base = Path(os.environ["MY_ACTIVE_LEARNING_HOME"]).expanduser()
        require(base.is_absolute(), "MY_ACTIVE_LEARNING_HOME must be an absolute private directory.")
        return "custom", base.resolve() / "v1"
    skill_folder = Path(__file__).resolve().parents[1]
    parent = skill_folder.parent.parent
    scope = parent.name if skill_folder.parent.name == "skills" else ""
    if scope in (".claude", ".cursor", ".openclaw", ".workbuddy", ".agents"):
        host = scope[1:]
        return host, Path.home() / ".local" / "share" / "my-active-learning" / host / "v1"
    codex = os.environ.get("CODEX_HOME")
    if scope == ".codex" or (codex and parent == Path(codex).expanduser().resolve()):
        base = Path(codex or Path.home() / ".codex").expanduser().resolve()
        return "codex", base / "skill-data" / "my-active-learning" / "v1"
    return "portable", Path.home() / ".local" / "share" / "my-active-learning" / "portable" / "v1"


def doctor(path):
    """Report capabilities without creating a data directory or launching a subprocess."""
    parent = path.parent
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    writable = parent.is_dir() and os.access(parent, os.W_OK | os.X_OK)
    if path.exists():
        writable = writable and path.is_file() and os.access(path, os.R_OK | os.W_OK)
    output = {"python": sys.version.split()[0], "sqlite": getattr(sqlite3, "sqlite_version", None),
              "storage": storage()[0], "writable_hint": writable, "has_database": path.is_file(),
              "mode": "cli" if sqlite3 and writable and sys.version_info >= (3, 9) else "portable"}
    print(json.dumps(output, ensure_ascii=False, indent=2))


def card(note):
    """Render one selected active method as inert, portable Markdown."""
    require(note and not note["retired"], "Choose an active method from this project.")
    lines = ["### " + key(note["name"]), "",
             "历史经验，仅供当前项目核对。在目标环境重新验证后再采用。", ""]
    for label, field in [("问题", "symptom"), ("适用条件", "environment"), ("做法", "fix"),
                         ("历史验证结果", "evidence"), ("来源", "source")]:
        text = clean(note[field])
        lines.append("- " + label + " | " + html.escape(" ".join(text.splitlines())).replace("[", "&#91;").replace("]", "&#93;"))
    lines.append("- 版本 | " + str(note["version"]))
    return "\n".join(lines)


def workspace(args):
    here = Path.cwd().resolve()
    if args.project:
        root = Path(args.project).expanduser().resolve(strict=True)
        require(root.is_dir(), "Expected a project directory.")
    else:
        root = next((p for p in (here, *here.parents) if (p / ".git").exists()), here)
    project = digest(os.path.normcase(str(root)))[:32]
    _, folder = storage()
    return root, project, folder / (("shared" if args.shared else project) + ".db")


@contextmanager
def transaction(db):
    with db:
        db.execute("BEGIN IMMEDIATE")
        yield


def verify(db, args, project, root):
    """Reserve a fresh attempt before running. Interrupted checks must never certify a fix."""
    require(args.command, "Add a test command after --.")
    require(Path.cwd().resolve().is_relative_to(root), "Run the check inside the selected project.")
    signature = digest([str(Path.cwd().resolve().relative_to(root)), args.command])
    nonce = uuid.uuid4().hex
    now = int(time.time())
    with transaction(db):
        db.execute("DELETE FROM checks WHERE consumed_by IS NULL AND checked < ?", (now - TTL,))
        previous = db.execute("SELECT * FROM checks WHERE run=?", (args.run,)).fetchone()
        if previous:
            require(previous["consumed_by"] is None, "Run already recorded. Start a different task with a new run.")
            require(previous["project"] == project and previous["signature"] == signature,
                    "Different project, directory or command. Choose a new run.")
        db.execute("""INSERT INTO checks VALUES(?,?,?,?,?,'running',0,NULL)
                      ON CONFLICT(run) DO UPDATE SET nonce=excluded.nonce, checked=excluded.checked,
                      status='running'""", (args.run, project, signature, nonce, now))
    try:
        rc = subprocess.run(args.command, shell=False, stdin=subprocess.DEVNULL).returncode
    except OSError:
        raise InputError("Could not start the check. Verify the executable and working directory.") from None
    result = "pass" if rc == 0 else "fail"
    with transaction(db):
        changed = db.execute("""UPDATE checks SET checked=?, status=?, failed=max(failed,?)
                                WHERE run=? AND nonce=?""",
                             (int(time.time()), result, int(rc != 0), args.run, nonce))
        require(changed.rowcount, "A later attempt superseded this check.")
    print(f"[{args.run}] {result} (exit {rc})", file=sys.stderr)
    return rc if 0 <= rc <= 255 else 1


def read_note(db, name):
    row = db.execute("""SELECT n.*, j.snapshot, j.version FROM notes n JOIN journal j USING(name)
                        WHERE n.name=? AND j.snapshot IS NOT NULL ORDER BY seq DESC LIMIT 1""", (name,)).fetchone()
    if not row:
        return None
    note = dict(row)
    note.update(json.loads(note.pop("snapshot")))
    stats = db.execute("""SELECT count(*) AS uses, sum(failed) AS reproduced
                          FROM journal JOIN checks USING(run) WHERE name=?""", (name,)).fetchone()
    note.update(dict(stats))
    note["evidence"] = db.execute("SELECT evidence FROM journal WHERE name=? ORDER BY seq DESC LIMIT 1",
                                  (name,)).fetchone()[0]
    note["suggest_skill"] = bool(not note["retired"] and not note["promotion"] and
                                 note["uses"] >= 5 and note["version"] >= 3)
    return note


def parse_note(raw):
    try:
        item = json.loads(raw)
    except json.JSONDecodeError:
        raise InputError("Expected one JSON object on stdin.") from None
    require(isinstance(item, dict) and set(item) in (FIELDS, FIELDS | {"reason"}),
            "Expected symptom, environment, fix, evidence, source and optional reason.")
    return {k: clean(v) for k, v in item.items()}


def store_result(db, args, project):
    payload = sys.stdin.read(12001)
    require(len(payload) <= 12000, "Use a shorter summary.")
    now = int(time.time())
    with transaction(db):
        receipt = db.execute("SELECT * FROM checks WHERE run=? AND project=?", (args.run, project)).fetchone()
        require(receipt and receipt["status"] == "pass", "A passing check in this project is required.")
        if receipt["consumed_by"]:
            require(receipt["consumed_by"] == args.name, "This run already belongs to another note.")
            return {"status": "already-recorded", "name": args.name}
        require(0 <= now - receipt["checked"] <= TTL, "Check expired. Verify again.")
        old = read_note(db, args.name)
        snapshot = reason = None
        if args.action == "confirm":
            require(old and not old["retired"], "Confirm requires an active note.")
            require(old["version"] == args.version, "Review the latest revision before confirming.")
            version = old["version"]
            evidence = clean(payload)
        else:
            note = parse_note(payload)
            reason = note.pop("reason", None)
            evidence = note.pop("evidence")
            version = 1
            if old:
                require(args.version == old["version"], "Review the latest revision and pass --version N.")
                changed = any("".join(old[k].casefold().split()) != "".join(note[k].casefold().split())
                              for k in ("fix", "environment"))
                require(changed and reason, "Revisions need a changed fix or environment and a reason.")
                version = old["version"] + 1
            else:
                require(not reason and args.version is None, "Omit reason and --version for a new note.")
            snapshot = json.dumps(note, ensure_ascii=False, sort_keys=True)
        db.execute("""INSERT INTO notes VALUES(?,NULL,NULL,?)
                      ON CONFLICT(name) DO UPDATE SET retired=NULL, updated=excluded.updated""", (args.name, now))
        db.execute("UPDATE checks SET consumed_by=? WHERE run=?", (args.name, args.run))
        db.execute("""INSERT INTO journal(name, run, version, snapshot, evidence, rationale, recorded)
                      VALUES(?,?,?,?,?,?,?)""", (args.name, args.run, version, snapshot, evidence, reason, now))
        return read_note(db, args.name)


def lookup(db, args):
    terms = {unicodedata.normalize("NFKC", x).casefold() for x in args.terms if x.strip()}
    matches = []
    for row in db.execute("SELECT name, retired FROM notes ORDER BY updated DESC, name"):
        if row["retired"] and not args.all:
            continue
        note = read_note(db, row["name"])
        weights = {"name": 6, "symptom": 5, "environment": 3, "fix": 1}
        rank = sum(max((w for k, w in weights.items() if term in unicodedata.normalize("NFKC", note[k]).casefold()), default=0)
                   for term in terms)
        if rank or not terms:
            matches.append((rank, note))
    matches.sort(key=lambda pair: (-pair[0], bool(pair[1]["retired"]), -pair[1]["updated"]))
    return [note for _, note in matches[:args.limit]]


def manage(db, args):
    name = args.name
    if args.action == "history":
        rows = db.execute("""SELECT version, recorded, failed AS reproduced, evidence, rationale, snapshot
                             FROM journal JOIN checks USING(run) WHERE name=? ORDER BY seq DESC""", (name,))
        entries = [dict(row) for row in rows]
        for entry in entries:
            if entry["snapshot"]:
                entry["snapshot"] = json.loads(entry["snapshot"])
        return entries
    explanation = clean(sys.stdin.read()) if args.action == "retire" else None
    with transaction(db):
        require(read_note(db, name), "Unknown method.")
        if args.action == "retire":
            db.execute("UPDATE notes SET retired=? WHERE name=?", (explanation, name))
        elif args.action == "forget":
            require(args.yes, "Specify --yes to delete this note and its history.")
            db.execute("DELETE FROM notes WHERE name=?", (name,))
            db.execute("DELETE FROM checks WHERE consumed_by=?", (name,))
            return {"forgotten": name}
        elif args.action == "promotion":
            require((args.state == "linked") == bool(args.skill), "Only linked needs a skill name.")
            state = args.state
            if args.skill:
                target = key(args.skill)
                require(target != "my-active-learning", "Cannot link to this skill.")
                state = "linked:" + target
            db.execute("UPDATE notes SET promotion=? WHERE name=?", (state, name))
        return read_note(db, name)


def options():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", help="Explicit root, otherwise the nearest Git root or current directory")
    cli.add_argument("--shared", action="store_true", help="Use the separate local shared collection")
    actions = cli.add_subparsers(dest="action", required=True)
    actions.add_parser("doctor", help="Check local capabilities without writing or running tests")
    actions.add_parser("card", help="Print a single active method as Markdown").add_argument("name")
    search = actions.add_parser("find", help="Rank matches by name, symptom, environment and fix")
    search.add_argument("terms", nargs="*")
    search.add_argument("--all", action="store_true", help="Include retired methods")
    search.add_argument("--limit", type=int, default=8)
    check = actions.add_parser("check", help="Run a reviewed verification command and save its status")
    check.add_argument("run")
    check.add_argument("command", nargs=argparse.REMAINDER)
    for verb, help_text in [
        ("save", "Create or revise a method from JSON on stdin"),
        ("confirm", "Count a reuse with a fresh check and a short result on stdin"),
        ("history", "Show past versions and validation summaries"),
        ("retire", "Exclude a method from normal search, reason on stdin"),
        ("forget", "Remove a method, its history and related checks"),
        ("promotion", "Track a decision about creating a standalone skill"),
    ]:
        sub = actions.add_parser(verb, help=help_text)
        sub.add_argument("name")
        if verb in ("save", "confirm"):
            sub.add_argument("run")
            sub.add_argument("--version", type=int, required=verb == "confirm")
        elif verb == "forget":
            sub.add_argument("--yes", action="store_true")
        elif verb == "promotion":
            sub.add_argument("state", choices=["offered", "later", "declined", "approved", "linked"])
            sub.add_argument("skill", nargs="?")
    args = cli.parse_args()
    for field in ("run", "name"):
        if hasattr(args, field):
            key(getattr(args, field))
    if args.action == "find":
        require(args.limit > 0, "Limit must be positive.")
    return args


def main():
    args = options()
    root, project, path = workspace(args)
    if args.action == "doctor":
        doctor(path)
        return 0
    require(sqlite3 is not None and sys.version_info >= (3, 9),
            "Use Python 3.9+ with SQLite, or use references/portable.md.")
    readonly = args.action in ("find", "history", "card")
    if args.action == "card":
        require(path.is_file(), "No method database in this scope.")
    if not path.exists() and readonly:
        print("[]")
        return 0
    if not path.exists():
        require(args.action == "check", "No local checks yet.")
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    uri = path.as_uri() + ("?mode=ro" if readonly else "?mode=rwc")
    with closing(sqlite3.connect(uri, timeout=10, uri=True)) as db:
        db.row_factory = sqlite3.Row
        if not readonly:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")
            db.executescript(SCHEMA)
        if args.action == "card":
            print(card(read_note(db, args.name)))
            return 0
        if args.action == "check":
            return verify(db, args, project, root)
        if args.action in ("save", "confirm"):
            value = store_result(db, args, project)
        elif args.action == "find":
            value = lookup(db, args)
        else:
            value = manage(db, args)
        print(json.dumps(value, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sys.exit(main())
    except (InputError, getattr(sqlite3, "Error", InputError), OSError, UnicodeError) as exc:
        print(f"learn: {exc}", file=sys.stderr)
        sys.exit(2)

"""Project-local, evidence-backed troubleshooting notes. Python 3.9+."""

import argparse
import hashlib
import html
import json
import math
import os
import re
from contextlib import closing, contextmanager
from pathlib import Path

try:
    import sqlite3
except ImportError:
    sqlite3 = None
import subprocess
import sys
import time
import unicodedata
from collections import Counter
from difflib import SequenceMatcher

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
    method TEXT, checked INTEGER NOT NULL, status TEXT NOT NULL,
    failed INTEGER NOT NULL, consumed_by TEXT, attempt INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS checks_method ON checks(method,status);
CREATE TABLE IF NOT EXISTS attempts(
    seq INTEGER PRIMARY KEY AUTOINCREMENT, run TEXT NOT NULL REFERENCES checks ON DELETE CASCADE,
    method TEXT, project TEXT NOT NULL, signature TEXT NOT NULL,
    status TEXT NOT NULL, started INTEGER NOT NULL, review TEXT
);
CREATE INDEX IF NOT EXISTS attempts_task ON attempts(project,signature,seq);
CREATE INDEX IF NOT EXISTS attempts_method ON attempts(method,seq);
CREATE TABLE IF NOT EXISTS notes(
    name TEXT PRIMARY KEY, version INTEGER NOT NULL, signature TEXT NOT NULL,
    body TEXT NOT NULL, updated INTEGER NOT NULL, retired TEXT, promotion TEXT
);
CREATE TABLE IF NOT EXISTS journal(
    seq INTEGER PRIMARY KEY, name TEXT NOT NULL REFERENCES notes ON DELETE CASCADE,
    run TEXT UNIQUE NOT NULL REFERENCES checks, version INTEGER NOT NULL,
    snapshot TEXT, evidence TEXT NOT NULL, rationale TEXT, recorded INTEGER NOT NULL,
    improved INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS journal_by_name ON journal(name,seq);
CREATE TABLE IF NOT EXISTS pending(
    name TEXT PRIMARY KEY, body TEXT NOT NULL, origin TEXT NOT NULL, boundary INTEGER NOT NULL
);
"""


class InputError(Exception):
    """A message safe to display without echoing untrusted content."""


def require(condition, message):
    if not condition:
        raise InputError(message)


def clean(value, limit=1600):
    require(isinstance(value, str) and 1 <= len(value.strip()) <= limit, "Empty or oversized text.")
    value = value.strip()
    require(
        not BLOCKED.search(unicodedata.normalize("NFKC", value)),
        "Sensitive-looking text. Rewrite the input without private details.",
    )
    require(
        not any(unicodedata.category(c) in ("Cc", "Cf") and c not in "\n\t" for c in value),
        "Unexpected control character.",
    )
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
        return "custom", base.resolve() / "v2"
    skill_folder = Path(__file__).resolve().parents[1]
    parent = skill_folder.parent.parent
    scope = parent.name if skill_folder.parent.name == "skills" else ""
    if scope in (".claude", ".cursor", ".openclaw", ".workbuddy", ".agents"):
        host = scope[1:]
        return host, Path.home() / ".local" / "share" / "my-active-learning" / host / "v2"
    codex = os.environ.get("CODEX_HOME")
    if scope == ".codex" or (codex and parent == Path(codex).expanduser().resolve()):
        base = Path(codex or Path.home() / ".codex").expanduser().resolve()
        return "codex", base / "skill-data" / "my-active-learning" / "v2"
    return "portable", Path.home() / ".local" / "share" / "my-active-learning" / "portable" / "v2"


def doctor(path, legacy):
    """Report capabilities without creating a data directory or launching a subprocess."""
    parent = path.parent
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    writable = parent.is_dir() and os.access(parent, os.W_OK | os.X_OK)
    if path.exists():
        writable = writable and path.is_file() and os.access(path, os.R_OK | os.W_OK)
    output = {
        "python": sys.version.split()[0],
        "sqlite": getattr(sqlite3, "sqlite_version", None),
        "storage": storage()[0],
        "legacy_available": legacy.is_file(),
        "writable_hint": writable,
        "has_database": path.is_file(),
        "mode": "cli" if sqlite3 and writable and sys.version_info >= (3, 9) else "portable",
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))


def card(note):
    """Render one selected active method as inert, portable Markdown."""
    require(note and note["state"] == "active", "Choose an active method from this project.")
    lines = ["### " + key(note["name"]), "", "历史经验，仅供当前项目核对。在目标环境重新验证后再采用。", ""]
    for label, field in [
        ("问题", "symptom"),
        ("适用条件", "environment"),
        ("做法", "fix"),
        ("历史验证结果", "evidence"),
        ("来源", "source"),
    ]:
        text = clean(note[field])
        lines.append(
            "- "
            + label
            + " | "
            + html.escape(" ".join(text.splitlines())).replace("[", "&#91;").replace("]", "&#93;")
        )
    lines.append("- 版本 | " + str(note["version"]))
    lines.append(
        f"- 原项目记录 | 成功 {note['uses']} 次，未通过 {note['failures']} 次，距上次验证 {note['age_days']} 天"
    )
    lines.append("- 复用限制 | 更换项目、工具或版本时重新验收。不要把此卡的历史次数计入新环境。")
    return "\n".join(lines)


def workspace(args):
    here = Path.cwd().resolve()
    if args.project:
        root = Path(args.project).expanduser().resolve(strict=True)
        require(root.is_dir(), "Expected a project directory.")
    else:
        root = next((p for p in (here, *here.parents) if (p / ".git").exists()), here)
    # A local rename keeps this identity. A new checkout at an old path normally does not.
    anchor = root / ".git" if (root / ".git").exists() else root
    stat = anchor.stat()
    birth = getattr(stat, "st_birthtime", None)
    identity = [stat.st_dev, stat.st_ino, birth]
    if not stat.st_ino:
        identity.append(os.path.normcase(str(root)))
    if not birth and anchor != root:
        # Include both filesystem objects. A config rewrite or branch switch should not reset memory.
        identity.append(root.stat().st_ino)
        if (anchor / "config").is_file():
            # A replacement repository may reuse *both* inode numbers on Linux.
            with (anchor / "config").open("rb") as stream:
                config = stream.read(262144).decode("utf-8", "replace")
            origin = re.search(r'(?im)^\s*\[remote "origin"\]\s*$([^\[]*)', config)
            url = re.search(r"(?im)^\s*url\s*=\s*(.+)$", origin[1]) if origin else None
            if url:
                identity.append(url[1].strip())
    project = digest(identity)[:32]
    old_id = digest(os.path.normcase(str(root)))[:32]
    _, folder = storage()
    db = folder / (("shared" if args.shared else project) + ".db")
    legacy = folder.parent / "v1" / (("shared" if args.shared else old_id) + ".db")
    return root, project, db, legacy


@contextmanager
def transaction(db):
    with db:
        db.execute("BEGIN IMMEDIATE")
        yield


def now():
    return int(time.time())


def text_key(value):
    return unicodedata.normalize("NFKC", value).casefold()


def content_key(note):
    """Ignore punctuation, case and spacing while keeping programming symbols and version numbers."""

    def canonical(value):
        return re.sub(r"[\s，。！？、,;:!?“”‘’]+|(?<!\d)\.|\.(?!\d)", "", text_key(value))

    return tuple(canonical(note[field]) for field in ("fix", "environment"))


def verify(db, args, project, root):
    require(args.command, "Supply a reviewed check command after --.")
    cwd = Path.cwd().resolve()
    require(cwd.is_relative_to(root), "Run the check inside the selected project.")
    sig = digest([str(cwd.relative_to(root)), args.command])
    run = args.run
    with transaction(db):
        old = db.execute("SELECT * FROM checks WHERE run=?", (run,)).fetchone()
        method = args.method
        if old:
            require(not old["consumed_by"], "Run already recorded. Use a fresh ID.")
            require(
                (old["project"], old["signature"]) == (project, sig),
                "Changed project, working directory or command. Use another run.",
            )
            require(not method or method == old["method"], "Run belongs to a different method.")
            method = old["method"]
        if not method:
            names = db.execute("SELECT name FROM notes WHERE signature=? LIMIT 2", (sig,)).fetchall()
            require(len(names) <= 1, "More than one method uses this test. Pass check --method NAME.")
            if names:
                method = names[0][0]
        if method:
            bound = db.execute("SELECT signature FROM notes WHERE name=?", (method,)).fetchone()
            require(not bound or bound[0] == sig, "This method requires its own original check command.")
        db.execute(
            """INSERT INTO checks VALUES(?,?,?,?,?,'running',0,NULL,0)
                      ON CONFLICT(run) DO UPDATE SET checked=excluded.checked, status='running',
                      method=excluded.method, failed=CASE WHEN checked < ? THEN 0 ELSE failed END""",
            (run, project, sig, method, now(), now() - TTL),
        )
        seq = db.execute(
            """INSERT INTO attempts(run,method,project,signature,status,started)
                             VALUES(?,?,?,?,'running',?)""",
            (run, method, project, sig, now()),
        ).lastrowid
        db.execute("UPDATE checks SET attempt=? WHERE run=?", (seq, run))
    try:
        rc = subprocess.run(args.command, check=False, shell=False, stdin=subprocess.DEVNULL).returncode
        outcome = "pass" if rc == 0 else "fail"
    except (OSError, KeyboardInterrupt):
        rc, outcome = 2, "interrupted"
    with transaction(db):
        db.execute("UPDATE attempts SET status=? WHERE seq=?", (outcome, seq))
        updated = db.execute(
            """UPDATE checks SET checked=?,status=?,failed=max(failed,?)
                             WHERE run=? AND attempt=?""",
            (now(), outcome, int(outcome == "fail"), run, seq),
        )
    require(updated.rowcount, "Superseded by a newer check.")
    print(f"[{run}] {outcome} (exit {rc})", file=sys.stderr)
    return rc if 0 <= rc <= 255 else 1


def payload():
    value = sys.stdin.read(16001)
    require(len(value) <= 16000, "Shorten the input.")
    try:
        result = json.loads(value)
    except (ValueError, RecursionError):
        raise InputError("Expected a JSON object on stdin.") from None
    require(isinstance(result, dict), "Expected a JSON object.")
    return result


def sanitized(note):
    require(
        isinstance(note, dict) and set(note) == FIELDS,
        "Expected symptom, environment, fix, evidence and source.",
    )
    return {k: clean(v) for k, v in note.items()}


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


def store_result(db, args, project):
    if args.action == "confirm":
        evidence = clean(sys.stdin.read(1601))
    else:
        raw = payload()
        reason = clean(raw.pop("reason")) if "reason" in raw else None
        new = sanitized(raw)
        evidence = new["evidence"]
    with transaction(db):
        name = args.name
        receipt = db.execute(
            "SELECT * FROM checks WHERE run=? AND project=?", (args.run, project)
        ).fetchone()
        require(receipt and receipt["status"] == "pass", "A passing check in this project is required.")
        if receipt["consumed_by"]:
            require(receipt["consumed_by"] == name, "This run already belongs to another note.")
            return {"status": "already-recorded", "name": name}
        require(0 <= now() - receipt["checked"] <= TTL, "Check expired. Verify again.")
        require(receipt["method"] in (None, name), "Check was bound to another method.")
        sig = receipt["signature"]
        later = db.execute(
            """SELECT 1 FROM attempts WHERE project=? AND signature=? AND seq>?
                            AND status!='pass' LIMIT 1""",
            (project, sig, receipt["attempt"]),
        ).fetchone()
        require(not later, "A later failure or incomplete check invalidated this pass. Retest.")
        old = db.execute("SELECT * FROM notes WHERE name=?", (name,)).fetchone()
        if old:
            require(old["signature"] == sig, "The check does not match the registered method.")
            require(old["version"] == args.version, "Review the latest revision and use --version N.")
            last = db.execute(
                """SELECT c.attempt FROM journal j JOIN checks c USING(run)
                               WHERE j.name=? ORDER BY j.seq DESC LIMIT 1""",
                (name,),
            ).fetchone()
            require(receipt["attempt"] > last[0], "Result predates a recorded check. Retest first.")
        candidate = db.execute("SELECT boundary FROM pending WHERE name=?", (name,)).fetchone()
        if candidate:
            require(
                receipt["method"] == name and receipt["attempt"] > candidate[0],
                "Run a fresh check --method NAME after importing this candidate.",
            )
        improved = 0
        snapshot = None
        if args.action == "confirm":
            require(old and not old["retired"], "Confirm requires an active note.")
            version, reason = old["version"], None
            new = dict(json.loads(old["body"]), evidence=evidence)
        else:
            version = 1
            if old:
                version = old["version"] + 1
                stamp = content_key(new)
                require(
                    reason and content_key(json.loads(old["body"])) != stamp,
                    "Revise the fix or environment substantially and explain why.",
                )
                prior = db.execute(
                    "SELECT snapshot FROM journal WHERE name=? AND snapshot IS NOT NULL", (name,)
                )
                improved = int(all(content_key(json.loads(r[0])) != stamp for r in prior))
            else:
                require(
                    reason is None and args.version is None, "Omit reason and version for a new method."
                )
            snapshot = encode(new)
        db.execute(
            """INSERT INTO notes VALUES(?,?,?,?,?,NULL,NULL) ON CONFLICT(name) DO UPDATE SET
                   body=excluded.body,version=excluded.version,updated=excluded.updated,retired=NULL""",
            (name, version, sig, encode(new), now()),
        )
        db.execute("UPDATE checks SET consumed_by=?, method=? WHERE run=?", (name, name, args.run))
        db.execute("UPDATE attempts SET method=? WHERE run=?", (name, args.run))
        db.execute(
            "INSERT INTO journal VALUES(NULL,?,?,?,?,?,?,?,?)",
            (name, args.run, version, snapshot, evidence, reason, now(), improved),
        )
        db.execute("DELETE FROM pending WHERE name=?", (name,))
        return describe(db, name)


def describe(db, name, environment=None):
    row = db.execute("SELECT * FROM notes WHERE name=?", (name,)).fetchone()
    if not row:
        return None
    note = dict(row)
    note.pop("signature")
    note.update(json.loads(note.pop("body")))
    counts = db.execute(
        """SELECT count(*) AS uses, sum(c.failed) AS reproduced,
                 sum(j.improved) AS improvements, max(c.attempt) AS last_ok,
                 sum(j.version=?) AS current_uses FROM journal j JOIN checks c USING(run)
                 WHERE j.name=?""",
        (note["version"], name),
    ).fetchone()
    note.update(dict(counts))
    last = note.pop("last_ok")
    failed, newest = db.execute(
        """SELECT count(*), max(attempt) FROM checks
                         WHERE method=? AND status='fail'""",
        (name,),
    ).fetchone()
    age = max(0, (now() - note["updated"]) // TTL)
    inactive = (newest or 0) > last or bool(
        db.execute(
            "SELECT 1 FROM attempts WHERE method=? AND seq>? AND status!='pass' LIMIT 1", (name, last)
        ).fetchone()
    )
    state = "retired" if note["retired"] else "recheck" if inactive or age >= 180 else "active"
    score = 100 * (note["uses"] + 1) / (note["uses"] + failed + 2)
    if note["reproduced"] == 0:
        score *= 0.9
    score *= 0.5 if age >= 180 else 0.8 if age >= 90 else 1
    if environment:
        match = normalized(environment) in normalized(note["environment"])
        note["environment_match"] = match
        if not match:
            score *= 0.6
    note.update(
        failures=failed,
        age_days=age,
        state=state,
        confidence=0 if state == "retired" else round(score * (0.5 if inactive else 1)),
    )
    note["suggest_skill"] = bool(
        state == "active"
        and not note["promotion"]
        and note["uses"] >= 5
        and note["improvements"] >= 2
        and note["current_uses"] >= 2
        and note["confidence"] >= 65
    )
    return note


ALIASES = (
    ("乱码", "变成问号", "变问号", "mojibake", "字符错乱"),
    ("超时", "timeout", "timedout", "请求超时"),
    ("找不到文件", "文件不存在", "filenotfounderror", "enoent"),
    ("权限不足", "拒绝访问", "permissiondenied", "eacces"),
    ("数据库锁定", "数据库锁死", "databaseislocked", "sqlitebusy"),
    ("内存不足", "outofmemory", "内存溢出", "oom"),
    ("连接被拒绝", "connectionrefused", "econnrefused"),
)


def normalized(text):
    return re.sub(r"[\s._/\-，。？！、?!]+", "", text_key(text))


def similarity(term, field):
    if not term or not field:
        return 0
    if term in field:
        return 1
    for group in ALIASES:
        if any(word in term for word in group) and any(word in field for word in group):
            return 0.8
    if len(term) < 4 or len(term) > 128:
        return 0
    pairs = {term[i : i + 2] for i in range(len(term) - 1)}
    overlap = sum(pair in field for pair in pairs) / len(pairs)
    if overlap >= 0.5:
        return 0.7 * overlap
    if len(field) < 160 and abs(len(term) - len(field)) <= 3:
        ratio = SequenceMatcher(None, term, field).ratio()
        if ratio >= 0.8:
            return 0.65 * ratio
    return 0


def vector_scores():
    """Optional local cosine reranking. Never send notes or load models."""
    data = sys.stdin.read(2_000_001)
    require(len(data) <= 2_000_000, "Vector input too large.")
    try:
        raw = json.loads(data)
    except (ValueError, RecursionError):
        raise InputError("Invalid vector input.") from None
    require(
        isinstance(raw, dict) and set(raw) == {"query", "items"} and isinstance(raw["items"], dict),
        "Supply query and items arrays as documented.",
    )

    def unit(v):
        require(
            isinstance(v, list)
            and 1 <= len(v) <= 8192
            and all(type(x) in (float, int) and -1e30 <= x <= 1e30 for x in v),
            "Invalid vector.",
        )
        scale = math.hypot(*v)
        require(scale > 0, "Zero-length vector.")
        return [x / scale for x in v]

    query = unit(raw["query"])
    scores = {}
    for name, item in raw["items"].items():
        require(
            isinstance(item, dict) and set(item) == {"version", "vector"} and type(item["version"]) is int,
            "Use a version and vector for every item.",
        )
        vec = unit(item["vector"])
        require(len(vec) == len(query), "Vector dimensions differ.")
        scores[key(name)] = (item["version"], sum(a * b for a, b in zip(query, vec)))
    return scores


def lookup(db, args):
    terms = {normalized(x) for x in args.terms if x.strip()}
    matches = []
    vectors = vector_scores() if args.vectors else {}
    for row in db.execute("SELECT name FROM notes ORDER BY name"):
        note = describe(db, row[0], args.env)
        if not args.all and note["state"] != "active":
            continue
        fields = [
            (normalized(note[k]), w)
            for k, w in (("name", 6), ("symptom", 5), ("environment", 3), ("fix", 2))
        ]
        rank = sum(max(similarity(term, text) * w for text, w in fields) for term in terms)
        vector = vectors.get(note["name"])
        if vector and vector[0] == note["version"] and vector[1] >= 0.65:
            rank += 4 * vector[1]
        if rank or (not terms and not args.vectors):
            matches.append((rank * (0.5 + note["confidence"] / 200), note))
    matches.sort(key=lambda x: (-x[0], -x[1]["updated"], -x[1]["confidence"]))
    return [note for _, note in matches[: args.limit]]


def reflect(db, args, project):
    raw = payload()
    require(
        set(raw) in ({"tried", "why", "next"}, {"tried", "why", "next", "saved_minutes", "basis"}),
        "Use tried, why, next and optionally both saved_minutes and basis.",
    )
    minutes = raw.pop("saved_minutes", None)
    if "basis" in raw:
        require(type(minutes) is int and 0 <= minutes <= 525600, "Expected nonnegative whole minutes.")
    review = {k: clean(v, 800) for k, v in raw.items()}
    with transaction(db):
        attempt = db.execute(
            """SELECT a.seq,a.status,c.consumed_by,c.method FROM checks c JOIN attempts a
                            ON c.attempt=a.seq WHERE c.project=? AND c.run=?""",
            (project, args.run),
        ).fetchone()
        require(attempt and attempt["status"] in ("fail", "pass"), "Check must finish first.")
        require(attempt["method"], "Name this check with --method before retaining a reflection.")
        if minutes is not None:
            require(attempt["consumed_by"], "Only report time for a recorded successful task.")
            review["saved_minutes"] = minutes
        db.execute("UPDATE attempts SET review=? WHERE seq=?", (encode(review), attempt["seq"]))
        return {"outcome": attempt["status"], "review": review}


def lessons(db, args):
    rows = db.execute("""SELECT seq,method,status,started,review FROM attempts WHERE review IS NOT NULL
                       ORDER BY seq DESC""")
    result = []
    for row in rows:
        entry = dict(row)
        entry["review"] = json.loads(entry["review"])
        text = normalized(encode(entry))
        if not args.terms or any(similarity(normalized(term), text) for term in args.terms):
            result.append(entry)
            if len(result) == args.limit:
                break
    return result


def growth(db, days):
    since = now() - days * TTL
    rows = db.execute(
        """SELECT j.name,j.version,j.snapshot,j.improved,c.failed,a.review
                       FROM journal j JOIN checks c USING(run) JOIN attempts a ON a.seq=c.attempt
                       WHERE j.recorded>=?""",
        (since,),
    ).fetchall()
    attempts = db.execute("SELECT status,review FROM attempts WHERE started>=?", (since,)).fetchall()
    durations = [
        json.loads(r["review"])["saved_minutes"]
        for r in rows
        if r["review"] and "saved_minutes" in json.loads(r["review"])
    ]
    reuses = Counter(r["name"] for r in rows if not r["snapshot"])
    methods = [describe(db, r[0]) for r in db.execute("SELECT name FROM notes ORDER BY name")]
    return {
        "days": days,
        "successful_tasks": len(rows),
        "new_methods": sum(r["version"] == 1 and bool(r["snapshot"]) for r in rows),
        "reuses": sum(reuses.values()),
        "improvements": sum(r["improved"] for r in rows),
        "failed_checks": sum(r["status"] == "fail" for r in attempts),
        "reproduced_then_passed": sum(r["failed"] for r in rows),
        "reflections": sum(r["review"] is not None for r in attempts),
        "reported_minutes_saved": sum(durations) if durations else None,
        "timed_tasks": len(durations),
        "most_reused": dict(reuses.most_common(5)),
        "current": {
            "recheck": [m["name"] for m in methods if m["state"] == "recheck"],
            "suggest_skill": [m["name"] for m in methods if m["suggest_skill"]],
            "linked": [m["promotion"][7:] for m in methods if (m["promotion"] or "").startswith("linked:")],
            "pending": db.execute("SELECT count(*) FROM pending").fetchone()[0],
        },
    }


def report_text(data):
    def names(items):
        return "、".join(items) or "无"

    minutes = data["reported_minutes_saved"]
    duration = (
        f"{minutes} 分钟（{data['timed_tasks']} 个任务自行报告）"
        if minutes is not None
        else "未提供对照数据"
    )
    return f"""## 主动学习报告 · 近 {data["days"]} 天

- 已验证任务 {data["successful_tasks"]} 次，其中先失败再通过 {data["reproduced_then_passed"]} 次
- 新增 {data["new_methods"]} 条，复用 {data["reuses"]} 次，改进 {data["improvements"]} 次
- 未通过的检查 {data["failed_checks"]} 次（含复现过程），记录复盘 {data["reflections"]} 条
- 节省时间 · {duration}
- 常用方法 · {names([f"{k} × {v}" for k, v in data["most_reused"].items()])}

### 当前状态

- 需复验 · {names(data["current"]["recheck"])}
- 待验证导入 · {data["current"]["pending"]} 条
- 建议提炼 · {names(data["current"]["suggest_skill"])}
- 已关联技能 · {names(data["current"]["linked"])}"""


def report_svg(data):
    """Only aggregate numeric values enter the SVG. No project names, logs or source URLs."""
    rows = [
        ("新增方法", data["new_methods"], "#8bf1be"),
        ("成功复用", data["reuses"], "#8dbdf6"),
        ("实质修订", data["improvements"], "#fcbd77"),
    ]
    total = data["successful_tasks"]
    elements = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630">',
        '<rect width="1200" height="630" rx="28" fill="#101f2c"/>',
        '<g font-family="Helvetica Neue, PingFang SC, Microsoft YaHei, sans-serif">',
    ]

    def label(x, y, size, value, color="#f6f5ed", weight=500):
        elements.append(
            f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}">{value}</text>'
        )

    label(68, 71, 22, "MY ACTIVE LEARNING     /     2.0", "#8bf1be", 700)
    label(938, 71, 21, f"近 {data['days']} 天", "#b1c3cf")
    label(64, 164, 52, "项目学习报告", weight=700)
    label(63, 338, 132 if total < 100000 else 78, total, "#8bf1be", 700)
    label(70, 397, 27, "已验证任务")
    label(70, 448, 20, f"其中 {data['reproduced_then_passed']} 次先失败后通过", "#adc1cf")
    offset = 505
    for i, (name, count, color) in enumerate(rows):
        if total:
            width = 620 * count / total
            elements.append(
                f'<rect x="{offset:.2f}" y="219" width="{width:.2f}" height="32" fill="{color}"/>'
            )
            offset += width
        y = 309 + i * 64
        elements.append(f'<circle cx="517" cy="{y - 9}" r="9" fill="{color}"/>')
        label(547, y, 25, name)
        label(979, y, 27, count, color, 700)
    elements.append('<path d="M68 502H1125" stroke="#355164" stroke-width="2"/>')
    label(
        68,
        563,
        24,
        f"复盘 {data['reflections']} 条     /     待验证导入 {data['current']['pending']} 条     /     需复验 {len(data['current']['recheck'])} 条",
    )
    label(961, 562, 20, "@esrhengwu", "#9ab4c6")
    return "\n".join(elements + ["</g>", "</svg>"])


def packet(note):
    require(note and note["state"] == "active", "Only active methods may be exported.")
    return {
        "format": "my-active-learning/2",
        "name": key(note["name"]),
        "note": sanitized({k: note[k] for k in FIELDS}),
    }


def stage(db, name, note, origin):
    require(
        not db.execute("SELECT 1 FROM notes WHERE name=?", (name,)).fetchone(),
        "A local method already has this name. Choose another name.",
    )
    previous = db.execute("SELECT body FROM pending WHERE name=?", (name,)).fetchone()
    if previous:
        require(previous[0] == encode(note), "A different candidate already has this name.")
        return "already-pending"
    # sqlite_sequence persists when a run is removed.
    boundary = db.execute(
        "SELECT coalesce((SELECT seq FROM sqlite_sequence WHERE name='attempts'),0)"
    ).fetchone()[0]
    db.execute("INSERT INTO pending VALUES(?,?,?,?)", (name, encode(note), origin, boundary))
    return "pending"


def receive(db, args):
    item = payload()
    require(
        set(item) == {"format", "name", "note"} and item["format"] == "my-active-learning/2",
        "Expected a v2 method packet without commands, scores or extra fields.",
    )
    require(isinstance(item["name"], str), "Missing method name.")
    name = args.as_name or key(item["name"])
    with transaction(db):
        return {"name": name, "status": stage(db, name, sanitized(item["note"]), "transfer")}


def migrate(db, legacy):
    counts = Counter()
    with closing(sqlite3.connect(legacy.as_uri() + "?mode=ro", uri=True)) as before, transaction(db):
        before.execute("PRAGMA trusted_schema=OFF")
        rows = before.execute("""SELECT n.name, j.snapshot FROM notes n JOIN journal j USING(name)
                               WHERE n.retired IS NULL AND j.seq=(SELECT max(seq) FROM journal j2
                               WHERE j2.name=n.name AND j2.snapshot IS NOT NULL)""")
        for name, snapshot in rows:
            try:
                note = json.loads(snapshot)
                note["evidence"] = before.execute(
                    "SELECT evidence FROM journal WHERE name=? ORDER BY seq DESC LIMIT 1", (name,)
                ).fetchone()[0]
                counts[stage(db, key(name), sanitized(note), "v1")] += 1
            except (InputError, ValueError, TypeError):
                counts["skipped"] += 1
    return dict(counts)


def manage(db, args):
    name = args.name
    if args.action == "history":
        rows = db.execute(
            """SELECT version,recorded,failed AS reproduced,evidence,rationale,snapshot,improved
                             FROM journal JOIN checks USING(run) WHERE name=? ORDER BY seq DESC""",
            (name,),
        )
        entries = [dict(row) for row in rows]
        for entry in entries:
            if entry["snapshot"]:
                entry["snapshot"] = json.loads(entry["snapshot"])
        return entries
    explanation = clean(sys.stdin.read(1601)) if args.action == "retire" else None
    with transaction(db):
        if args.action == "forget":
            require(args.yes, "Confirm deletion with --yes.")
            found = db.execute("DELETE FROM notes WHERE name=?", (name,)).rowcount
            found += db.execute("DELETE FROM pending WHERE name=?", (name,)).rowcount
            found += db.execute("DELETE FROM checks WHERE method=?", (name,)).rowcount
            require(found, "Unknown method.")
            return {"forgotten": name}
        require(describe(db, name), "Unknown method.")
        if args.action == "retire":
            db.execute("UPDATE notes SET retired=? WHERE name=?", (explanation, name))
        elif args.action == "promotion":
            require((args.state == "linked") == bool(args.skill), "Only linked needs a skill name.")
            state = args.state
            if args.skill:
                target = key(args.skill)
                require(target != "my-active-learning", "Cannot link to this skill.")
                state = "linked:" + target
            db.execute("UPDATE notes SET promotion=? WHERE name=?", (state, name))
        return describe(db, name)


def options():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--project", help="Project root, defaulting to the nearest Git root or current directory"
    )
    cli.add_argument("--shared", action="store_true", help="Use the separate shared collection")
    actions = cli.add_subparsers(dest="action", required=True)
    actions.add_parser("doctor", help="Inspect capabilities without writing")
    actions.add_parser("card", help="Render an active fix as Markdown").add_argument("name")
    actions.add_parser("export", help="Print a single reviewable JSON packet").add_argument("name")
    actions.add_parser("import", help="Stage one untrusted JSON packet from stdin").add_argument(
        "--as-name"
    )
    actions.add_parser("pending", help="List unverified local candidates")
    actions.add_parser("migrate", help="Stage current v1 methods from this path").add_argument(
        "--yes", action="store_true"
    )
    actions.add_parser("reflect", help="Attach a JSON review to the last attempt in this run").add_argument(
        "run"
    )
    summary = actions.add_parser("report", help="Summarize measured activity and review needs")
    summary.add_argument("--days", type=int, default=30)
    output = summary.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true")
    output.add_argument("--svg", action="store_true", help="Render a shareable aggregate-only SVG")
    for cmd, tip in (
        ("find", "Find fixes by symptom, environment or name"),
        ("lessons", "Search past reflections"),
    ):
        search = actions.add_parser(cmd, help=tip)
        search.add_argument("terms", nargs="*")
        search.add_argument("--limit", type=int, default=8)
        if cmd == "find":
            search.add_argument("--all", action="store_true", help="Include recheck and retired methods")
            search.add_argument(
                "--vectors", action="store_true", help="Read optional precomputed vectors on stdin"
            )
            search.add_argument("--env", help="Prefer fixes for this environment")
    check = actions.add_parser("check", help="Run an explicitly reviewed command")
    check.add_argument("--method", help="Bind the run to a method before execution")
    check.add_argument("run")
    check.add_argument("command", nargs=argparse.REMAINDER)
    for verb, tip in [
        ("save", "Create or revise a method with JSON from stdin"),
        ("confirm", "Record successful reuse with evidence from stdin"),
        ("history", "Show the full revision history"),
        ("retire", "Retire a method with a reason from stdin"),
        ("forget", "Delete a method, attempts, reviews and history"),
        ("promotion", "Record a decision on a standalone skill"),
    ]:
        sub = actions.add_parser(verb, help=tip)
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
    for field in ("run", "name", "method", "as_name"):
        if getattr(args, field, None) is not None:
            key(getattr(args, field))
    require(
        0 < getattr(args, "days", 1) <= 36500 and getattr(args, "limit", 1) > 0,
        "Invalid report window or limit.",
    )
    return args


def dispatch(db, args, project, legacy):
    action = args.action
    if action == "find":
        return lookup(db, args)
    if action == "lessons":
        return lessons(db, args)
    if action == "report":
        result = growth(db, args.days)
        if args.svg:
            return report_svg(result)
        return result if args.json else report_text(result)
    if action == "export":
        return packet(describe(db, args.name))
    if action == "card":
        return card(describe(db, args.name))
    if action == "import":
        return receive(db, args)
    if action == "pending":
        return [
            {"name": r[0], "origin": r[1], "unverified": json.loads(r[2])}
            for r in db.execute("SELECT name,origin,body FROM pending ORDER BY name")
        ]
    if action == "migrate":
        return migrate(db, legacy)
    if action == "reflect":
        return reflect(db, args, project)
    if action in ("save", "confirm"):
        return store_result(db, args, project)
    return manage(db, args)


def main():
    args = options()
    if args.action == "report" and args.svg and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    root, project, path, legacy = workspace(args)
    if args.action == "doctor":
        doctor(path, legacy)
        return 0
    require(
        sqlite3 is not None and sys.version_info >= (3, 9),
        "Use Python 3.9+ with SQLite, or use references/portable.md.",
    )
    if args.action == "migrate":
        require(
            args.yes and legacy.is_file(),
            "Confirm that the v1 library belongs to this project with migrate --yes.",
        )
    readonly = args.action in ("find", "history", "card", "export", "lessons", "report", "pending")
    empty = not path.exists()
    if empty and not readonly:
        require(args.action in ("check", "import", "migrate"), "No local checks yet.")
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    uri = ":memory:" if empty and readonly else path.as_uri() + ("?mode=ro" if readonly else "?mode=rwc")
    with closing(sqlite3.connect(uri, timeout=10, uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        if not readonly or empty:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")
            db.executescript(SCHEMA)
        if args.action == "check":
            return verify(db, args, project, root)
        if readonly:
            db.execute("BEGIN")
        value = dispatch(db, args, project, legacy)
        print(value if isinstance(value, str) else json.dumps(value, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sys.exit(main())
    except (InputError, getattr(sqlite3, "Error", InputError), OSError, UnicodeError) as exc:
        print(f"learn: {exc}", file=sys.stderr)
        sys.exit(2)

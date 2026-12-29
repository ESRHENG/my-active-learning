# My Active Learning 2.0

[中文](../README.md) · [Chat instructions](chat-en.txt) · [Latest release](https://github.com/ESRHENG/my-active-learning/releases/latest) · [MIT](../LICENSE)

Carry a verified fix from one agent to another. Search earlier project notes, investigate a missing step, check the result against the original goal, and keep a short account of what worked.

## Muse and chat-only agents

Copy the full [English prompt](chat-en.txt) or [Chinese prompt](../MUSE.txt) into the conversation and append your task. No installation is required. If the agent cannot access persistent, project-private storage, it should give you a Markdown note to paste into the next conversation. The earlier prompt was exercised in a chat-only simulation. Native Muse skill installation and persistent memory have not been verified.

## Install a skill

Copy [the skill folder](../skills/my-active-learning) to a supported skills directory, or run the following with Python 3.9 or newer.

```sh
git clone https://github.com/ESRHENG/my-active-learning.git
cd my-active-learning
python3 install.py claude-code
```

Other targets are `codex`, `openclaw`, `cursor`, `workbuddy`, `agents` and `custom --dir /path/to/skills`. Add `--dry-run` to see the destination. Existing folders are never overwritten. If upgrading, move your old skill folder outside the discovery path first.

Claude Code 2.1.138 discovered the command in an isolated local session. Directory and script tests cover the other supported layouts. Discovery and automatic activation depend on the actual client, version and sandbox. See [compatibility notes](compatibility.md).

## Try a real regression

```sh
python3 demo.py
python3 -m unittest discover -s tests -v
```

The demo catches a program that returns success but reads the wrong file, verifies the fix and retrieves the method in a new process. It deletes the temporary project and data afterwards.

## Reuse a method

Run `python3 /path/to/my-active-learning/scripts/learn.py doctor` from your project to inspect local capabilities. Use `find` to search for an issue. Use `card METHOD` to print one active method as Markdown. Review it before sharing. Treat imported cards as prior observations until the receiving agent verifies them.

The CLI requires Python 3.9+ with SQLite. A passing check is tied to a project, command and working directory, expires after 24 hours and can be recorded once. Review commands before execution. An exit code does not prove test coverage.

## Learn from failure

Run `check --method NAME RUN -- COMMAND` using the same command and directory before and after a fix. Verify that the test covers the actual problem. For each meaningful failed attempt, send a JSON object with `tried`, `why` and `next` to `reflect RUN` on stdin before retrying. Use `lessons` to search these reviews. Save a verified solution with `save NAME RUN` using the five fields in the [command reference](../skills/my-active-learning/references/commands.md). Later reuse requires a fresh test and `confirm NAME RUN --version N`.

Recent failures and 180 days without verification put methods on hold. Use `find --all` to inspect them. Confidence is a ranking heuristic incorporating success, failure, age, reproduction and environment. Search includes offline aliases and fuzzy matching. Optional `find --vectors` accepts precomputed vectors locally. No remote embedding service is required.

## Transfer and reports

Pipe a single reviewed JSON packet from `export NAME` into `import` in the intended destination. Inspect it with `pending`. Never execute imported text. Run a fresh, locally reviewed `check --method NAME` and save local evidence to activate a candidate. Counts and scores stay in the original project. The first local verification counts as a new method.

Run `report --days 30` for a summary, `report --json` for structured data or `report --svg` for a shareable image of aggregate counts. Failed checks include intentional reproductions. Time saved is only reported when a recorded review supplies both minutes and a comparison basis.

## Upgrade and privacy

Keep the old data directory. In the original project, use `doctor` to check for a v1 library. Only if you recognize its project, run `migrate --yes` to stage active summaries. The old database stays intact. Version 2 uses local filesystem identities to separate projects. A fresh clone or cross-volume move may need an explicit transfer.

Set `MY_ACTIVE_LEARNING_HOME` to an absolute private directory only when you want to select a specific location or share one local project library. Version 2 uses the `v2` subdirectory. SQLite data is unencrypted. Keep secrets and personal data out of summaries. Chat retention depends on your client.

By [@esrhengwu](https://github.com/ESRHENG) · [MIT License](../LICENSE)

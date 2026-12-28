# My Active Learning

[中文](../README.md) · [Chat instructions](chat-en.txt) · [Latest release](https://github.com/ESRHENG/my-active-learning/releases/latest) · [MIT](../LICENSE)

Carry a verified fix from one agent to another. Search earlier project notes, investigate a missing step, check the result against the original goal, and keep a short account of what worked.

## Muse and chat-only agents

Copy the full [English prompt](chat-en.txt) or [Chinese prompt](../MUSE.txt) into the conversation and append your task. No installation is required. If the agent cannot access persistent, project-private storage, it should give you a Markdown note to paste into the next conversation. The prompt has been exercised in a chat-only simulation. Native Muse skill installation and persistent memory have not been verified.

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

Codex keeps the v1.0 data path. Other layouts default to `~/.local/share/my-active-learning/<layout>/v1/`. Set `MY_ACTIVE_LEARNING_HOME` to an absolute, private directory if you deliberately want two clients to share the same project database. SQLite data is unencrypted. Keep secrets and personal data out of summaries. Chat retention depends on your client.

By [@esrhengwu](https://github.com/ESRHENG) · [MIT License](../LICENSE)

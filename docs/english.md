# My Active Learning

[中文](../README.md) · [Download the skill](https://github.com/ESRHENG/my-active-learning/releases/latest) · [MIT](../LICENSE)

A Codex skill for debugging recurring problems. It searches the current project's repair history, investigates gaps using relevant upstream sources, and keeps a local record after a regression check passes. Each method includes its environment, fix, evidence and source.

## Try it without installing

Run these commands with Python 3.9 or newer. The demo creates two files with the same name in different directories. A script reads the wrong one and exits successfully. The regression check catches the wrong result, verifies the repair, retrieves the saved method and removes the disposable project and database.

```sh
git clone https://github.com/ESRHENG/my-active-learning.git
cd my-active-learning
python3 demo.py
python3 -m unittest discover -s tests -v
```

## Install and use

Extract the versioned ZIP from [Releases](https://github.com/ESRHENG/my-active-learning/releases/latest). Copy the enclosed `my-active-learning` folder to `$CODEX_HOME/skills/` or `~/.codex/skills/`. You can also copy [the skill directory](../skills/my-active-learning) from a clone. Start a new conversation and try this prompt.

> Use $my-active-learning to investigate this recurring file lookup bug. Look up earlier fixes, reproduce the failure, and run the same regression check after fixing it. Save the method in this project if the check passes.

## Evidence and privacy

- Each check is tied to a project, a working directory and a command fingerprint. A successful run expires after 24 hours and can be recorded once. A later unsuccessful attempt invalidates the previous pass.
- Tests must exercise the actual failure. A zero exit status is only as useful as the assertions behind it. Review commands before execution. The test process runs with the caller's environment and permissions.
- SQLite data lives under `${CODEX_HOME:-$HOME/.codex}/skill-data/my-active-learning/v1/`. The nearest Git root determines the scope. Outside Git, the working directory is used. Use `--project` for an explicit scope, or `--shared` for deliberately generalized methods.
- The helper stores summaries and fingerprints locally. It does not store raw commands or terminal output. Storage is unencrypted and redaction checks are incomplete. Keep private data out of notes.
- Use `find`, `history`, `retire` and `forget` to maintain the collection. The [command reference](../skills/my-active-learning/references/commands.md) includes the JSON schema and examples.

By [@esrhengwu](https://github.com/ESRHENG). Distributed under the [MIT License](../LICENSE).

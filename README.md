![My Active Learning · 让不同的 Agent 复用你验证过的方法](docs/cover.png)

[![Tests](https://github.com/ESRHENG/my-active-learning/actions/workflows/test.yml/badge.svg)](https://github.com/ESRHENG/my-active-learning/actions/workflows/test.yml)
[![MIT](https://img.shields.io/badge/License-MIT-22865d)](LICENSE)
[English](docs/english.md) · [复制 Muse 指令](MUSE.txt) · [下载 Skill](https://github.com/ESRHENG/my-active-learning/releases/latest) · [兼容性记录](docs/compatibility.md)

# My Active Learning

**上次解决的问题，换个 Agent 还能用上那次经验吗？**

可以。把一条经过验证的做法整理成经验卡，交给另一个 Agent。它先检查这次的环境和条件，再决定如何复用。遇到新问题，有搜索能力的 Agent 会查官方资料和 GitHub，尝试解决后按原来的标准复查。

## Muse 用户从这里开始

**无需安装，也不需要 Python。** 打开 [MUSE.txt](MUSE.txt)，点右上角复制全文，粘贴到 Muse 对话，末尾加上你的任务。其他聊天型 Agent 也可以用。若 Muse 可以读取外部链接，也可以直接发这一句。

```text
请阅读 https://raw.githubusercontent.com/ESRHENG/my-active-learning/main/MUSE.txt 并在本次对话按这套方法工作。如果读不到，请告诉我粘贴全文。先说明你能否联网、执行测试和保存项目笔记，无法确认的能力请直说。
```

接着试一个不需要联网的例子。

```text
我在“相册”项目里把导出编码换成 UTF-8 后，已在两台电脑上确认中文文件名恢复正常，手机还没试。帮我记下这次的办法，下次换设备前提醒我检查适用条件。
```

预期结果是区分“用户在电脑上确认”和“手机未验证”。有授权的项目私有笔记时，保存后读回确认。只有聊天权限时，返回一张可以带去下次对话的卡片。

<details>
<summary>查看示例经验卡</summary>

### 相册 · 导出后中文文件名乱码

- **适用条件**　可选择导出编码的桌面工具
- **做法**　选择 UTF-8 后重新导出，先用少量中文文件名检查结果
- **验证**　用户在两台电脑上确认，手机端未测试
- **来源**　本次对话中的用户反馈
- **复用前检查**　换工具、系统或导出格式时先做小样测试

</details>

这段指令只对实际读到它的会话生效。新对话没有原记录时，重新粘贴指令和经验卡。没有核实持久存储前，不假设 Muse 已永久记住。

## 有 Skills 目录的 Agent

把下面的安装请求发给能读写本机文件的 Agent，或者在 [Releases](https://github.com/ESRHENG/my-active-learning/releases/latest) 下载 ZIP，将解压后的 `my-active-learning` 文件夹放进对应 Skills 目录。

```text
请从 https://github.com/ESRHENG/my-active-learning 读取 skills/my-active-learning，核实当前客户端支持的 Skills 目录后安装。已有同名版本时保留本地修改和个人数据。检查是否具备 Python 与 SQLite，不能运行脚本时使用 references/portable.md 里的轻量工作方式。
```

### 用命令安装

```sh
git clone https://github.com/ESRHENG/my-active-learning.git
cd my-active-learning
python3 install.py claude-code
```

将最后一行的 `claude-code` 换成你的目标。Windows 可使用 `py -3`。在命令末尾加 `--dry-run` 只查看位置。安装器遇到同名目录会停止，不修改全局规则。

| 目标 | 安装参数 | 默认目录 |
| --- | --- | --- |
| Claude Code | `claude-code` | `~/.claude/skills/` |
| OpenClaw | `openclaw` | `~/.openclaw/skills/` |
| Cursor | `cursor` | `~/.cursor/skills/` |
| WorkBuddy | `workbuddy` | `~/.workbuddy/skills/` |
| Codex | `codex` | `$CODEX_HOME/skills/` 或 `~/.codex/skills/` |
| 读取共享目录的客户端 | `agents` | `~/.agents/skills/` |
| 自定义目录 | `custom --dir /path/to/skills` | 使用你指定的目录 |

通常只需安装一份。新开会话后，在 Claude Code 输入 `/my-active-learning`，在 Codex 输入 `$my-active-learning`，其他客户端可在技能列表里查找或直接按名称请求使用。[哪些平台做过实机测试？](docs/compatibility.md)

## 它能记住什么

| 当前能力 | 验证方式 | 下次如何复用 |
| --- | --- | --- |
| 只能聊天 | 标注用户反馈与尚未验证的范围 | 把经验卡粘贴到新对话 |
| 可操作界面、有私有项目笔记 | 检查操作前后的可见结果 | 按项目保存并读回确认 |
| 可执行 Python 3.9+、SQLite 和测试 | 比较同一条命令的验证结果 | 按项目查找、修订、停用或导出记录 |

命令行模式下，验证记录绑定项目、工作目录和命令。最新一次成功检查在 24 小时内可用于一次记录。重复提交不会多计，后续失败会使之前的通过状态失效。程序只知道退出状态，仍要检查测试是否覆盖了真正的问题。

同一方法经过 5 个成功任务和 2 次实质修订后，Skill 可以建议把它整理成独立技能，由你决定是否创建。

## 从一个 Agent 带到另一个 Agent

在源项目里对已安装的 Agent 说“把解决中文文件名乱码的方法导出成一张卡片，只显示给我”。也可以在项目目录运行下面的命令，将路径和方法名替换为实际值。

```sh
python3 "/path/to/my-active-learning/scripts/learn.py" doctor
python3 "/path/to/my-active-learning/scripts/learn.py" find 乱码
python3 "/path/to/my-active-learning/scripts/learn.py" card filename-encoding
```

`doctor` 只检查本地能力。 `card` 只输出一条当前有效的记录，不发送数据，不增加使用次数。检查卡片内容后，把它和项目代号交给 Muse 或其他 Agent。目标环境验证前，只把历史记录当作线索。

## 试跑与升级

在仓库根目录执行。演示用两个目录里的同名文件复现“程序运行成功却读错数据”，并自动清理临时文件和记录。

```sh
python3 demo.py
python3 -m unittest discover -s tests -v
```

从 v1.0 升级时，先将旧技能文件夹备份到 Skills 目录之外，再安装新版本。Codex 沿用原来的数据库。其他安装布局默认分开存储。明确希望多个工具使用相同的私有目录时，可为它们设置相同的绝对路径 `MY_ACTIVE_LEARNING_HOME`。相同项目路径才会命中同一项目库。

本地 SQLite 数据未加密。命令行工具仅记录摘要、状态、时间和命令指纹，不保存完整命令或终端输出。测试进程本身会继承环境与权限。不要保存凭据、个人隐私或内部资料。聊天和云端笔记遵循所在平台的数据规则。

[命令手册](skills/my-active-learning/references/commands.md) · [轻量记录方式](skills/my-active-learning/references/portable.md) · [作者 @esrhengwu](https://github.com/ESRHENG) · [MIT License](LICENSE)

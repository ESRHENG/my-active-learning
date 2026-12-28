![My Active Learning · 记住通过测试的修法，下次遇到直接查。](docs/cover.png)

[![Tests](https://github.com/ESRHENG/my-active-learning/actions/workflows/test.yml/badge.svg)](https://github.com/ESRHENG/my-active-learning/actions/workflows/test.yml)
[![Python](https://img.shields.io/badge/Python-3.9%2B-306998)](https://www.python.org/)
[![MIT](https://img.shields.io/badge/License-MIT-22865d)](LICENSE)
[English](docs/english.md) · [下载 Skill](https://github.com/ESRHENG/my-active-learning/releases/latest) · [命令手册](skills/my-active-learning/references/commands.md)

# My Active Learning

一个给 Codex 用的主动学习 Skill。遇到反复出现的故障，先查当前项目有哪些修法通过了测试。没有合适的记录时，查阅上游资料，复现问题，修复后用相同的测试再跑一次。

**你可以直接这样说**

> 用 `$my-active-learning` 查一下，上次从别的目录运行脚本时读错文件，是怎么修好的？先看这次是否同一个原因，修完跑回归测试。

下一次能查到的不止一条建议。每条记录都有适用环境、解决步骤、验证结果和来源。方法变了，可以回看旧版本。

## 先看一次真实演示

只需要 Python 3.9 或更高版本。以下命令在临时目录里制造一个容易漏掉的错误。脚本运行成功，却读到了另一个目录下的同名文件。

```sh
git clone https://github.com/ESRHENG/my-active-learning.git
cd my-active-learning
python3 demo.py
```

```text
1  FAIL   从父目录启动时读到了同名的错误文件
2  PASS   同一测试通过，两个目录下都读到了 blue
3  FOUND  用脚本路径定位内置文件，避免依赖启动目录
4  CLEAN  演示项目和临时记录均已清理
```

演示会检查实际读取的内容。你可以打开 [demo.py](demo.py) 看测试如何区分正确的蓝色文件和错误的红色文件。全程使用临时方法库，不写入你的日常记录。

## 安装

把下面这段话发给 Codex 即可。

> 请从 https://github.com/ESRHENG/my-active-learning 安装 skills/my-active-learning 到我的个人 Skills 目录。保留已有的个人数据，安装后用仓库里的 demo.py 做一次隔离验证。

也可以从 [Releases](https://github.com/ESRHENG/my-active-learning/releases/latest) 下载带版本号的安装包。解压后，把整个 `my-active-learning` 文件夹放入 `$CODEX_HOME/skills/`，未设置该环境变量时使用 `~/.codex/skills/`。打开新对话并输入 `$my-active-learning`。

已克隆仓库的 macOS 和 Linux 用户可以在仓库根目录执行以下命令。已有同名目录时会停止，避免覆盖本地修改。

```sh
skills_dir="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills_dir" &&
  mkdir "$skills_dir/my-active-learning" &&
  cp -R skills/my-active-learning/. "$skills_dir/my-active-learning/"
```

## 日常使用

| 你可以说 | Skill 会做什么 |
| --- | --- |
| “查一下这个项目以前遇到过哪些 SQLite 锁冲突，只看记录。” | 按症状、环境和解决步骤查找，不运行测试 |
| “构建又失败了。帮我查官方资料，修好后记住。” | 查本地经验与适用版本的资料，验证通过后写入当前项目 |
| “这个方法升级依赖后已经失效，先停用。” | 保留历史，在默认查询中隐藏 |
| “对比这个方法的前两个版本。” | 查看两次改动、修订理由和验证摘要 |
| “把这次的通用做法也用于其他项目。” | 单独验证脱敏后的通用方法，写进本机共享库 |
| “忘掉这条方法和它的历史。” | 核对目标后删除相应记录与关联检查 |

## 一次通过意味着什么

- **验证有边界。** `check` 记录实际退出状态。同一任务的检查绑定项目、工作目录和命令参数。失败或中断后，旧的成功状态失效。最新通过结果在 24 小时内可以使用一次。
- **复现可追踪。** 单次通过和先失败后通过分别统计。退出码无法证明断言写得正确，也无法证明失败原因相同。仍需检查测试是否覆盖了用户遇到的问题。
- **重复提交只算一次。** 每个运行标识只能对应一条记录。修订时检查版本号，避免并行操作覆盖更新。累计 5 次成功任务和 2 次实质修订后，可以建议提炼独立 Skill，创建前由你决定。
- **数据留在本机。** 脚本使用 Python 标准库和 SQLite。没有独立服务，也不需要 API 密钥。Skill 仅在被调用时工作，不会在后台监控其他任务。

## 数据与隐私

项目库位于 `${CODEX_HOME:-$HOME/.codex}/skill-data/my-active-learning/v1/`。默认按 Git 根目录的路径摘要隔离。没有 Git 时使用当前目录，也可以手动指定项目根目录。移动仓库或切换工作树会使用新的库。

数据库保存脱敏摘要、版本、验证状态、时间和命令指纹。它不写入原始命令、终端输出或完整项目路径。数据库未加密，内置检查只能识别部分敏感格式。请勿把密钥、客户资料或内部链接写进摘要。测试进程本身继承当前环境，可能产生文件、输出或网络请求，运行前请审查测试内容。

[查阅完整命令与字段说明](skills/my-active-learning/references/commands.md) · [查看 Skill 指令](skills/my-active-learning/SKILL.md)

## 测试与许可

```sh
python3 -m unittest discover -s tests -v
```

作者 [@esrhengwu](https://github.com/ESRHENG) · [MIT License](LICENSE)。可修改、商用和再分发，分发副本或实质部分时请保留版权和许可声明。

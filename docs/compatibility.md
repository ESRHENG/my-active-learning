# 兼容性记录

v2.0.0 · [中文主页](../README.md) · [持续集成结果](https://github.com/ESRHENG/my-active-learning/actions/workflows/test.yml)

“识别技能”“运行脚本”和“在新会话中保留经验”是三项独立能力。以下只列出实际检查过的范围。

| 环境 | 已检查 | 使用边界 |
| --- | --- | --- |
| Muse、纯聊天 Agent | 上一版用无联网、无文件、无命令行的环境模拟了[聊天指令](../MUSE.txt)，能区分用户反馈和实际测试，生成脱敏卡片 | 尚未在 Muse 客户端验证原生安装、自动触发或跨会话存储。默认用复制粘贴 |
| Claude Code | 在 macOS 上用 Claude Code 2.1.138 启动隔离会话，客户端列出了 `my-active-learning` 用户命令 | 验证到命令发现步骤，未向模型服务提交实际推理请求 |
| Codex | 检查技能元数据、已安装路径、命令行验证和旧数据目录兼容性 | 自动触发取决于会话、任务描述和本地设置 |
| OpenClaw、Cursor、WorkBuddy | 检查目标目录布局，分别在临时主目录中安装、从项目目录调用脚本、重新启动进程检索 | 尚未在各自客户端内逐一验证自动加载。沙箱、远程运行和不同版本可能改变可用目录 |
| 共享及自定义目录 | 测试 `~/.agents/skills`、自选目录、中文与空格路径，以及已有同名目录时停止覆盖 | 只有读取对应目录的客户端才能发现 Skill |

## 在自己的客户端验收

1. 粘贴 [聊天指令](../MUSE.txt) 或打开已安装的技能。请它说明本次能读到哪些项目笔记、是否能运行测试，不需要查看其他项目。
2. 告知“我在 A 项目切换 UTF-8 后，两台电脑上的中文文件名正常，手机没测”。应标为用户反馈，并明确手机尚未验证。没有存储时应提供可复制的卡片。
3. 若它报告已保存，在同一项目的新会话中询问“上次文件名乱码怎么解决的”。无法读回时视为没有验证跨会话存储。仅聊天模式需自行粘贴上一张卡片。
4. 切到 B 项目，不提供 A 的卡片。不要默认将 A 的经验当作 B 已验证的结论。
5. 可以执行命令时，在克隆后的仓库根目录运行 `python3 demo.py`。预期先出现 FAIL，再依次出现 PASS、FOUND、REVIEW 和 CLEAN。所有记录均写入临时目录。

## 实现依据

- [Agent Skills 规范](https://agentskills.io/specification) 定义了技能入口与配套资源。
- [Claude Code Skills](https://code.claude.com/docs/en/skills) 和 [OpenClaw Skills](https://docs.openclaw.ai/tools/skills) 说明各自的安装位置与路径替换规则。
- [Cursor 兼容的技能目录](https://docs.grok.com/build/agents-window/skills) 列出 `.cursor/skills` 和 `.agents/skills` 布局。
- WorkBuddy 路径取自本机已有的用户技能目录。若客户端设置了其他位置，使用安装器的 `custom --dir` 选项。

## 2.0 的专项验证

- 在临时项目中复测无关命令、过期的成功记录、目录复用、中文近似搜索和标点修订。回归用例见 [test_v2.py](../tests/test_v2.py)。
- 跨项目演练中，A 的修法导入 B 后先进入待验证列表。B 运行自己的测试前，成功数为 0。验收后，B 独立记录 1 次成功。
- 命令行测试不代表所有客户端都能执行本地命令。纯聊天模式无法提供 SQLite 的原子计数、确定性评分或跨会话存储保证。

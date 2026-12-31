# DoubleCheck（外部技能 / External skill）

> **这是一个外部工具，不属于本仓库自带的技能。**
> 本仓库的 `skills/` 目录不包含 DoubleCheck，setup 流程也不会把它的代码复制进本仓库；安装时必须按照 DoubleCheck 上游工具包提供的教程执行。本文件只负责说明它是什么、去哪里看安装教程。

## 用途

DoubleCheck（对拍）用于在核对材料、数据和文件改动时，把两份来源并排比对，帮助发现差异。它由独立仓库维护和发布。

## 官方资料

- 仓库：[gugu-py/DoubleCheck-](https://github.com/gugu-py/DoubleCheck-)
- 安装教程（以此为准）：[docs/agent-setup.md](https://github.com/gugu-py/DoubleCheck-/blob/main/docs/agent-setup.md)
- 隐私说明：[docs/privacy.md](https://github.com/gugu-py/DoubleCheck-/blob/main/docs/privacy.md)

## 安装约定（以官方教程为准）

- 安装时锁定同一个稳定版本，按官方提供的 `SHA256SUMS` 分别校验程序和 `doublecheck-skill.zip`；缺失或校验失败则停止安装该项。
- 程序放在 Pi 自己的工具目录 `A/tools/doublecheck/`，技能包完整放在 `A/skills/doublecheck/`，保留 `references/first-use.md`。
- 核对程序、技能包和发布标签的版本一致。
- 按 Pi 的 MCP 接入方式合并 `A/mcp.json` 中的 `doublecheck` 服务，使用应用内程序的绝对路径，保留其他服务及已有目录限制。
- 只安装和校验官方发布内容，不修改、不重新打包 DoubleCheck 的文件，不绕过官方校验。

> `A` 指当前生效的 Pi agent 目录（默认 `~/.pi/agent`）。具体步骤、命令和参数请以官方安装教程为准。

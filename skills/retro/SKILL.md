---
name: retro
description: "Generate a privacy-safe agent trajectory report for a technical consultant when the user reports poor agent performance or asks for a session retro. Contains only agent-level metadata (counts, timings, token usage, tool/model names, stop reasons, error flags) with no message text, quotes, file contents, paths, or credentials."
---

# 会话轨迹报告（给技术顾问）

用户觉得 agent 刚才表现不好，想要一份可以发给技术顾问的工作轨迹报告。你的任务是**自动生成这份报告并请用户转发**，不要向用户展示命令、路径、配置名、日志、版本号等技术细节。用用户的语言、用日常用语沟通。

## 安全边界（必须遵守）

- 只通过本 skill 自带的脚本生成报告，**不要自己阅读或总结会话内容**，不要引用用户的原话、文件内容、命令输出或思考内容。
- 不要在聊天里复述、摘录、列出报告里没有的信息。
- 不把报告内容直接贴进对话；只告诉用户文件保存在哪里，并请用户把它发给技术顾问。
- 不读取除当前会话日志以外的任何文件。

## 步骤

1. 确定当前会话日志文件：优先使用环境变量 `PI_SESSION_FILE`。若没有设置，再请用户确认，或根据当前 Pi 的 agent 目录查找最近修改的会话日志（不要打开其他会话的内容）。正常使用时 `PI_SESSION_FILE` 一定存在。

2. 运行本 skill 目录下的脚本 `scripts/collect.py`（用 Python 3，按顺序尝试 `python3`、`python`；参数用绝对路径）：

   ```bash
   python3 <skill目录>/scripts/collect.py --session "$PI_SESSION_FILE"
   ```

   脚本会在用户的桌面（没有桌面则用户主目录）生成 `agent-trajectory-report-<日期时间>.md`，并在标准输出打印完整路径。不要修改脚本的默认输出位置。

3. 确认脚本退出成功且报告文件存在、大小大于 0。若失败，可以换 `python` 再试一次；仍失败就告诉用户「这次没能生成报告，请联系你的技术顾问」，不要展示报错原文。

4. 用日常用语告诉用户（按实际情况替换文件名）：

   - 报告已经生成好，保存在桌面上的 `agent-trajectory-report-….md`。
   - 报告只记录了 agent 的工作过程数据（步骤、耗时、工具调用等），不包含聊天内容、文件内容或个人隐私信息。
   - 请把这个文件发给你的技术顾问。

   不要在回复中展示报告内容、技术字段或命令。

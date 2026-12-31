#!/usr/bin/env python3
"""Build a privacy-safe, agent-level trajectory report from a Pi session log.

The report intentionally contains ONLY structural metadata (counts, timings,
token usage, model/tool names, error flags, stop reasons). Message text,
thinking text, tool arguments, tool output, file paths, compaction summaries,
custom data, and credentials are never read into the output.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

PRIVACY_NOTE = (
    "本报告只包含 agent 运行层面的结构化元数据：消息与工具调用的数量、耗时、"
    "token 用量、模型与工具名称、停止原因与错误标记。"
    "不包含任何对话原文、引用、文件内容、文件路径、命令参数、压缩摘要、"
    "自定义数据或凭据。"
)

SUMMARY_PLACEHOLDER = (
    "<!-- 待负责本次会话的助手补充：用 3-8 条要点概括发生了什么，"
    "只描述 agent 行为层面（阶段、工具使用、卡住/重复/出错、模型或思考档位变化、是否完成），"
    "不要包含原文引用、文件名或路径、代码、命令、网址、个人或业务信息。 -->"
    "\n\n_（概述待补充）_"
)


def to_ms(value):
    """Convert an ISO string or numeric timestamp to epoch milliseconds."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        # Heuristic: seconds vs milliseconds
        return int(value * 1000) if value < 1e11 else int(value)
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        try:
            if s.endswith("Z"):
                s = s[:-1] + "+00:00"
            dt = datetime.fromisoformat(s)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return int(dt.timestamp() * 1000)
        except ValueError:
            return None
    return None


def as_number(value, default=0):
    if isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        return value
    return default


def percentile(values, p):
    if not values:
        return 0
    data = sorted(values)
    if len(data) == 1:
        return data[0]
    k = (len(data) - 1) * p
    lo = int(k)
    hi = min(lo + 1, len(data) - 1)
    if lo == hi:
        return data[lo]
    return data[lo] + (data[hi] - data[lo]) * (k - lo)


def fmt_num(value):
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return f"{value:.6g}"
    return str(value)


def fmt_duration(ms):
    if ms is None:
        return "-"
    if ms < 1000:
        return f"{int(round(ms))}ms"
    return f"{ms / 1000:.2f}s"


def content_blocks(message):
    content = message.get("content")
    if isinstance(content, list):
        return [b for b in content if isinstance(b, dict)]
    return []


def block_text_length(blocks):
    total = 0
    for block in blocks:
        if block.get("type") == "text" and isinstance(block.get("text"), str):
            total += len(block["text"])
    return total


def tool_display(call):
    name = call.get("name") or "unknown"
    return str(name)


def parse_session(path: Path):
    session = {
        "version": None,
        "id": None,
        "start_ms": None,
        "messages": [],
        "events": [],
        "other_events": Counter(),
    }

    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(obj, dict):
                continue

            kind = obj.get("type")
            if kind == "session":
                session["version"] = obj.get("version")
                session["id"] = obj.get("id")
                session["start_ms"] = to_ms(obj.get("timestamp"))
                continue

            if kind == "message":
                msg = obj.get("message")
                if not isinstance(msg, dict):
                    continue
                record = {"raw_type": "message", "message": msg}
                session["messages"].append(record)
                continue

            if kind in ("model_change", "thinking_level_change", "compaction", "context_edit"):
                event = {
                    "kind": kind,
                    "timestamp_ms": to_ms(obj.get("timestamp")),
                }
                if kind == "model_change":
                    event["provider"] = obj.get("provider")
                    event["model"] = obj.get("modelId")
                elif kind == "thinking_level_change":
                    event["thinking_level"] = obj.get("thinkingLevel")
                elif kind == "compaction":
                    event["tokens_before"] = obj.get("tokensBefore")
                session["events"].append(event)
                continue

            session["other_events"][str(kind)] += 1

    # Sort messages/events by timestamp for timeline offsets, preserving file order when equal.
    return session


def build_report(session, source_name):
    messages = session["messages"]
    start_ms = session["start_ms"]

    user_turns = 0
    assistant_steps = []  # per assistant message
    tool_calls = []       # one per toolCall block
    tool_results = {}     # toolCallId -> result metadata
    bash_executions = 0
    system_messages = 0

    current_model = None
    current_thinking = None

    tool_hash_counts = Counter()
    tool_hash_names = {}
    tool_result_unmatched = 0

    models_used = Counter()
    thinking_used = Counter()
    stop_reasons = Counter()
    api_types = Counter()

    total_usage = {
        "input": 0,
        "output": 0,
        "reasoning": 0,
        "cache_read": 0,
        "cache_write": 0,
        "total_tokens": 0,
        "cost": 0.0,
    }

    def offset_s(ts_ms):
        if ts_ms is None or start_ms is None:
            return None
        return (ts_ms - start_ms) / 1000.0

    # First pass: collect tool results so calls can be paired.
    for record in messages:
        msg = record["message"]
        if msg.get("role") == "toolResult":
            call_id = msg.get("toolCallId")
            if call_id:
                blocks = content_blocks(msg)
                tool_results[call_id] = {
                    "tool": str(msg.get("toolName") or "unknown"),
                    "is_error": bool(msg.get("isError")),
                    "duration_ms": as_number(msg.get("durationMs"), None),
                    "timestamp_ms": to_ms(msg.get("timestamp")),
                    "output_chars": block_text_length(blocks),
                }

    step_index = 0
    for record in messages:
        msg = record["message"]
        role = msg.get("role")
        ts_ms = to_ms(msg.get("timestamp"))

        if role == "system":
            system_messages += 1
            continue

        if role == "user":
            user_turns += 1
            continue

        if role == "bashExecution":
            bash_executions += 1
            continue

        if role == "toolResult":
            continue  # summarized with its tool call

        if role != "assistant":
            continue

        step_index += 1
        provider = msg.get("provider") or (current_model or (None, None))[0]
        model = msg.get("model") or (current_model or (None, None))[1]
        if provider or model:
            current_model = (provider, model)
        thinking = msg.get("thinkingLevel") or current_thinking
        if msg.get("thinkingLevel"):
            current_thinking = msg.get("thinkingLevel")

        model_label = "/".join([x for x in (provider, model) if x]) or "unknown"
        models_used[model_label] += 1
        start_thinking = thinking or "unknown"
        thinking_used[start_thinking] += 1

        api_type = msg.get("api")
        if api_type:
            api_types[str(api_type)] += 1

        stop_reason = msg.get("stopReason") or msg.get("rawStopReason") or "unknown"
        stop_reasons[str(stop_reason)] += 1

        usage = msg.get("usage") if isinstance(msg.get("usage"), dict) else {}
        cost_obj = usage.get("cost") if isinstance(usage.get("cost"), dict) else {}
        step_usage = {
            "input": as_number(usage.get("input")),
            "output": as_number(usage.get("output")),
            "reasoning": as_number(usage.get("reasoning")),
            "cache_read": as_number(usage.get("cacheRead")),
            "cache_write": as_number(usage.get("cacheWrite")),
            "total_tokens": as_number(usage.get("totalTokens")),
            "cost": as_number(cost_obj.get("total"), 0.0),
        }
        for key in total_usage:
            total_usage[key] += step_usage[key]

        blocks = content_blocks(msg)
        text_blocks = 0
        thinking_blocks = 0
        step_calls = []
        for block in blocks:
            btype = block.get("type")
            if btype == "text":
                text_blocks += 1
            elif btype == "thinking":
                thinking_blocks += 1
            elif btype == "toolCall":
                call_id = block.get("id")
                name = str(block.get("name") or "unknown")
                args = block.get("arguments")
                try:
                    canonical = json.dumps(args, sort_keys=True, ensure_ascii=False, default=str)
                except Exception:
                    canonical = repr(type(args))
                digest = hashlib.sha256(canonical.encode("utf-8", "replace")).hexdigest()
                tool_hash_counts[(name, digest)] += 1
                tool_hash_names[(name, digest)] = name
                call = {
                    "step": step_index,
                    "tool": name,
                    "call_id": call_id,
                    "timestamp_ms": ts_ms,
                }
                step_calls.append(call)
                tool_calls.append(call)

        assistant_steps.append(
            {
                "step": step_index,
                "timestamp_ms": ts_ms,
                "offset_s": offset_s(ts_ms),
                "model": model_label,
                "thinking": start_thinking,
                "duration_ms": as_number(msg.get("durationMs"), None),
                "usage": step_usage,
                "stop_reason": str(stop_reason),
                "has_error_message": bool(msg.get("errorMessage")),
                "text_blocks": text_blocks,
                "thinking_blocks": thinking_blocks,
                "tool_call_count": len(step_calls),
                "tool_names": Counter(c["tool"] for c in step_calls),
            }
        )

    # Pair tool results with calls; compute per-tool aggregates.
    tool_stats = defaultdict(
        lambda: {
            "calls": 0,
            "errors": 0,
            "missing_results": 0,
            "durations": [],
            "output_chars": 0,
        }
    )
    tool_sequence = []
    for call in tool_calls:
        stats = tool_stats[call["tool"]]
        stats["calls"] += 1
        result = tool_results.get(call["call_id"])
        if result is None:
            stats["missing_results"] += 1
            tool_sequence.append(
                {
                    "step": call["step"],
                    "tool": call["tool"],
                    "duration_ms": None,
                    "is_error": None,
                    "missing_result": True,
                    "output_chars": 0,
                }
            )
            continue
        if result["is_error"]:
            stats["errors"] += 1
        if result["duration_ms"] is not None:
            stats["durations"].append(result["duration_ms"])
        stats["output_chars"] += result["output_chars"]
        tool_sequence.append(
            {
                "step": call["step"],
                "tool": call["tool"],
                "duration_ms": result["duration_ms"],
                "is_error": result["is_error"],
                "missing_result": False,
                "output_chars": result["output_chars"],
            }
        )

    # Events timeline (model/thinking switches, compaction, context edit).
    events = sorted(
        session["events"], key=lambda e: (e["timestamp_ms"] is None, e["timestamp_ms"] or 0)
    )
    compaction_events = [e for e in events if e["kind"] == "compaction"]
    context_edits = [e for e in events if e["kind"] == "context_edit"]

    model_switches = Counter()
    thinking_switches = Counter()
    for event in events:
        if event["kind"] == "model_change":
            label = "/".join([x for x in (event.get("provider"), event.get("model")) if x])
            if label:
                model_switches[label] += 1
        elif event["kind"] == "thinking_level_change" and event.get("thinking_level"):
            thinking_switches[str(event["thinking_level"])] += 1

    assistant_durations = [s["duration_ms"] for s in assistant_steps if s["duration_ms"] is not None]
    agent_active_ms = sum(assistant_durations) if assistant_durations else 0
    tool_time_ms = sum(d for st in tool_stats.values() for d in st["durations"])
    all_durations = assistant_durations + [d for st in tool_stats.values() for d in st["durations"]]
    last_ts = None
    for record in messages:
        ts = to_ms(record["message"].get("timestamp"))
        if ts is not None and (last_ts is None or ts > last_ts):
            last_ts = ts
    total_span_ms = (last_ts - start_ms) if (last_ts is not None and start_ms is not None) else None

    duplicate_groups = []
    repeated_calls = 0
    for (name, _digest), count in tool_hash_counts.items():
        if count > 1:
            repeated_calls += count - 1
            duplicate_groups.append((name, count))
    duplicate_groups.sort(key=lambda x: (-x[1], x[0]))

    peak_input = max((s["usage"]["input"] + s["usage"]["cache_read"] + s["usage"]["cache_write"] for s in assistant_steps), default=0)
    peak_single_input = max((s["usage"]["input"] for s in assistant_steps), default=0)

    lines = []
    add = lines.append

    add("# Agent 工作轨迹报告（供技术人员参考）")
    add("")
    add(f"- 生成时间（UTC）：{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}")
    add(f"- 报告来源标识：{source_name}")
    add(f"- 会话 ID：{session.get('id') or 'unknown'}")
    add(f"- 会话日志格式版本：{session.get('version') if session.get('version') is not None else 'unknown'}")
    add(f"- 操作系统：{platform.system()} {platform.release()} ({platform.machine()})")
    add(f"- {PRIVACY_NOTE}")
    add("")
    add("## 发生了什么（概述）")
    add("")
    add(SUMMARY_PLACEHOLDER)
    add("")

    add("## 总览")
    add("")
    add(f"- 会话总时长（墙钟）：{fmt_duration(total_span_ms)}")
    add(f"- 用户消息数：{user_turns}")
    add(f"- Agent 响应步数：{len(assistant_steps)}")
    add(f"- 工具调用总数：{len(tool_calls)}")
    add(f"- 工具结果缺失（调用后无结果）：{sum(st['missing_results'] for st in tool_stats.values())}")
    add(f"- 工具出错次数：{sum(st['errors'] for st in tool_stats.values())}")
    add(f"- 模型/思考档位切换事件：{len([e for e in events if e['kind'] in ('model_change', 'thinking_level_change')])}")
    add(f"- 上下文压缩次数：{len(compaction_events)}")
    add(f"- 上下文编辑次数：{len(context_edits)}")
    add(f"- 用户直接执行 shell 命令次数：{bash_executions}")
    add(f"- 系统提示消息条数：{system_messages}")
    add(f"- Agent 响应累计耗时：{fmt_duration(agent_active_ms)}")
    add(f"- 工具调用累计耗时：{fmt_duration(tool_time_ms)}")
    add(f"- 重复的相同工具调用（同工具同参数，按哈希统计）：{repeated_calls}")
    add("")

    add("## Token 与费用")
    add("")
    add(f"- 输入 token：{fmt_num(total_usage['input'])}")
    add(f"- 输出 token：{fmt_num(total_usage['output'])}")
    add(f"- 思考（reasoning）token：{fmt_num(total_usage['reasoning'])}")
    add(f"- 缓存读取 token：{fmt_num(total_usage['cache_read'])}")
    add(f"- 缓存写入 token：{fmt_num(total_usage['cache_write'])}")
    add(f"- 总 token（服务商口径）：{fmt_num(total_usage['total_tokens'])}")
    add(f"- 累计费用（本地估算口径）：{total_usage['cost']:.6f}")
    add(f"- 单步峰值输入 token（input 字段）：{fmt_num(peak_single_input)}")
    add(f"- 单步峰值上下文 token（input + cache）：{fmt_num(peak_input)}")
    add("")

    add("## 模型与配置")
    add("")
    if models_used:
        add("使用的模型（按 Agent 步数）：")
        add("")
        add("| 模型 | 步数 |")
        add("| --- | ---: |")
        for name, count in models_used.most_common():
            add(f"| {name} | {count} |")
        add("")
    if thinking_used:
        add("思考档位（按 Agent 步数）：")
        add("")
        add("| 档位 | 步数 |")
        add("| --- | ---: |")
        for name, count in thinking_used.most_common():
            add(f"| {name} | {count} |")
        add("")
    if api_types:
        add("API 类型：")
        add("")
        for name, count in api_types.most_common():
            add(f"- {name}: {count}")
        add("")
    if model_switches or thinking_switches:
        add("切换事件：")
        add("")
        for name, count in model_switches.most_common():
            add(f"- 模型切换至 {name}: {count}")
        for name, count in thinking_switches.most_common():
            add(f"- 思考档位切换至 {name}: {count}")
        add("")

    add("## 停止原因与异常")
    add("")
    add("| 停止原因 | 次数 |")
    add("| --- | ---: |")
    for name, count in stop_reasons.most_common():
        add(f"| {name} | {count} |")
    add("")
    error_steps = [s for s in assistant_steps if s["has_error_message"] or s["stop_reason"] in ("error", "aborted")]
    add(f"- 带错误/中止标记的 Agent 步数：{len(error_steps)}")
    add("")

    if assistant_durations:
        add("Agent 单步耗时：")
        add("")
        add(f"- 中位数：{fmt_duration(percentile(assistant_durations, 0.5))}")
        add(f"- P90：{fmt_duration(percentile(assistant_durations, 0.9))}")
        add(f"- 最大值：{fmt_duration(max(assistant_durations))}")
        add("")

    add("## 工具使用统计")
    add("")
    if tool_stats:
        add("| 工具 | 调用次数 | 出错 | 结果缺失 | 平均耗时 | P90 耗时 | 最大耗时 | 输出字符总量 |")
        add("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        for name in sorted(tool_stats, key=lambda n: (-tool_stats[n]["calls"], n)):
            st = tool_stats[name]
            durs = st["durations"]
            avg = sum(durs) / len(durs) if durs else None
            add(
                f"| {name} | {st['calls']} | {st['errors']} | {st['missing_results']} | "
                f"{fmt_duration(avg)} | {fmt_duration(percentile(durs, 0.9)) if durs else '-'} | "
                f"{fmt_duration(max(durs)) if durs else '-'} | {st['output_chars']} |"
            )
        add("")
    else:
        add("没有工具调用。")
        add("")
    if duplicate_groups:
        add("重复的相同工具调用（不展示参数）：")
        add("")
        add("| 工具 | 相同调用出现次数 |")
        add("| --- | ---: |")
        for name, count in duplicate_groups[:20]:
            add(f"| {name} | {count} |")
        if len(duplicate_groups) > 20:
            add("")
            add(f"（另有 {len(duplicate_groups) - 20} 组重复调用未列出）")
        add("")

    add("## Agent 步骤时间线")
    add("")
    if assistant_steps:
        add("| 步骤 | 起始偏移(s) | 模型 | 思考 | 耗时 | 输入 | 输出 | 思考token | 缓存读取 | 停止原因 | 工具调用 |")
        add("| ---: | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |")
        for step in assistant_steps:
            offset = step["offset_s"]
            offset_str = f"{offset:.1f}" if offset is not None else "-"
            tool_summary = ", ".join(
                f"{name}×{count}" for name, count in sorted(step["tool_names"].items())
            ) or "-"
            add(
                f"| {step['step']} | {offset_str} | {step['model']} | {step['thinking']} | "
                f"{fmt_duration(step['duration_ms'])} | {fmt_num(step['usage']['input'])} | "
                f"{fmt_num(step['usage']['output'])} | {fmt_num(step['usage']['reasoning'])} | "
                f"{fmt_num(step['usage']['cache_read'])} | {step['stop_reason']} | {tool_summary} |"
            )
        add("")
    else:
        add("没有 Agent 响应记录。")
        add("")

    add("## 工具调用序列")
    add("")
    if tool_sequence:
        add("| 所属步骤 | 工具 | 耗时 | 是否出错 | 结果缺失 | 输出字符数 |")
        add("| ---: | --- | ---: | --- | --- | ---: |")
        for item in tool_sequence:
            is_error = "-" if item["missing_result"] else ("是" if item["is_error"] else "否")
            missing = "是" if item["missing_result"] else "否"
            add(
                f"| {item['step']} | {item['tool']} | {fmt_duration(item['duration_ms'])} | "
                f"{is_error} | {missing} | {item['output_chars']} |"
            )
        add("")
    else:
        add("没有工具调用记录。")
        add("")

    add("## 说明")
    add("")
    add("- 本报告由 skill 内置脚本自动生成，脚本只读取会话日志的结构化字段。")
    add("- 「发生了什么（概述）」由负责本次会话的助手在脚本生成后补充，只描述 agent 行为层面的过程，不包含原文引用或隐私信息。")
    add("- 会话中的用户原文、助手原文、思考内容、工具参数与输出、文件路径、压缩摘要、自定义事件数据均未写入本报告。")
    add("- 「起始偏移」为相对会话开始的时间；耗时为服务端记录的毫秒值。")
    add("- 如需进一步排查，可请用户提供同一会话的本地日志文件（由用户自行决定是否发送）。")
    add("")

    return "\n".join(lines)


def default_output_path():
    home = Path.home()
    desktop = home / "Desktop"
    folder = desktop if desktop.is_dir() else home
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return folder / f"agent-trajectory-report-{stamp}.md"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate a privacy-safe agent trajectory report.")
    parser.add_argument("--session", help="Path to the Pi session .jsonl file (defaults to $PI_SESSION_FILE).")
    parser.add_argument("--out", help="Output markdown path (defaults to Desktop/agent-trajectory-report-<time>.md).")
    parser.add_argument("--source-name", default="local-session", help="Non-sensitive label shown in the report.")
    args = parser.parse_args(argv)

    session_path = args.session or os.environ.get("PI_SESSION_FILE")
    if not session_path:
        print("ERROR: no session path given and PI_SESSION_FILE is not set", file=sys.stderr)
        return 2
    path = Path(session_path).expanduser()
    if not path.is_file():
        print(f"ERROR: session file not found: {path}", file=sys.stderr)
        return 2

    session = parse_session(path)
    report = build_report(session, args.source_name)

    out_path = Path(args.out).expanduser() if args.out else default_output_path()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(report, encoding="utf-8")
    print(str(out_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

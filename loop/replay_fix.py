"""Play back a recorded coding-agent run of the Fix step, then apply the files that run produced.

The live agent can pick a different fix each time. The playback lands the same diff every time.
"""

import json
import shutil
import sys
import time

from loop.paths import CONFIGS, ROOT

RECORDINGS = ROOT / "presenter/recordings"
DIM, BOLD, CYAN, GREEN, RESET = "\033[2m", "\033[1m", "\033[36m", "\033[32m", "\033[0m"


def type_out(text: str, delay: float) -> None:
    for line in text.splitlines():
        print(line, flush=True)
        time.sleep(delay)


def describe_tool(call: dict) -> str:
    args = call["input"]
    if call["name"] == "Bash":
        return f"Bash({args['command']})"
    if call["name"] in ("Read", "Write", "Edit"):
        return f"{call['name']}({args.get('file_path', '').replace(str(ROOT) + '/', '')})"
    return f"{call['name']}({json.dumps(args)[:120]})"


def edit_preview(call: dict) -> str:
    args = call["input"]
    if call["name"] == "Edit":
        lines = [f"- {line}" for line in args["old_string"].splitlines()]
        lines += [f"+ {line}" for line in args["new_string"].splitlines()]
        return "\n".join(lines)
    if call["name"] == "Write":
        return "\n".join(f"+ {line}" for line in args["content"].splitlines()[:20])
    return ""


def result_text(block: dict) -> str:
    content = block.get("content")
    if isinstance(content, list):
        content = "\n".join(part.get("text", "") for part in content if isinstance(part, dict))
    lines = (content or "").splitlines()
    shown = lines[:8]
    if len(lines) > 8:
        shown.append(f"… {len(lines) - 8} more lines")
    return "\n".join(shown)


def play(name: str, speed: float = 1.0) -> None:
    folder = RECORDINGS / name
    if not folder.exists():
        sys.exit(f"no recording named {name}: see {RECORDINGS}")
    pause = 0.6 / speed
    print(f"{BOLD}> {(folder / 'prompt.txt').read_text().strip()}{RESET}\n", flush=True)
    time.sleep(pause * 2)
    for line in (folder / "transcript.jsonl").read_text().splitlines():
        event = json.loads(line)
        if event["type"] == "assistant":
            for block in event["message"]["content"]:
                if block["type"] == "text" and block["text"].strip():
                    type_out(block["text"].strip() + "\n", pause / 8)
                elif block["type"] == "tool_use":
                    print(f"{CYAN}⏺ {describe_tool(block)}{RESET}", flush=True)
                    preview = edit_preview(block)
                    if preview:
                        type_out(f"{DIM}{preview}{RESET}", pause / 10)
                    time.sleep(pause)
        elif event["type"] == "user":
            for block in event["message"]["content"]:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    text = result_text(block)
                    if text:
                        print(f"{DIM}  ⎿ " + text.replace("\n", "\n    ") + RESET, flush=True)
                    time.sleep(pause / 2)
    candidate = CONFIGS / "candidate"
    candidate.mkdir(exist_ok=True)
    for file in ("index.json", "query.py"):
        shutil.copy(folder / file, candidate / file)
    print(f"\n{GREEN}Applied the recorded fix to configs/candidate/. Click Run learning loop to test it.{RESET}")

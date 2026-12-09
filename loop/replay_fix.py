"""Play back a recorded coding-agent run of the Fix step, then apply the files that run produced.

The live agent can pick a different fix each time. The playback lands the same diff every time.
Recordings run in name order: each one starts from the files of the one before it, and the first starts
from the baseline config.
"""

import json
import shutil
import sys
import time

from loop.paths import CONFIGS, ROOT

RECORDINGS = ROOT / "presenter/recordings"
FILES = ("index.json", "query.py")
DIM, BOLD, CYAN, GREEN, RESET = "\033[2m", "\033[1m", "\033[36m", "\033[32m", "\033[0m"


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
    lines = (content or "").replace(str(ROOT) + "/", "").splitlines()
    shown = lines[:8]
    if len(lines) > 8:
        shown.append(f"… {len(lines) - 8} more lines")
    return "\n".join(shown)


def events(name: str) -> list[dict]:
    """The recording as display events: the agent's text, its tool calls, edit diffs, and trimmed results."""
    folder = RECORDINGS / name
    out = [{"kind": "prompt", "text": (folder / "prompt.txt").read_text().strip()}]
    for line in (folder / "transcript.jsonl").read_text().splitlines():
        event = json.loads(line)
        if event["type"] == "assistant":
            for block in event["message"]["content"]:
                if block["type"] == "text" and block["text"].strip():
                    out.append({"kind": "text", "text": block["text"].strip()})
                elif block["type"] == "tool_use":
                    out.append({"kind": "tool", "text": describe_tool(block)})
                    if preview := edit_preview(block):
                        out.append({"kind": "edit", "text": preview})
        elif event["type"] == "user":
            for block in event["message"]["content"]:
                if isinstance(block, dict) and block.get("type") == "tool_result" and (text := result_text(block)):
                    out.append({"kind": "result", "text": text})
    return out


def same_files(a, b) -> bool:
    return all((a / f).read_text() == (b / f).read_text() for f in FILES)


def next_recording() -> str | None:
    """The recording that starts from the live config, or None when no recording does."""
    previous = CONFIGS / "baseline"
    for folder in sorted(p for p in RECORDINGS.iterdir() if p.is_dir()):
        if same_files(previous, CONFIGS / "live"):
            return folder.name
        previous = folder
    return None


def apply(name: str) -> None:
    candidate = CONFIGS / "candidate"
    candidate.mkdir(exist_ok=True)
    for file in FILES:
        shutil.copy(RECORDINGS / name / file, candidate / file)


def play(name: str | None, speed: float = 1.0) -> None:
    name = name or next_recording()
    if not name or not (RECORDINGS / name).exists():
        sys.exit(f"no recording starts from the live config: see {RECORDINGS}")
    pause = 0.6 / speed
    styles = {"prompt": BOLD + "> ", "tool": CYAN + "⏺ ", "edit": DIM, "result": DIM + "  ⎿ ", "text": ""}
    for event in events(name):
        text = event["text"].replace("\n", "\n    ") if event["kind"] == "result" else event["text"]
        for line in (styles[event["kind"]] + text + RESET).splitlines():
            print(line, flush=True)
            time.sleep(pause / 10)
        time.sleep(pause if event["kind"] in ("tool", "prompt") else pause / 2)
    apply(name)
    print(f"\n{GREEN}Applied the recorded fix to configs/candidate/. Click Run learning loop to test it.{RESET}")

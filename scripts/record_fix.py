"""Record a real coding-agent run of the Fix step, for a repeatable playback with `loop fix`.

Usage: uv run python scripts/record_fix.py <name> "<prompt>"

It runs Claude Code on the current configs/candidate, saves the event stream, and saves the files the
agent produced. Check the diff it prints: record again until the run lands the fix you want.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
name, prompt = sys.argv[1], sys.argv[2]
out = ROOT / "presenter/recordings" / name
shutil.rmtree(out, ignore_errors=True)
out.mkdir(parents=True)

process = subprocess.run(
    ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits",
     "--allowedTools", "Bash Read Edit Write Grep Glob"],
    cwd=ROOT, capture_output=True, text=True, check=True,
)
events = [json.loads(line) for line in process.stdout.splitlines() if line.startswith("{")]
keep = [e for e in events if e.get("type") in ("assistant", "user", "result")]
(out / "transcript.jsonl").write_text("".join(json.dumps(e) + "\n" for e in keep))
(out / "prompt.txt").write_text(prompt + "\n")
for file in ("index.json", "query.py"):
    shutil.copy(ROOT / "configs/candidate" / file, out / file)
print(subprocess.run(["git", "diff", "--no-index", "configs/live", "configs/candidate"], cwd=ROOT,
                     capture_output=True, text=True).stdout)

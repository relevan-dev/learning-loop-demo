"""Ship: promote the candidate to live, swap the alias, and write a ledger row. Rollback undoes it."""

import json

from loop import configs, evaluate, opensearch
from loop.paths import CONFIGS, LEDGER
from loop.search import now


def ledger() -> list[dict]:
    if not LEDGER.exists():
        return []
    return [json.loads(line) for line in LEDGER.read_text().splitlines() if line]


def append(row: dict) -> None:
    with LEDGER.open("a") as f:
        f.write(json.dumps(row) + "\n")


def ship(reason: str = "") -> dict:
    result = evaluate.test_candidate()
    if not result["passed"]:
        raise RuntimeError("the candidate fails the gate, so it cannot ship")
    before = configs.load("live")
    diff = configs.diff("live", "candidate")
    configs.copy("live", f"history/{before.version}")
    configs.copy("candidate", "live")
    after = configs.load("live")
    opensearch.point_alias(opensearch.ensure_index(after))
    row = {
        "timestamp": now(),
        "kind": "promotion",
        "from": before.version,
        "to": after.version,
        "index": after.index_name,
        "ndcg_before": result["live"]["ndcg"],
        "ndcg_after": result["candidate"]["ndcg"],
        "wins": [c["query"] for c in result["wins"]],
        "losses": [c["query"] for c in result["losses"]],
        "reason": reason,
        "diff": diff,
    }
    append(row)
    return row


def rollback() -> dict:
    promotions = [row for row in ledger() if row["kind"] == "promotion"]
    if not promotions:
        raise RuntimeError("nothing to roll back")
    last = promotions[-1]
    current = configs.load("live").version
    configs.copy(f"history/{last['from']}", "live")
    restored = configs.load("live")
    opensearch.point_alias(opensearch.ensure_index(restored))
    configs.copy("live", "candidate")
    row = {"timestamp": now(), "kind": "rollback", "from": current, "to": restored.version}
    append(row)
    return row


def reset() -> None:
    """Start the demo over: baseline config, no UBI data, empty ledger."""
    import shutil

    for name in ("live", "candidate", "history"):
        shutil.rmtree(CONFIGS / name, ignore_errors=True)
    LEDGER.unlink(missing_ok=True)
    configs.copy("baseline", "live")
    configs.copy("baseline", "candidate")
    opensearch.point_alias(opensearch.ensure_index(configs.load("live")))
    opensearch.reset_ubi()

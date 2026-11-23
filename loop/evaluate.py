"""Test: score a config against the judged queries, and gate a candidate against the live config."""

import json
import math
import re
from functools import cache

from loop import configs, opensearch
from loop.paths import DATA

K = 10
MIN_GAIN = 0.01
MAX_LOSS = 0.2


@cache
def judgments() -> dict:
    return json.loads((DATA / "judgments.json").read_text())


@cache
def cards() -> list[dict]:
    return opensearch.load_cards()


def grade(card: dict, rules: dict) -> int:
    matched = sum(1 for field, pattern in rules.items() if re.search(pattern, card.get(field) or "", re.I))
    if matched == len(rules):
        return 3
    return 1 if matched else 0


def dcg(grades: list[int]) -> float:
    return sum((2**g - 1) / math.log2(i + 2) for i, g in enumerate(grades[:K]))


@cache
def ideal_dcg(rules_json: str) -> float:
    rules = json.loads(rules_json)
    grades = sorted((grade(card, rules) for card in cards()), reverse=True)[:K]
    return dcg(grades)


def evaluate(config_name: str) -> dict:
    """Run every judged query on the index of a config. No UBI block, so the test adds no traffic."""
    config = configs.load(config_name)
    index = opensearch.ensure_index(config)
    rows = []
    for judged in judgments()["queries"]:
        hits = opensearch.search(config, judged["query"], index)["hits"]
        grades = [grade(hit, judged["rules"]) for hit in hits]
        ideal = ideal_dcg(json.dumps(judged["rules"], sort_keys=True))
        rows.append(
            {
                "query": judged["query"],
                "ndcg": round(dcg(grades) / ideal, 3) if ideal else 0.0,
                "found": 3 in grades,
                "results": len(hits),
                "top": [f"{h['pokemon_name']} · {h['set_name']} · {h['card_number']}" for h in hits[:3]],
            }
        )
    no_answer = []
    for text in judgments()["no_answer"]:
        hits = opensearch.search(config, text, index)["hits"]
        no_answer.append({"query": text, "results": len(hits)})
    return {
        "config": config_name,
        "version": config.version,
        "index": index,
        "ndcg": round(sum(r["ndcg"] for r in rows) / len(rows), 3),
        "success": round(sum(r["found"] for r in rows) / len(rows), 3),
        "zero_results": sum(1 for r in rows if r["results"] == 0),
        "wrong_results": sum(1 for r in no_answer if r["results"] > 0),
        "queries": rows,
        "no_answer": no_answer,
    }


def sign_test(wins: int, losses: int) -> float:
    """One-sided sign test: the chance of this many wins or more if the candidate made no difference."""
    n = wins + losses
    if n == 0:
        return 1.0
    return sum(math.comb(n, k) for k in range(wins, n + 1)) / 2**n


def compare(live: dict, candidate: dict) -> dict:
    by_query = {r["query"]: r for r in live["queries"]}
    changes = []
    for row in candidate["queries"]:
        before = by_query[row["query"]]
        delta = round(row["ndcg"] - before["ndcg"], 3)
        if delta:
            changes.append({"query": row["query"], "before": before["ndcg"], "after": row["ndcg"], "delta": delta,
                            "top_before": before["top"], "top_after": row["top"]})
    changes.sort(key=lambda c: c["delta"], reverse=True)
    wins = [c for c in changes if c["delta"] > 0]
    losses = [c for c in changes if c["delta"] < 0]
    gain = round(candidate["ndcg"] - live["ndcg"], 3)
    new_wrong = [
        r["query"]
        for r, before in zip(candidate["no_answer"], live["no_answer"])
        if r["results"] > 0 and before["results"] == 0
    ]
    checks = [
        {"name": f"nDCG@10 gain is at least {MIN_GAIN}", "passed": gain >= MIN_GAIN, "detail": f"{gain:+.3f}"},
        {
            "name": f"No query loses more than {MAX_LOSS} nDCG@10",
            "passed": all(c["delta"] >= -MAX_LOSS for c in losses),
            "detail": ", ".join(f"{c['query']} {c['delta']:+.2f}" for c in losses if c["delta"] < -MAX_LOSS) or "none",
        },
        {
            "name": "Queries with no correct card stay at zero results",
            "passed": not new_wrong,
            "detail": ", ".join(new_wrong) or "none",
        },
    ]
    return {
        "live": live,
        "candidate": candidate,
        "gain": gain,
        "wins": wins,
        "losses": losses,
        "p_value": round(sign_test(len(wins), len(losses)), 4),
        "checks": checks,
        "passed": all(c["passed"] for c in checks),
    }


def test_candidate() -> dict:
    return compare(evaluate("live"), evaluate("candidate"))

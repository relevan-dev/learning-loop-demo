"""Find: turn the UBI queries and events into a scorecard of failures."""

from collections import Counter, defaultdict

from loop import evaluate, opensearch


def build() -> dict:
    queries = sorted(opensearch.scroll_all("ubi_queries"), key=lambda q: q["timestamp"])
    events = sorted(opensearch.scroll_all("ubi_events"), key=lambda e: e["timestamp"])
    clicks = {e["query_id"] for e in events if e.get("action_name") == "click"}
    clicked_card = {
        e["query_id"]: e["event_attributes"]["object"]["object_id"] for e in events if e.get("action_name") == "click"
    }

    sessions = defaultdict(list)
    for q in queries:
        attributes = q.get("query_attributes") or {}
        q["session_id"] = attributes.get("session_id") or q["query_id"]
        q["config_version"] = attributes.get("config_version", "unknown")
        q["source"] = attributes.get("source", "unknown")
        q["zero"] = not q.get("query_response_hit_ids")
        q["clicked"] = q["query_id"] in clicks
        sessions[q["session_id"]].append(q)

    by_version = defaultdict(lambda: {"searches": 0, "zero": 0, "sessions": set(), "found": set(), "searches_to_find": []})
    failing = defaultdict(lambda: {"searches": 0, "zero": 0, "no_click": 0, "next": Counter(), "sessions": set()})
    chains = []
    labels = {card["id"]: f"{card['pokemon_name']} · {card['set_name']} · {card['card_number']}" for card in evaluate.cards()}
    for session_id, session in sessions.items():
        version = session[0]["config_version"]
        stats = by_version[(version, session[0]["source"])]
        stats["sessions"].add(session_id)
        for position, q in enumerate(session):
            stats["searches"] += 1
            stats["zero"] += q["zero"]
            if q["clicked"] and session_id not in stats["found"]:
                stats["found"].add(session_id)
                stats["searches_to_find"].append(position + 1)
            if q["clicked"]:
                continue
            row = failing[(version, q["user_query"].strip().lower())]
            row["searches"] += 1
            row["zero"] += q["zero"]
            row["no_click"] += not q["zero"]
            row["sessions"].add(session_id)
            if position + 1 < len(session):
                row["next"][session[position + 1]["user_query"]] += 1
        if len(session) > 1 or not any(q["clicked"] for q in session):
            last_click = next((q for q in reversed(session) if q["clicked"]), None)
            chains.append(
                {
                    "version": version,
                    "searches": [f"{q['user_query']} ({len(q.get('query_response_hit_ids') or [])})" for q in session],
                    "outcome": labels.get(clicked_card.get(last_click["query_id"]), "found") if last_click else "gave up",
                }
            )

    feedback = [
        {
            "outcome": e.get("event_attributes", {}).get("outcome"),
            "comment": e.get("message"),
            "session_id": e.get("session_id"),
        }
        for e in events
        if e.get("action_name") == "feedback" and e.get("message")
    ]
    feedback_by_session = {f["session_id"]: f for f in feedback}

    versions = []
    for (version, source), stats in by_version.items():
        found = stats["searches_to_find"]
        versions.append(
            {
                "version": version,
                "source": source,
                "sessions": len(stats["sessions"]),
                "searches": stats["searches"],
                "zero_rate": round(stats["zero"] / stats["searches"], 3) if stats["searches"] else 0,
                "found_rate": round(len(stats["found"]) / len(stats["sessions"]), 3) if stats["sessions"] else 0,
                "searches_per_find": round(sum(found) / len(found), 2) if found else None,
                "first": min(q["timestamp"] for s in stats["sessions"] for q in sessions[s]),
            }
        )
    versions.sort(key=lambda v: v["first"])
    current = versions[-1]["version"] if versions else None

    failures = []
    for (version, text), row in failing.items():
        if version != current:
            continue
        kind = "zero results" if row["zero"] else "weak results"
        if row["next"]:
            kind += ", then a retry"
        failures.append(
            {
                "query": text,
                "searches": row["searches"],
                "kind": kind,
                "retried_as": [q for q, _ in row["next"].most_common(3)],
                "feedback": next(
                    (feedback_by_session[s]["comment"] for s in row["sessions"] if s in feedback_by_session), None
                ),
            }
        )
    failures.sort(key=lambda f: (-f["searches"], f["query"]))

    return {
        "totals": {"searches": len(queries), "events": len(events), "sessions": len(sessions)},
        "versions": versions,
        "current_version": current,
        "failures": failures,
        "chains": dedupe([c for c in chains if c["version"] == current]),
        "feedback": feedback,
    }


def dedupe(chains: list[dict]) -> list[dict]:
    counts = Counter((tuple(c["searches"]), c["outcome"]) for c in chains)
    return [{"searches": list(searches), "outcome": outcome, "sessions": n} for (searches, outcome), n in counts.most_common()]

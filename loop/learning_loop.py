"""One run of the loop: record, find, then test the candidate if the agent changed it."""

from loop import configs, evaluate, scorecard, triage


def run() -> dict:
    card = scorecard.build()
    live_eval = evaluate.evaluate("live")
    triage.write(card, live_eval)
    if not configs.exists("candidate"):
        configs.copy("live", "candidate")
    live, candidate = configs.load("live"), configs.load("candidate")
    result = {
        "record": card["totals"],
        "find": card,
        "live_version": live.version,
        "candidate_version": candidate.version,
    }
    if candidate.version == live.version:
        result["fix"] = {"status": "waiting"}
        return result
    result["fix"] = {"status": "ready", "diff": configs.diff("live", "candidate")}
    result["test"] = evaluate.compare(live_eval, evaluate.evaluate("candidate"))
    return result

# Learning loop demo: instructions for the coding agent

You fix search relevance for a Pokemon card store that runs on OpenSearch. A person runs the learning loop, reads the scorecard, and asks you to fix a failure. The person ships; you never do.

## What to read

- `TRIAGE.md`: the scorecard from the UBI data, the retry chains, the agent feedback, and the judged queries that miss. The loop writes it; do not edit it.
- `configs/live/`: the config that serves traffic. Do not edit it.
- `configs/candidate/`: your working copy. `index.json` holds the index settings and mappings. `query.py` holds `build_query(text) -> dict`, which returns the OpenSearch query DSL.
- `data/judgments.json`: the judged queries of the offline test.

Do not read `presenter/`. It holds the answers for the talk.

## How to work

1. Group the failures in `TRIAGE.md` by cause. Prove the cause with OpenSearch, not a guess:
   - `curl -s localhost:9200/cards/_analyze -H 'Content-Type: application/json' -d '{"field": "pokemon_name", "text": "Embryon"}'`
   - `curl -s 'localhost:8000/api/search?q=Destined%20r'`
2. Pick one cause and fix only that cause in `configs/candidate/`. One change per candidate: one mapping change or one query clause, so the test says what the change did. Do not add tiebreakers or extra clauses to the same candidate; a later candidate can add them.
3. Run `uv run loop test`. It builds a new index if `index.json` changed, runs the judged queries on live and on the candidate, and applies the gate.
4. Iterate until the gate passes. Then stop and summarize the cause, the change, and the test result.

## Rules

- Some queries must return zero results, because the store has no correct card for them: `ETB`, `binder`, `booster box`. A change that always returns something fails the gate.
- Do not edit `data/judgments.json` to make the test pass.
- Do not change the loop code in `loop/`.

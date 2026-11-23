# Run of show

The coding agent must not read this folder. `CLAUDE.md` tells it so.

## Before the talk

1. Start Docker Desktop, then `make up setup`.
2. Warm the indexes of the reference fixes, so a fallback ship takes no time:
   `for f in presenter/fixes/*; do cp $f/* configs/candidate/ && uv run loop test > /dev/null; done`
3. `make reset seed`, then `make agent` once to check the API key. Then `make reset seed` again.
4. `make serve` in one terminal. Open http://localhost:8000. Open Claude Code in this folder in a second terminal.
5. Keep `TRIAGE.md` closed until the loop writes it.

`make seed` gives the scorecard history: 42 sessions of replayed customer traffic. `make agent` adds 22 live sessions in about 20 seconds.

## The talk, step by step

**1. Record (3 min).** Search `bulbaa` on the page: zero results. Show that UBI recorded it:
`curl -s 'localhost:9200/ubi_queries/_search?q=user_query:bulbaa' | jq '.hits.hits[0]._source'`.
Run `make agent` in the terminal. Each line is one customer request: the searches, the result counts, and the outcome. Point at the retries and the give-ups. The agent burns searches on the same dead ends.

**2. Find (3 min).** Click **Run learning loop**. Read the scorecard: the zero-result rate, searches per find, the failed queries with what the agent tried next, and the agent feedback. Open `TRIAGE.md`: the same data, written for a coding agent.

**3. Fix (5 to 8 min).** In Claude Code: *Read TRIAGE.md and fix the top failure.* Let it run `_analyze` and `loop test`. It usually picks one of the four causes in the README. A mapping change builds a new index in a few seconds.

**4. Test (2 min).** Click **Run learning loop** again. Show the diff, the judged queries that moved, and the three gate checks.

*Optional, the gate saves you:* `cp presenter/fixes/lastword-naive/* configs/candidate/` and run the loop. nDCG@10 goes up by 0.18, but `elite trainer box` and `booster box` now return cards. The gate fails, and the ship button stays off. Then `cp presenter/fixes/lastword/* configs/candidate/` passes.

**5. Ship (3 min).** Click **Ship**. The badge shows the new config version. Run `make agent` again, or `make seed` for a result with no model noise, and click **Run learning loop**. The scorecard has a row for each config version.

## Expected numbers

Each reference fix is one change on the baseline. Live nDCG@10 is 0.591 on the 35 judged queries.

| Fix | nDCG@10 | Wins | Gate |
| --- | --- | --- | --- |
| `phonetic`: `max_code_len: 8` | 0.631 | Embryon, Umbryon | pass |
| `fuzzy`: fuzziness on the one-word prefix clause | 0.681 | bulbaa, Banetted, Umbryon, Mewtoo | pass |
| `lastword`: a prefix match on the last word | 0.694 | Umbreon vm, Hops zaci, Charizard ob, Destined r | pass |
| `lastword-naive`: `bool_prefix` with the `or` operator | 0.775 | 10 queries | fail: `elite trainer box`, `booster box` |
| `cardnum`: a keyword subfield with leading zeros removed | 0.738 | 8 card-number queries | pass |

The reference fixes are full configs built on the baseline. After one ship, copying a second fix reverts the first, so ask the coding agent for the second fix instead.

## If something breaks

- The coding agent stalls: `cp presenter/fixes/<fix>/* configs/candidate/`, then run the loop.
- A bad ship: `make rollback`.
- No network for the model: `make seed` gives the same story with no language model. The card images come from pokemontcg.io; without network the page shows names only.
- Start over: `make reset seed`.

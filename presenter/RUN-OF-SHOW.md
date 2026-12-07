# Run of show

The coding agent must not read this folder. `CLAUDE.md` tells it so.

## Before the talk

1. Start Docker Desktop, then `make up setup`.
2. Warm the indexes of the reference fixes, so a fallback ship takes no time:
   `for f in presenter/fixes/*; do cp $f/* configs/candidate/ && uv run loop test > /dev/null; done`
3. `make reset seed`, then `make agent` once to check the API key. Then `make reset seed` again.
4. `make serve` in one terminal. Open http://localhost:8000, and the UBI dashboard at http://localhost:5601/app/dashboards#/view/learning-loop in a second tab. Open Claude Code in this folder in a second terminal.
5. Keep `TRIAGE.md` closed until the loop writes it.

`make seed` gives the scorecard history: 42 sessions of replayed customer traffic. `make agent` adds 22 live sessions in about 20 seconds.

## The talk, step by step

**1. Record (3 min).** Search `Embryon` on the page: zero results. Show that UBI recorded it:
`curl -s 'localhost:9200/ubi_queries/_search?q=user_query:Embryon' | jq '.hits.hits[0]._source'`.
Run `make agent` in the terminal. Each line is one customer request: the searches, the result counts, and the outcome. Point at the retries and the give-ups. The agent burns searches on the same dead ends. Switch to the dashboard tab: the same data in stock OpenSearch Dashboards, one row and one bar per config version.

**2. Find (3 min).** Click **Run learning loop**. Read the scorecard: the zero-result rate, searches per find, the failed queries with what the agent tried next, and the agent feedback. Open `TRIAGE.md`: the same data, written for a coding agent.

**3. Fix, iteration 1 (5 min).** In Claude Code: *Read TRIAGE.md. Embryon, Squirtel, Gyrados, and Mewtoo return zero results. Add phonetic matching on pokemon_name with the default double_metaphone settings, and test it.* Name the defaults: with a bare "fix them", rehearsals found a fuzzy whole-name match, or set `max_code_len: 8` at once, and either one skips iteration 2. It adds a `double_metaphone` subfield and a match clause, and the test shows `Embryon` going from 0 results to Emboar (0.00 → 0.30). It usually points out the code collision itself; leave that for iteration 2. A mapping change builds a new index in a few seconds. Then run steps 4 and 5.

**4. Test (2 min).** Click **Run learning loop** again. Show the diff, the judged queries that moved, and the three gate checks.

*Optional, the gate saves you:* `cp presenter/fixes/lastword-naive/* configs/candidate/` and run the loop. nDCG@10 goes up by 0.18, but `elite trainer box` and `booster box` now return cards. The gate fails, and the ship button stays off. Then `cp presenter/fixes/lastword/* configs/candidate/` passes.

**5. Ship (3 min).** Click **Ship**. The badge shows the new config version. Run `make agent` again, or `make seed` for a result with no model noise, and click **Run learning loop**. The scorecard has a row for each config version. On the dashboard tab, the new version shows up as a new bar within 10 seconds. Zero-result rate goes from about 44% to 32% after iteration 1, and searches per request goes from 1.69 to 1.50 after iteration 2, with replay traffic.

**Iteration 2 (5 min).** Search `Embryon` on the page again: it now returns Emboar, not zero. The phonetic match works, but it matches the wrong card. In the new scorecard, `embryon` has moved from "zero results" to "weak results". In Claude Code: *Read TRIAGE.md. Embryon now returns Emboar. Find out why and fix it.* With `_analyze` it finds that Embryon, Umbreon, and Emboar all encode to `AMPR`, because `double_metaphone` cuts codes to 4 characters. The fix is `max_code_len: 8`, which needs a new index. Test, ship, and search `Embryon` again: Umbreon.

## Expected numbers

Baseline nDCG@10 is 0.501 on the 35 judged queries, with 15 judged queries at zero results. `phonetic-2-code-len-8` is built on `phonetic-1-add`. Every other fix is one change on the baseline.

| Fix | Tested against | nDCG@10 | Wins | Gate |
| --- | --- | --- | --- | --- |
| `phonetic-1-add`: a `double_metaphone` subfield | baseline | 0.501 → 0.591 | Squirtel, Gyrados, Mewtoo, Embryon and Umbryon (now Emboar, partial) | pass |
| `phonetic-2-code-len-8`: `max_code_len: 8` | `phonetic-1-add` | 0.591 → 0.631 | Embryon, Umbryon (now Umbreon) | pass |
| `fuzzy`: fuzziness on the one-word prefix clause | baseline | 0.501 → 0.673 | bulbaa, Banetted, Umbryon, Squirtel, Gyrados, Mewtoo | pass |
| `lastword`: a prefix match on the last word | baseline | 0.501 → 0.613 | Umbreon vm, Destined r, Hops zaci, Charizard ob | pass |
| `lastword-naive`: `bool_prefix` with the `or` operator | baseline | 0.501 → 0.686 | 10 queries | fail: `elite trainer box` |
| `cardnum`: a keyword subfield with leading zeros removed | baseline | 0.501 → 0.648 | 8 card-number queries | pass |

The reference fixes are full configs. The two phonetic fixes ship in order on top of the baseline. After any other ship, copying a reference fix reverts the earlier changes, so ask the coding agent for the next fix instead.

Rehearsal on 2026-12-07 with Claude Code: iteration 1 took about 1.5 minutes and gave 0.501 → 0.591. Iteration 2, with the prompt above, set `max_code_len: 8` and gave 0.591 → 0.631. Both passed the gate.

## If something breaks

- The coding agent stalls: `cp presenter/fixes/<fix>/* configs/candidate/`, then run the loop. For the phonetic story, use `phonetic-1-add`, ship it, then use `phonetic-2-code-len-8`.
- A bad ship: `make rollback`.
- No network for the model: `make seed` gives the same story with no language model. The card images come from pokemontcg.io; without network the page shows names only.
- Start over: `make reset seed`.

# Your agents are searching. Is your search learning?

The demo for the talk *Building an Autonomous Search Relevance Engine on OpenSearch*. A shopping agent searches a Pokémon card store. OpenSearch records every search and click with User Behavior Insights (UBI). One button turns that data into a scorecard, a coding agent fixes the top failure live, and the same button tests the fix offline and ships it.

```mermaid
flowchart LR
  A[Shopping agent] -->|search| S[OpenSearch + UBI]
  S --> R[1. Record<br>ubi_queries, ubi_events]
  R --> F[2. Find<br>scorecard, TRIAGE.md]
  F --> X[3. Fix<br>coding agent edits configs/candidate]
  X --> T[4. Test<br>judged queries, gate]
  T --> P[5. Ship<br>new index, alias swap, ledger]
  P --> A
```

## Quick start

You need Docker, [uv](https://docs.astral.sh/uv/), and `ANTHROPIC_API_KEY` for the live agent.

```bash
make up      # OpenSearch 3.10 with the UBI and analysis-phonetic plugins, and OpenSearch Dashboards
make setup   # build the baseline index (17,543 cards), the UBI indexes, and the UBI dashboard
make seed    # replay recorded customer sessions, no language model needed
make agent   # the shopping agent searches live
make serve   # http://localhost:8000
```

The UBI dashboard is at http://localhost:5601/app/dashboards#/view/learning-loop. It groups the UBI data by the config version that served each search: searches, sessions, and zero-result rate from `ubi_queries`, and requests, found rate, and searches per request from the agent feedback in `ubi_events`. It also lists the zero-result queries and the feedback of each request where the agent gave up. It refreshes every 10 seconds, so a ship shows up as a new column.

Click **Run learning loop**. Then open a coding agent in this folder (Claude Code reads `CLAUDE.md`) and say: *Read TRIAGE.md and fix the top failure.* For a repeatable run, the **Agent fix** button in the Fix step (or `make fix`) plays back a recorded Claude Code run and applies the files it produced. Recordings live in `presenter/recordings/` and run in order: the button plays the one that starts from the live config. Click the button again to test the fix, then **Ship**. Run `make agent` again and the scorecard shows the new config next to the old one.

`make reset` starts over. `make rollback` undoes the last ship.

## The case

The failures are the kind a real card store sees: misspelled names (`Embryon` for Umbreon, `bulbaa`, `Banetted`), half-typed words (`Destined r`, `Hops zaci`), and card numbers typed with leading zeros (`Snorlax 027/064`). The starting config has prefix matching on the card name, and fuzziness only for queries of two words or more. It has no phonetic matching, so `Embryon` returns zero results, and the loop adds phonetic matching in two iterations.

The index holds the Pokémon cards of the public [Pokémon TCG dataset](https://github.com/PokemonTCG/pokemon-tcg-data) (MIT), with no Trainer or Energy cards. The searchable fields are `pokemon_name`, `set_name`, `card_number`, and `artist`. `scripts/prepare_data.py` builds `data/cards.jsonl.gz` from it.

The failures have these causes, and each one is a fix that the coding agent can find:

| Cause | Searches it breaks | Kind of change |
| --- | --- | --- |
| The card name has no phonetic matching | `Embryon`, `Umbryon`, `Squirtel`, `Gyrados`, `Mewtoo` | mapping, so a new index |
| After phonetic matching is added, the `double_metaphone` code is cut to 4 characters, so Umbreon, Embryon, and Emboar collide and `Embryon` returns Emboar | `Embryon`, `Umbryon` | mapping, so a new index |
| One-word queries get no fuzziness | `bulbaa`, `Banetted` | query |
| Only one-word queries get a prefix match, so the last word of a longer query must be complete | `Destined r`, `Hops zaci`, `Umbreon vm` | query |
| The tokenizer splits card numbers and keeps leading zeros | `Snorlax 027/064`, `Charizard 004/102` | mapping, so a new index |

Some searches must stay at zero: the store sells single cards, so `ETB` and `binder` have no correct result. The easy fix for the prefix problem returns results for `elite trainer box`, and the gate stops it.

## How each step works

**Record.** Each search sends an `ext.ubi` block with the query, so the UBI plugin writes the query and its result ids to `ubi_queries`. The block carries `session_id`, the traffic source, and the config version in `query_attributes`. A pick writes a `click` event to `ubi_events`. The agent also writes a `feedback` event with one sentence on what went wrong with search, whether it found the card, and how many searches it used. See `loop/search.py`.

The UBI plugin maps `query_attributes` as `flat_object`, and a terms aggregation on a field inside it returns junk buckets. So an ingest pipeline on `ubi_queries` copies `config_version`, `traffic`, and `session_id` to top-level keyword fields, and adds `num_results` and `zero_result`. The dashboard groups by these fields. See `init_ubi()` in `loop/opensearch.py`.

**Find.** `loop/scorecard.py` reads both UBI indexes and groups the searches into sessions. It counts zero-result searches, searches with results that the agent did not pick, and retries, and it gives searches per find for each config version: how many searches a session spends before the agent finds the card. The loop writes the scorecard to `TRIAGE.md` for the coding agent.

**Fix.** A config is a folder: `index.json` holds the settings and mappings, and `query.py` holds `build_query(text)`. The coding agent edits `configs/candidate/` only. A person picks what to fix and decides to ship.

**Test.** `loop/evaluate.py` runs the judged queries in `data/judgments.json` on live and on the candidate, without the UBI block, so the test adds no traffic. A judgment is a set of field rules; a card that matches all rules gets grade 3, and a card that matches some gets grade 1. The gate passes when nDCG@10 gains at least 0.01, no query loses more than 0.2, and no no-answer query gains results. The sign test p value is shown, but the gate does not use it.

**Ship.** The index name is a hash of `index.json`, so a mapping change builds a new index and a query change reuses the old one. Ship points the `cards` alias at the candidate index, keeps the old config in `configs/history/`, and writes a row to `data/ledger.jsonl` with the before and after numbers and the diff.

## What this demo leaves out

This loop has a person at two points: a person reads the scorecard and picks the failure, and a person ships. Each part below replaces a person or a guess, and each part is real work:

- **Judgments.** The 35 judged queries here are written by hand. A real loop grades results with a language-model judge, and checks the judge against human grades.
- **Evidence.** The gate here has no holdout split and no significance test. A real gate tests on queries that the fix never saw and asks for a significant gain.
- **Online tests.** An offline pass is not proof. A real loop tests the champion on a share of live traffic before it promotes it.
- **Candidates.** Here the coding agent writes the fix. A real loop tries a catalog of known config variants in parallel and learns which ones win on which kinds of index.
- **Mappings and lifecycle.** A real system picks the analyzers from the data, rebuilds indexes in the background, and removes old ones.
- **Ranking.** Learning to rank, trained from the clicks that UBI records, comes after the text matching is right.

## Layout

```
configs/baseline/   the starting config, with no phonetic matching
configs/live/       the config that serves traffic (created by setup, not in git)
configs/candidate/  the working copy of the coding agent (not in git)
data/               cards, judged queries, agent tasks, ledger
loop/               record, find, test, ship, the agent, and the web server
web/index.html      the demo page
presenter/          the run of show and the reference fixes; the coding agent does not read it
```

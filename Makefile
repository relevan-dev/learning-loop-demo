.PHONY: up setup dashboards serve seed agent loop fix1 fix2 test ship rollback reset down

up:       ## start OpenSearch (UBI and phonetic plugins) and OpenSearch Dashboards
	docker compose up -d --build --wait

setup:    ## build the baseline index, the alias, the UBI indexes, and the dashboard
	uv run loop setup
	uv run loop dashboards

dashboards: ## load the UBI dashboard into OpenSearch Dashboards on http://localhost:5601
	uv run loop dashboards

serve:    ## the demo page on http://localhost:8000
	uv run loop serve

seed:     ## replay recorded customer sessions, no language model
	uv run loop agent --replay

agent:    ## the shopping agent searches live (needs ANTHROPIC_API_KEY)
	uv run loop agent

loop:     ## scorecard, TRIAGE.md, and a test of the candidate
	uv run loop loop

fix1:     ## play back the recorded iteration 1 fix (phonetic matching) and apply it
	uv run loop fix iteration-1

fix2:     ## play back the recorded iteration 2 fix (max_code_len 8) and apply it
	uv run loop fix iteration-2

test:     ## test the candidate against live on the judged queries
	uv run loop test

ship:     ## promote the candidate if it passes the gate
	uv run loop ship

rollback: ## undo the last promotion
	uv run loop rollback

reset:    ## start the demo over
	uv run loop reset

down:
	docker compose down

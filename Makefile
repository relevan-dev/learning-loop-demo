.PHONY: up setup dashboards serve seed agent loop fix test ship rollback reset down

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

fix:      ## play back the next recorded coding-agent fix and apply it (the page has a button too)
	uv run loop fix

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

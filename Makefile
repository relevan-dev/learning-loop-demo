.PHONY: up setup serve seed agent loop test ship rollback reset down

up:       ## start OpenSearch with the UBI and phonetic plugins
	docker compose up -d --build --wait

setup:    ## build the baseline index, the alias, and the UBI indexes
	uv run loop setup

serve:    ## the demo page on http://localhost:8000
	uv run loop serve

seed:     ## replay recorded customer sessions, no language model
	uv run loop agent --replay

agent:    ## the shopping agent searches live (needs ANTHROPIC_API_KEY)
	uv run loop agent

loop:     ## scorecard, TRIAGE.md, and a test of the candidate
	uv run loop loop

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

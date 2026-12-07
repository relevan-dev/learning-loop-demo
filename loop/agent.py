"""A shopping agent that searches the card store for each customer request. Every search goes through UBI."""

import asyncio
import json
import os
import uuid

from loop import evaluate
from loop.paths import DATA
from loop.search import live_search, record_click, record_feedback

CLIENT_ID = "shopping-agent"
MAX_SEARCHES = 5
MODEL = os.environ.get("AGENT_MODEL", "claude-haiku-5-5")

SYSTEM = f"""You are the shopping agent of a Pokemon trading card store. A customer sends a request.
Find the exact card the customer wants with the search tool.
Your first search must be the customer's request exactly as written. If the results do not hold the card, search again with a better query.
You have at most {MAX_SEARCHES} searches. The store sells single cards only.
If the request names no printing, any printing of the card is fine. If it names only a set, any card from the set is fine.
When you find the card, call pick_card with its id. If you cannot find it, call give_up.
Both tools take feedback: one sentence for the search team about what went wrong with search, if anything."""

TOOLS = [
    {
        "name": "search",
        "description": "Search the card store. Returns up to 10 cards.",
        "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    },
    {
        "name": "pick_card",
        "description": "Pick the card the customer wants. Ends the task.",
        "input_schema": {
            "type": "object",
            "properties": {"card_id": {"type": "string"}, "feedback": {"type": "string"}},
            "required": ["card_id", "feedback"],
        },
    },
    {
        "name": "give_up",
        "description": "Stop: the card is not in the results. Ends the task.",
        "input_schema": {"type": "object", "properties": {"feedback": {"type": "string"}}, "required": ["feedback"]},
    },
]


def tasks() -> list[dict]:
    return json.loads((DATA / "agent_tasks.json").read_text())["tasks"]


def describe(hit: dict) -> str:
    return f"{hit['id']}: {hit['pokemon_name']} · {hit['set_name']} · {hit['card_number']}"


class Session:
    def __init__(self, request: str, source: str = "agent"):
        self.request = request
        self.source = source
        self.id = str(uuid.uuid4())
        self.searches: list[str] = []
        self.seen: dict[str, tuple[str, int, dict]] = {}
        self.last_query_id: str | None = None
        self.config_version = ""
        self.outcome = "gave up"

    def search(self, text: str) -> list[dict]:
        result = live_search(text, self.id, CLIENT_ID, self.source)
        self.last_query_id = result["query_id"]
        self.config_version = result["config_version"]
        self.searches.append(f"{text} ({len(result['hits'])})")
        for position, hit in enumerate(result["hits"], start=1):
            self.seen[hit["id"]] = (result["query_id"], position, hit)
        return result["hits"]

    def pick(self, card_id: str, feedback: str) -> None:
        query_id, position, hit = self.seen[card_id]
        record_click(query_id, card_id, position, self.id, CLIENT_ID, self.config_version, self.source)
        record_feedback(
            query_id, "found", feedback, self.id, CLIENT_ID, self.config_version, self.source, len(self.searches)
        )
        self.outcome = f"{hit['pokemon_name']} · {hit['set_name']} · {hit['card_number']}"

    def give_up(self, feedback: str) -> None:
        record_feedback(
            self.last_query_id,
            "gave_up",
            feedback,
            self.id,
            CLIENT_ID,
            self.config_version,
            self.source,
            len(self.searches),
        )

    def line(self) -> str:
        mark = "✗" if self.outcome == "gave up" else "✓"
        return f"{mark} {' → '.join(self.searches)}  ⇒  {self.outcome}"


async def run_llm_task(client, task: dict) -> Session:
    session = Session(task["request"])
    messages = [{"role": "user", "content": f"Customer request: {task['request']}"}]
    for _ in range(MAX_SEARCHES + 2):
        response = await client.messages.create(
            model=MODEL, max_tokens=1024, system=SYSTEM, tools=TOOLS, messages=messages
        )
        messages.append({"role": "assistant", "content": response.content})
        calls = [block for block in response.content if block.type == "tool_use"]
        if not calls:
            break
        results = []
        for call in calls:
            if call.name == "search" and len(session.searches) < MAX_SEARCHES:
                hits = await asyncio.to_thread(session.search, call.input["query"])
                content = "\n".join(describe(h) for h in hits) or "No results."
            elif call.name == "search":
                content = "Search limit reached. Call pick_card or give_up."
            elif call.name == "pick_card" and call.input["card_id"] in session.seen:
                await asyncio.to_thread(session.pick, call.input["card_id"], call.input["feedback"])
                return session
            elif call.name == "pick_card":
                content = "That id was not in your results."
            else:
                await asyncio.to_thread(session.give_up, call.input["feedback"])
                return session
            results.append({"type": "tool_result", "tool_use_id": call.id, "content": content})
        messages.append({"role": "user", "content": results})
    await asyncio.to_thread(session.give_up, "Ran out of turns before finding the card.")
    return session


def run_replay_task(task: dict) -> Session:
    """Replay a fixed search sequence. Pick a top-3 result that matches the target, like a person scanning."""
    session = Session(task["request"], source="replay")
    for text in task["replay"]:
        hits = session.search(text)
        target = task["target"]
        match = next((h for h in hits[:3] if target and evaluate.grade(h, target) == 3), None)
        if match:
            tries = len(session.searches)
            note = "Found it on the first search." if tries == 1 else (
                f"Found it on search {tries}; '{task['replay'][0]}' did not find it."
            )
            session.pick(match["id"], note)
            return session
    session.give_up(f"No search found the card. Tried: {', '.join(task['replay'])}.")
    return session


async def run(replay: bool = False, concurrency: int = 6) -> list[Session]:
    if replay:
        sessions = [run_replay_task(task) for task in tasks() for _ in range(task["count"])]
        for session in sessions:
            print(session.line(), flush=True)
        return sessions

    from anthropic import AsyncAnthropic

    client = AsyncAnthropic()
    gate = asyncio.Semaphore(concurrency)

    async def one(task):
        async with gate:
            session = await run_llm_task(client, task)
            print(session.line(), flush=True)
            return session

    return await asyncio.gather(*(one(task) for task in tasks()))

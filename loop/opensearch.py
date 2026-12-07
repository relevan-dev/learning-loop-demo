"""The OpenSearch calls: index builds, the live alias, searches, and UBI."""

import gzip
import json
import os
import uuid

import httpx

from loop.configs import Config
from loop.paths import DATA

URL = os.environ.get("OPENSEARCH_URL", "http://localhost:9200")
ALIAS = "cards"
SOURCE_FIELDS = ["id", "pokemon_name", "set_name", "card_number", "artist", "rarity", "image"]

client = httpx.Client(base_url=URL, timeout=60)


def load_cards() -> list[dict]:
    with gzip.open(DATA / "cards.jsonl.gz", "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def index_exists(name: str) -> bool:
    return client.head(f"/{name}").status_code == 200


def ensure_index(config: Config) -> str:
    """Build the index of a config if it does not exist. The name is a hash of index.json."""
    name = config.index_name
    if index_exists(name):
        return name
    client.put(f"/{name}", json=config.index_definition).raise_for_status()
    cards = load_cards()
    for start in range(0, len(cards), 2000):
        lines = []
        for card in cards[start : start + 2000]:
            lines.append(json.dumps({"index": {"_index": name, "_id": card["id"]}}))
            lines.append(json.dumps(card))
        response = client.post(
            "/_bulk", content="\n".join(lines) + "\n", headers={"Content-Type": "application/x-ndjson"}
        )
        response.raise_for_status()
        if response.json()["errors"]:
            raise RuntimeError(f"bulk load into {name} had errors")
    client.post(f"/{name}/_refresh").raise_for_status()
    return name


def live_index() -> str | None:
    response = client.get(f"/_alias/{ALIAS}")
    if response.status_code != 200:
        return None
    return next(iter(response.json()))


def point_alias(index: str) -> None:
    actions = [{"add": {"index": index, "alias": ALIAS}}]
    current = live_index()
    if current and current != index:
        actions.insert(0, {"remove": {"index": current, "alias": ALIAS}})
    client.post("/_aliases", json={"actions": actions}).raise_for_status()


UBI_QUERIES_PIPELINE = {
    "description": "Copy the demo fields out of query_attributes, which is a flat_object field that aggregations cannot use",
    "processors": [
        {
            "script": {
                "source": """
                    def attributes = ctx.query_attributes;
                    if (attributes != null) {
                      ctx.config_version = attributes.config_version;
                      ctx.traffic = attributes.source;
                      ctx.session_id = attributes.session_id;
                    }
                    def hits = ctx.query_response_hit_ids;
                    ctx.num_results = hits == null ? 0 : hits.size();
                    ctx.zero_result = ctx.num_results == 0 ? 1 : 0;
                """
            }
        }
    ],
}
DEMO_FIELDS = {
    "config_version": {"type": "keyword"},
    "traffic": {"type": "keyword"},
    "session_id": {"type": "keyword"},
}


def init_ubi() -> None:
    """Create ubi_queries and ubi_events, and add the fields the dashboard groups by.

    The plugin refuses a second initialize call, so check first.
    """
    if not index_exists("ubi_queries"):
        client.post("/_plugins/ubi/initialize").raise_for_status()
    client.put("/_ingest/pipeline/ubi-queries-fields", json=UBI_QUERIES_PIPELINE).raise_for_status()
    client.put("/ubi_queries/_settings", json={"index.default_pipeline": "ubi-queries-fields"}).raise_for_status()
    client.put(
        "/ubi_queries/_mapping",
        json={"properties": {**DEMO_FIELDS, "num_results": {"type": "integer"}, "zero_result": {"type": "integer"}}},
    ).raise_for_status()
    client.put(
        "/ubi_events/_mapping",
        json={"properties": {**DEMO_FIELDS, "found": {"type": "integer"}, "searches": {"type": "integer"}}},
    ).raise_for_status()


def search(config: Config, text: str, index: str, ubi: dict | None = None, size: int = 10) -> dict:
    """Run one search. With `ubi`, the UBI plugin records the query and its results in ubi_queries."""
    body = {"size": size, "_source": SOURCE_FIELDS, "query": config.build_query(text)}
    query_id = None
    if ubi is not None:
        query_id = str(uuid.uuid4())
        body["ext"] = {"ubi": {"query_id": query_id, "user_query": text, "object_id_field": "id", **ubi}}
    response = client.post(f"/{index}/_search", json=body)
    response.raise_for_status()
    hits = [hit["_source"] for hit in response.json()["hits"]["hits"]]
    return {"query_id": query_id, "query": text, "hits": hits}


def record_event(event: dict) -> None:
    """Write one UBI event (a click or a feedback event) to ubi_events."""
    client.post("/ubi_events/_doc", json=event).raise_for_status()


def scroll_all(index: str) -> list[dict]:
    if not index_exists(index):
        return []
    client.post(f"/{index}/_refresh")
    response = client.post(f"/{index}/_search", json={"size": 10000, "query": {"match_all": {}}})
    response.raise_for_status()
    return [hit["_source"] for hit in response.json()["hits"]["hits"]]


def reset_ubi() -> None:
    for index in ("ubi_queries", "ubi_events"):
        if index_exists(index):
            client.delete(f"/{index}").raise_for_status()
    init_ubi()

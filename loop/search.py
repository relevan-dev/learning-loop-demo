"""Live searches: every search runs on the live alias and the UBI plugin records it."""

from datetime import datetime, timezone

from loop import configs, opensearch

APPLICATION = "card-search"


def live_search(text: str, session_id: str, client_id: str, source: str) -> dict:
    config = configs.load("live")
    result = opensearch.search(
        config,
        text,
        opensearch.ALIAS,
        ubi={
            "application": APPLICATION,
            "client_id": client_id,
            "query_attributes": {"session_id": session_id, "source": source, "config_version": config.version},
        },
    )
    result["config_version"] = config.version
    return result


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def record_click(
    query_id: str, card_id: str, position: int, session_id: str, client_id: str, config_version: str, traffic: str
) -> None:
    opensearch.record_event(
        {
            "application": APPLICATION,
            "action_name": "click",
            "query_id": query_id,
            "client_id": client_id,
            "session_id": session_id,
            "config_version": config_version,
            "traffic": traffic,
            "timestamp": now(),
            "message_type": "INFO",
            "event_attributes": {
                "session_id": session_id,
                "object": {"object_id": card_id, "object_id_field": "id"},
                "position": {"ordinal": position},
            },
        }
    )


def record_feedback(
    query_id: str | None,
    outcome: str,
    comment: str,
    session_id: str,
    client_id: str,
    config_version: str,
    traffic: str,
    searches: int,
) -> None:
    """One feedback event closes a request: whether the agent found the card, and how many searches it took."""
    opensearch.record_event(
        {
            "application": APPLICATION,
            "action_name": "feedback",
            "query_id": query_id,
            "client_id": client_id,
            "session_id": session_id,
            "config_version": config_version,
            "traffic": traffic,
            "found": int(outcome == "found"),
            "searches": searches,
            "timestamp": now(),
            "message_type": "INFO" if outcome == "found" else "WARN",
            "message": comment[:1000],
            "event_attributes": {"session_id": session_id, "outcome": outcome},
        }
    )

"""The OpenSearch Dashboards view of the UBI data: one dashboard, grouped by config version."""

import json
import os

import httpx

URL = os.environ.get("DASHBOARDS_URL", "http://localhost:5601")
DASHBOARD_ID = "learning-loop"
INDEX_REF = "kibanaSavedObjectMeta.searchSourceJSON.index"
FIRST_SEEN = {"type": "min", "schema": "orderAgg", "params": {"field": "timestamp"}}


def index_pattern(object_id: str, title: str, percent_fields: list[str]) -> dict:
    return {
        "type": "index-pattern",
        "id": object_id,
        "attributes": {
            "title": title,
            "timeFieldName": "timestamp",
            "fieldFormatMap": json.dumps({field: {"id": "percent", "params": {"pattern": "0.0%"}} for field in percent_fields}),
        },
    }


def by_version(agg_id: str, schema: str) -> dict:
    """Terms on config_version, oldest first, so the versions read left to right in ship order."""
    return {
        "id": agg_id,
        "enabled": True,
        "type": "terms",
        "schema": schema,
        "params": {
            "field": "config_version",
            "size": 20,
            "order": "asc",
            "orderBy": "custom",
            "orderAgg": {"id": f"{agg_id}-orderAgg", "enabled": True, **FIRST_SEEN},
            "customLabel": "Config version",
        },
    }


def metric(agg_id: str, kind: str, label: str, field: str | None = None) -> dict:
    params = {"customLabel": label}
    if field:
        params["field"] = field
    return {"id": agg_id, "enabled": True, "type": kind, "schema": "metric", "params": params}


def visualization(object_id: str, title: str, index: str, vis_type: str, aggs: list, params: dict, query: str = "") -> dict:
    return {
        "type": "visualization",
        "id": object_id,
        "attributes": {
            "title": title,
            "visState": json.dumps({"title": title, "type": vis_type, "aggs": aggs, "params": params}),
            "uiStateJSON": "{}",
            "description": "",
            "kibanaSavedObjectMeta": {
                "searchSourceJSON": json.dumps(
                    {"indexRefName": INDEX_REF, "query": {"query": query, "language": "kuery"}, "filter": []}
                )
            },
        },
        "references": [{"name": INDEX_REF, "type": "index-pattern", "id": index}],
    }


TABLE = {"perPage": 10, "showPartialRows": False, "showMetricsAtAllLevels": False, "showTotal": False}


def bar_chart(y_label: str) -> dict:
    return {
        "type": "histogram",
        "addLegend": True,
        "legendPosition": "right",
        "addTooltip": True,
        "categoryAxes": [
            {"id": "CategoryAxis-1", "type": "category", "position": "bottom", "show": True,
             "labels": {"show": True, "truncate": 100}, "title": {}}
        ],
        "valueAxes": [
            {"id": "ValueAxis-1", "name": "LeftAxis-1", "type": "value", "position": "left", "show": True,
             "scale": {"type": "linear", "mode": "normal"}, "labels": {"show": True, "truncate": 100},
             "title": {"text": y_label}}
        ],
        "seriesParams": [
            {"show": True, "type": "histogram", "mode": "normal", "data": {"label": y_label, "id": "1"},
             "valueAxis": "ValueAxis-1"}
        ],
        "labels": {"show": True},
        "times": [],
        "thresholdLine": {"show": False},
    }


def traffic_split() -> dict:
    return {"id": "3", "enabled": True, "type": "terms", "schema": "group",
            "params": {"field": "traffic", "size": 5, "order": "desc", "orderBy": "_key", "customLabel": "Traffic"}}


def saved_objects() -> list[dict]:
    feedback = "action_name:feedback"
    objects = [
        index_pattern("ubi-queries", "ubi_queries", ["zero_result"]),
        index_pattern("ubi-events", "ubi_events", ["found"]),
        visualization(
            "ll-queries-table", "Searches by config version", "ubi-queries", "table",
            [metric("1", "count", "Searches"), metric("2", "cardinality", "Sessions", "session_id"),
             metric("3", "avg", "Zero-result rate", "zero_result"), by_version("4", "bucket")],
            TABLE,
        ),
        visualization(
            "ll-requests-table", "Requests by config version", "ubi-events", "table",
            [metric("1", "count", "Requests"), metric("2", "avg", "Found rate", "found"),
             metric("3", "avg", "Searches per request", "searches"), by_version("4", "bucket")],
            TABLE, feedback,
        ),
        visualization(
            "ll-zero-rate", "Zero-result rate", "ubi-queries", "histogram",
            [metric("1", "avg", "Zero-result rate", "zero_result"), by_version("2", "segment"), traffic_split()],
            bar_chart("Zero-result rate"),
        ),
        visualization(
            "ll-searches-per-request", "Searches per request", "ubi-events", "histogram",
            [metric("1", "avg", "Searches per request", "searches"), by_version("2", "segment"), traffic_split()],
            bar_chart("Searches per request"), feedback,
        ),
        visualization(
            "ll-zero-queries", "Zero-result queries", "ubi-queries", "table",
            [metric("1", "count", "Searches"), by_version("2", "bucket"),
             {"id": "3", "enabled": True, "type": "terms", "schema": "bucket",
              "params": {"field": "user_query", "size": 15, "order": "desc", "orderBy": "1", "customLabel": "Query"}}],
            {**TABLE, "perPage": 15}, "zero_result:1",
        ),
        {
            "type": "search",
            "id": "ll-gave-up",
            "attributes": {
                "title": "Agent feedback when it gave up",
                "columns": ["config_version", "traffic", "searches", "message"],
                "sort": [["timestamp", "desc"]],
                "kibanaSavedObjectMeta": {
                    "searchSourceJSON": json.dumps(
                        {"indexRefName": INDEX_REF, "query": {"query": "action_name:feedback and found:0",
                                                               "language": "kuery"}, "filter": []}
                    )
                },
            },
            "references": [{"name": INDEX_REF, "type": "index-pattern", "id": "ubi-events"}],
        },
    ]
    layout = [
        ("ll-queries-table", "visualization", 0, 0, 24, 11),
        ("ll-requests-table", "visualization", 24, 0, 24, 11),
        ("ll-zero-rate", "visualization", 0, 11, 24, 14),
        ("ll-searches-per-request", "visualization", 24, 11, 24, 14),
        ("ll-zero-queries", "visualization", 0, 25, 20, 20),
        ("ll-gave-up", "search", 20, 25, 28, 20),
    ]
    panels, references = [], []
    for number, (object_id, kind, x, y, w, h) in enumerate(layout, start=1):
        name = f"panel_{number}"
        panels.append({"panelIndex": str(number), "gridData": {"x": x, "y": y, "w": w, "h": h, "i": str(number)},
                       "embeddableConfig": {}, "version": "3.10.0", "panelRefName": name})
        references.append({"name": name, "type": kind, "id": object_id})
    objects.append(
        {
            "type": "dashboard",
            "id": DASHBOARD_ID,
            "attributes": {
                "title": "Learning loop: UBI by config version",
                "description": "Searches, clicks, and agent feedback from User Behavior Insights, grouped by the config that served them.",
                "panelsJSON": json.dumps(panels),
                "optionsJSON": json.dumps({"useMargins": True, "hidePanelTitles": False}),
                "timeRestore": True,
                "timeFrom": "now-24h",
                "timeTo": "now",
                "refreshInterval": {"pause": False, "value": 10000},
                "kibanaSavedObjectMeta": {"searchSourceJSON": json.dumps({"query": {"query": "", "language": "kuery"},
                                                                          "filter": []})},
            },
            "references": references,
        }
    )
    return objects


def install() -> str:
    response = httpx.post(
        f"{URL}/api/saved_objects/_bulk_create",
        params={"overwrite": "true"},
        headers={"osd-xsrf": "true"},
        json=saved_objects(),
        timeout=30,
    )
    response.raise_for_status()
    errors = [o for o in response.json()["saved_objects"] if "error" in o]
    if errors:
        raise RuntimeError(f"saved objects failed: {errors}")
    return f"{URL}/app/dashboards#/view/{DASHBOARD_ID}"

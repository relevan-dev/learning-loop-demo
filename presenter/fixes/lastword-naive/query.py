"""The query of the live config. build_query turns the text of a search into OpenSearch query DSL."""

FIELDS = ["pokemon_name^3", "set_name^2", "card_number", "artist"]


def build_query(text: str) -> dict:
    words = text.split()

    if len(words) == 1:
        clauses = [
            {"multi_match": {"query": text, "fields": FIELDS}},
            {"match": {"pokemon_name.phonetic": {"query": text}}},
            {"match": {"pokemon_name.ac": {"query": text, "boost": 0.5}}},
        ]
    else:
        clauses = [
            {"multi_match": {"query": text, "fields": FIELDS, "type": "cross_fields", "operator": "and"}},
            {"multi_match": {"query": text, "fields": FIELDS, "fuzziness": "AUTO", "operator": "and"}},
            {"multi_match": {"query": text, "type": "bool_prefix", "fields": ["pokemon_name", "set_name"], "boost": 2}},
        ]

    return {"bool": {"should": clauses, "minimum_should_match": 1}}

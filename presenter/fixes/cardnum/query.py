"""The query of the live config. build_query turns the text of a search into OpenSearch query DSL."""

FIELDS = ["pokemon_name^3", "set_name^2", "card_number", "artist"]


def build_query(text: str) -> dict:
    words = text.split()
    numbers = [w for w in words if any(c.isdigit() for c in w)]
    others = [w for w in words if w not in numbers]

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
        ]

    for number in numbers:
        clauses.append({"match": {"card_number.exact": {"query": number, "boost": 3}}})
    if numbers and others:
        clauses.append({"multi_match": {"query": " ".join(others), "fields": FIELDS, "operator": "and"}})

    return {"bool": {"should": clauses, "minimum_should_match": 1}}

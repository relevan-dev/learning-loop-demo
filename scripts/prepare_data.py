"""Build data/cards.jsonl.gz from the public Pokemon TCG dataset. Like the Oberdex index, it holds Pokemon cards only.

Usage: python scripts/prepare_data.py <path to pokemon-tcg-data checkout>
Source: https://github.com/PokemonTCG/pokemon-tcg-data (MIT)
"""

import gzip
import json
import sys
from pathlib import Path

src = Path(sys.argv[1])
sets = {s["id"]: s for s in json.loads((src / "sets/en.json").read_text())}
out = Path(__file__).resolve().parent.parent / "data/cards.jsonl.gz"

count = 0
with gzip.open(out, "wt", encoding="utf-8") as f:
    for path in sorted((src / "cards/en").glob("*.json")):
        card_set = sets[path.stem]
        printed_total = card_set.get("printedTotal")
        for card in json.loads(path.read_text()):
            if card.get("supertype") != "Pokémon":
                continue
            number = card["number"]
            doc = {
                "id": card["id"],
                "pokemon_name": card["name"],
                "set_name": card_set["name"],
                "card_number": f"{number}/{printed_total}" if printed_total else number,
                "artist": card.get("artist"),
                "rarity": card.get("rarity"),
                "supertype": card.get("supertype"),
                "release_year": int(card_set["releaseDate"][:4]),
                "image": card.get("images", {}).get("small"),
            }
            f.write(json.dumps(doc, ensure_ascii=False) + "\n")
            count += 1

print(f"wrote {count} cards to {out}")

"""A search config is a folder with index.json (settings and mappings) and query.py (build_query)."""

import hashlib
import importlib.util
import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from loop.paths import CONFIGS


@dataclass
class Config:
    name: str
    path: Path
    index_definition: dict
    build_query: Callable[[str], dict]
    index_name: str
    version: str


def load(name: str) -> Config:
    path = CONFIGS / name
    index_text = (path / "index.json").read_text()
    query_text = (path / "query.py").read_text()
    spec = importlib.util.spec_from_file_location(f"config_{name}", path / "query.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    index_definition = json.loads(index_text)
    canonical = json.dumps(index_definition, sort_keys=True)
    return Config(
        name=name,
        path=path,
        index_definition=index_definition,
        build_query=module.build_query,
        index_name="cards-" + hashlib.sha256(canonical.encode()).hexdigest()[:8],
        version=hashlib.sha256((canonical + query_text).encode()).hexdigest()[:8],
    )


def exists(name: str) -> bool:
    return (CONFIGS / name / "query.py").exists()


def copy(source: str, target: str) -> None:
    shutil.rmtree(CONFIGS / target, ignore_errors=True)
    shutil.copytree(CONFIGS / source, CONFIGS / target, ignore=shutil.ignore_patterns("__pycache__"))


def diff(a: str, b: str) -> str:
    import difflib

    lines = []
    for file in ("index.json", "query.py"):
        before = (CONFIGS / a / file).read_text().splitlines(keepends=True)
        after = (CONFIGS / b / file).read_text().splitlines(keepends=True)
        lines.extend(difflib.unified_diff(before, after, f"{a}/{file}", f"{b}/{file}"))
    return "".join(lines)

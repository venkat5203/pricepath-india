"""Validate generated PBIR/project JSON against official Microsoft JSON schemas."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.parse import urlparse

import requests
from jsonschema import validators
from referencing import Registry, Resource

HOST = "developer.microsoft.com"
session = requests.Session()
schemas = {}


def fetch_schema(uri):
    if urlparse(uri).scheme != "https" or urlparse(uri).hostname != HOST:
        raise ValueError(f"Unexpected schema host: {uri}")
    if uri not in schemas:
        response = session.get(uri, timeout=20)
        response.raise_for_status()
        schemas[uri] = response.json()
    return schemas[uri]


def validate(root):
    registry = Registry(retrieve=lambda uri: Resource.from_contents(fetch_schema(uri)))
    count = 0
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.suffix not in {".json", ".pbip", ".pbir", ".pbism"}:
            continue
        obj = json.loads(p.read_text(encoding="utf-8"))
        if "$schema" not in obj:
            continue
        schema = fetch_schema(obj["$schema"])
        validator = validators.validator_for(schema)(schema, registry=registry)
        errors = sorted(validator.iter_errors(obj), key=lambda e: str(e.path))
        if errors:
            raise ValueError(str(p.relative_to(root)) + " : " + "; ".join(f"{list(e.path)} {e.message}" for e in errors))
        count += 1
    if count == 0:
        raise ValueError("No schema-bearing project files found")
    print(f"Validated {count} project/report JSON files against Microsoft schemas (not native runtime or TMSL model validation).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    validate(parser.parse_args().root)

"""Loads metadata.json (table/column descriptions, keywords, join hints) and renders it for prompts.
If the file is missing the agent still runs, with the built-in subject descriptions only."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_CANDIDATES = [os.path.join(_HERE, "metadata.json"), os.path.join(os.getcwd(), "metadata.json")]
_EMPTY = {"tables": [], "join_relationships": []}


def load():
    import json
    for p in _CANDIDATES:
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                return json.load(f)
    print(f"warning: metadata.json not found (looked in {_CANDIDATES}); continuing without it", file=sys.stderr)
    return _EMPTY


def table_menu() -> str:
    """Short menu for the table selector: name, description, keywords."""
    tables = load()["tables"]
    if not tables:
        from semantics import SUBJECTS
        return "\n".join(f"- {k}: {v}" for k, v in SUBJECTS.items())
    return "\n".join(f"- {t['name']}: {t['description']}  [keywords: {', '.join(t['keywords'])}]" for t in tables)


def full_schema() -> str:
    md, out = load(), []
    for t in md["tables"]:
        out.append(f"{t['name']} ({t['kind']}) - {t['description']}")
        if t["primary_key"]:
            out.append(f"  key: {t['primary_key']}")
        out += [f"  {c}: {d}" for c, d in t["columns"].items()]
    if md["join_relationships"]:
        out.append("Joins (hints, not rules):")
        out += [f"  {j['table1']}.{j['left_key']} = {j['table2']}.{j['right_key']} ({j['join_type']}): {j['description']}"
                for j in md["join_relationships"]]
    return "\n".join(out)

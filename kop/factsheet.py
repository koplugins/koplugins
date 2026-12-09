"""One screen per plugin doc: only its factual claims, each with where it came from."""

from __future__ import annotations

MAX_FACTS = 30


def render_factsheet(doc: dict) -> str:
    facts = [(f["claim"], f["source"]) for f in doc.get("facts") or []]
    lines = [
        f"PAGE /plugin/{doc.get('id', '?')}",
        f"Title: {doc.get('title', '')}",
        f"Description: {doc.get('description', '')}",
        f"Works on: {doc.get('works_on')}   KOReader: {doc.get('koreader_min') or 'any'}   "
        f"CJK: {doc.get('cjk')}   Category: {doc.get('category')}",
        "Facts to check:",
    ]
    for i, (claim, source) in enumerate(facts[:MAX_FACTS], 1):
        lines.append(f"{i}. {claim} — source: {source}")
    if len(facts) > MAX_FACTS:
        lines.append(f"…and {len(facts) - MAX_FACTS} more in the file")
    lines.append(f"Approved: {'yes' if doc.get('approved') else 'no'}")
    return "\n".join(lines)

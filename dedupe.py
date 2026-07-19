from __future__ import annotations

import re
from typing import Dict, List

STOPWORDS = {"ve", "ile", "icin", "a", "s", "as", "ltd", "sti", "sirketi", "san", "tic", "the", "inc", "grup", "group", "holding"}


def normalize(text: str) -> str:
    text = (text or "").casefold()
    table = str.maketrans({"ı": "i", "ğ": "g", "ü": "u", "ş": "s", "ö": "o", "ç": "c"})
    text = text.translate(table)
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return " ".join(sorted(w for w in text.split() if w not in STOPWORDS))


def make_key(item: Dict) -> str:
    title = normalize(item.get("title", ""))
    company = normalize(item.get("company", ""))
    return f"{title}::{company}" if company else title


def merge_duplicates(listings: List[Dict]) -> List[Dict]:
    merged: Dict[str, Dict] = {}
    for raw in listings:
        item = dict(raw)
        key = make_key(item)
        if not key:
            continue
        item["dedup_key"] = key
        if key not in merged:
            item["all_sources"] = [item["source"]]
            merged[key] = item
            continue
        current = merged[key]
        if item["source"] not in current["all_sources"]:
            current["all_sources"].append(item["source"])
        if not current.get("company") and item.get("company"):
            current["company"] = item["company"]
        if not current.get("location") and item.get("location"):
            current["location"] = item["location"]
    return list(merged.values())

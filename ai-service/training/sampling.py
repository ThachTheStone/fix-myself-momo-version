"""Reproducible training-only sampling; no evaluation rows are used."""

from __future__ import annotations

import json
import random
import unicodedata
from pathlib import Path
from typing import Any


def read_rows(path: Path) -> list[dict[str, Any]]:
    """Reuse immutable-by-convention rows when identical lines are repeated."""
    rows: list[dict[str, Any]] = []
    cache: dict[str, dict[str, Any]] = {}
    with path.open(encoding="utf-8") as source:
        for line in source:
            if not line.strip():
                continue
            if line not in cache:
                cache[line] = json.loads(line)
            rows.append(cache[line])
    return rows


def is_focused_task(row: dict[str, Any]) -> bool:
    if not row["expect"] or row["expect"][0]["tool"] != "create_task":
        return False
    text = unicodedata.normalize("NFKD", row["message"].casefold()).replace("đ", "d")
    text = " ".join("".join(ch for ch in text if not unicodedata.combining(ch)).split())
    return any(
        text.endswith(phrase)
        for phrase in (
            "hom nay",
            "ngay mai",
            "sang nay",
            "chieu nay",
            "thu hai tuan sau",
            "uu tien cao nhat",
        )
    )


def training_indices(rows: list[dict[str, Any]], repeats: int, seed: int) -> list[int]:
    if repeats < 1:
        raise ValueError("focus repeats must be positive")
    indices = list(range(len(rows)))
    indices.extend(
        index for index, row in enumerate(rows) if is_focused_task(row) for _ in range(repeats - 1)
    )
    random.Random(seed).shuffle(indices)
    return indices


def selected_indices(
    rows: list[dict[str, Any]], repeats: int, seed: int, start: int, count: int
) -> list[int]:
    if not rows or start < 0 or count < 1:
        raise ValueError("Rows and count must be nonempty and start must be nonnegative")
    indices = training_indices(rows, repeats, seed)
    return [indices[(start + offset) % len(indices)] for offset in range(count)]

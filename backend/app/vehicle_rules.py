"""Canonical vehicle class lookup shared by driving authority and racing."""
from __future__ import annotations

from typing import Any


def vehicle_class(spec: dict[str, Any]) -> str:
    """Read the catalogue 'class' key, with a legacy 'category' fallback."""
    value = spec.get("class")
    if value is None or str(value).strip() == "":
        value = spec.get("category", "")
    return str(value).strip().lower()

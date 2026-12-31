"""Check a bounded batch of synthetic R23 blood partitions independently."""

import json
import sys
from decimal import Decimal, InvalidOperation
from typing import Any

from src.domain.services.blood_partition import check_partition


def _unique(fields: list[tuple[str, Any]]) -> dict[str, Any]:
    row = dict(fields)
    if len(row) != len(fields):
        raise ValueError("Duplicate R23 input key")
    return row


def readback(raw: bytes) -> list[dict[str, float]]:
    if len(raw) > 1_048_576:
        raise ValueError("Input exceeds 1 MiB")
    try:
        rows = json.loads(raw, object_pairs_hook=_unique, parse_float=Decimal)
    except InvalidOperation as exc:
        raise ValueError("Invalid decimal input") from exc
    if not isinstance(rows, list) or not 1 <= len(rows) <= 512:
        raise ValueError("Supply 1 to 512 synthetic R23 rows")
    return [check_partition(row) for row in rows]


if __name__ == "__main__":
    try:
        print(json.dumps(readback(sys.stdin.buffer.read(1_048_577)), allow_nan=False, separators=(",", ":")))
    except (ValueError, RecursionError) as exc:
        raise SystemExit(f"Partition readback rejected input: {exc}") from None

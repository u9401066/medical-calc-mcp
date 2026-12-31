"""Read synthetic R24 renal and blood-volume counters. No identifiers or clinical registry."""

import json
import sys
from decimal import Decimal, InvalidOperation

from src.domain.services.renal_window import check_renal_window


def _unique(fields: list[tuple[str, object]]) -> dict[str, object]:
    row = dict(fields)
    if len(row) != len(fields):
        raise ValueError("Repeated field in R24 input")
    return row


def readback(raw: bytes) -> list[dict[str, float]]:
    if len(raw) > 1_048_576:
        raise ValueError("Input exceeds 1 MiB")
    try:
        rows = json.loads(raw, object_pairs_hook=_unique, parse_float=Decimal)
    except InvalidOperation as exc:
        raise ValueError("Invalid decimal counter") from exc
    if not isinstance(rows, list) or not 1 <= len(rows) <= 2048:
        raise ValueError("Expected 1 to 2048 synthetic R24 windows")
    return [check_renal_window(row) for row in rows]


if __name__ == "__main__":
    try:
        print(json.dumps(readback(sys.stdin.buffer.read(1_048_577)), allow_nan=False, separators=(",", ":")))
    except (ValueError, RecursionError) as exc:
        raise SystemExit(f"Renal window readback rejected input: {exc}") from None

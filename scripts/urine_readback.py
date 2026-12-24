"""Synthetic complete bag collections through the registered MCP calculator."""

import asyncio
import json
import logging
import sys
from typing import Any

from scripts.window_readback import windows
from src.domain.services.calculators.timed_urine_output import FIELDS, TimedUrineOutputCalculator


async def read(raw: bytes) -> dict[str, Any]:
    calculator = TimedUrineOutputCalculator()
    return {
        "calculator_id": calculator.tool_id,
        "formula_version": "timed-collection-v1",
        "windows": await windows(raw, calculator, FIELDS, "mL/kg/h", "collected_ml_kg_h"),
        "limits": "Bag arrivals only. Duration and the hourly rate do not establish renal production, anuria or AKI.",
    }


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    print(json.dumps(asyncio.run(read(sys.stdin.buffer.read(8193))), ensure_ascii=False, allow_nan=False))

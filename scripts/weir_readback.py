"""Run paired steady calorimetry rows through the actual local MCP calculate tool."""

import asyncio
import json
import logging
import sys
from typing import Any

from scripts.window_readback import windows
from src.domain.services.calculators.weir_calorimetry import FIELDS, WeirCalorimetryCalculator


async def read(raw: bytes) -> dict[str, Any]:
    calculator = WeirCalorimetryCalculator()
    rates = await windows(raw, calculator, FIELDS, "kcal/day", "kcal_day")
    return {
        "calculator_id": calculator.tool_id,
        "formula_version": "nonprotein-Weir-1949",
        "windows": rates,
        "limits": "Paired measurements only. Neither tissue demand nor organ masses are identified.",
    }


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    print(json.dumps(asyncio.run(read(sys.stdin.buffer.read(8193))), ensure_ascii=False, allow_nan=False))

"""Compare synthetic steady regional Fick balances through registered MCP and the domain implementation."""

import asyncio
import json
import logging
import sys
from typing import Any

from scripts.window_readback import windows
from src.domain.services.calculators.regional_fick_oxygen import FIELDS, RegionalFickOxygenCalculator


async def read(raw: bytes) -> dict[str, Any]:
    calculator = RegionalFickOxygenCalculator()
    return {
        "calculator_id": calculator.tool_id,
        "formula_version": "regional-fick-v1",
        "windows": await windows(raw, calculator, FIELDS, "mL STPD/min", "uptake_ml_min"),
        "limits": "Paired steady blood oxygen content only. Uptake, delivery and return are mL STPD/min. No inference of demand, deficiency or injury.",
    }


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    print(json.dumps(asyncio.run(read(sys.stdin.buffer.read(8193))), ensure_ascii=False, allow_nan=False))

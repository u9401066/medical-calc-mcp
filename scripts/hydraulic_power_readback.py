"""Check synthetic hydraulic windows using both registered MCP and direct domain arithmetic."""

import asyncio
import json
import logging
import sys
from typing import Any

from scripts.window_readback import windows
from src.domain.services.calculators.hydraulic_power_window import FIELDS, HydraulicPowerWindowCalculator


async def read(raw: bytes) -> dict[str, Any]:
    calculator = HydraulicPowerWindowCalculator()
    return {
        "calculator_id": calculator.tool_id,
        "formula_version": "hydraulic-power-v1",
        "windows": await windows(raw, calculator, FIELDS, "W", "mean_power_w"),
        "limits": "Synchronized piecewise-constant pressure difference and flow at one plane. Signed pressure work only. No clinical CPO or inference from means.",
    }


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    print(json.dumps(asyncio.run(read(sys.stdin.buffer.read(8193))), ensure_ascii=False, allow_nan=False))

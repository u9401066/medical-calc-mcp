"""Read bounded synthetic oxygen windows through both the calculator and the MCP interface."""

import asyncio
import json
import logging
import sys
from typing import Any

from scripts.window_readback import windows
from src.domain.services.calculators.pulmonary_oxygen_mix import CONTENT, FIELDS, PulmonaryOxygenMixCalculator


async def read(raw: bytes, *, regional: bool = False) -> dict[str, Any]:
    if regional:
        from src.domain.services.calculators.regional_oxygen_mix import REGIONAL_FIELDS, RegionalOxygenMixCalculator

        regional_calc = RegionalOxygenMixCalculator()
        return {
            "calculator_id": regional_calc.tool_id,
            "formula_version": "regional-oxygen-mix-v1",
            "windows": await windows(raw, regional_calc, REGIONAL_FIELDS, CONTENT, "predicted_arterial_ml_dl"),
            "limits": "Immediate mixed outlet. Ideal reference-dependent admixture is distinct from bypass. No clinical inference.",
        }
    calculator = PulmonaryOxygenMixCalculator()
    return {
        "calculator_id": calculator.tool_id,
        "formula_version": "pulmonary-oxygen-mix-v1",
        "windows": await windows(raw, calculator, FIELDS, CONTENT, "predicted_arterial_ml_dl"),
        "limits": "Synchronized two-stream oxygen balance. No inference of mechanism or clinical validation.",
    }


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    print(json.dumps(asyncio.run(read(sys.stdin.buffer.read(8193), regional=sys.argv[1:] == ["--regional"])), ensure_ascii=False, allow_nan=False))

"""Read one synthetic recorded RASS via the existing in-process MCP calculate tool."""

import asyncio
import json
import logging
import sys
from typing import Any

from mcp import Client

from src.domain.services.calculators.rass import RassCalculator
from src.infrastructure.mcp.server import MedicalCalculatorServer


def _one_score(pairs: list[tuple[str, Any]]) -> dict[str, int]:
    if len(pairs) != 1 or pairs[0][0] != "rass_score" or type(pairs[0][1]) is not int:
        raise ValueError("Supply just one recorded integer RASS score.")
    return dict(pairs)


async def interpret(raw: bytes) -> dict[str, Any]:
    if len(raw) > 128:
        raise ValueError("Input too large.")
    params = json.loads(raw.decode("utf-8"), object_pairs_hook=_one_score)
    if not isinstance(params, dict):
        raise ValueError("Expected one RASS object.")
    async with Client(MedicalCalculatorServer().mcp) as client:
        response = await client.call_tool("calculate", {"tool_id": "rass", "params": params})
    data = response.structured_content
    if response.is_error or not data or data.get("success") is not True or data.get("tool_id") != "rass":
        raise ValueError("RASS calculation rejected.")
    details = data["component_scores"]
    if data["result"] != params["rass_score"] or details["basis"] != "recorded_rass":
        raise ValueError("Mismatched input or basis.")
    return {
        "calculator_id": data["tool_id"],
        "formula_version": RassCalculator().metadata.version,
        "input_units": {"rass_score": "ordinal"},
        "rounding": "none",
        "score": {key: details[key] for key in ("score", "category", "basis", "cam_icu_arousal_met")},
        "reference": [r["pmid"] for r in data["references"]] + ["CAM-ICU training manual 2016-08-31 pp. 6, 12"],
    }


if __name__ == "__main__":
    logging.getLogger(MedicalCalculatorServer.__module__).setLevel(logging.WARNING)
    try:
        print(json.dumps(asyncio.run(interpret(sys.stdin.buffer.read(129))), allow_nan=False, separators=(",", ":")))
    except (UnicodeError, ValueError):
        sys.exit("Expected a single recorded RASS integer from -5 through 4.")

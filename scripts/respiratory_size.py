"""Read a small synthetic size grid through the in-process MCP calculator."""

import asyncio
import json
import logging
import sys
from typing import Any

from mcp import Client

from src.domain.services.calculators.ideal_body_weight import IdealBodyWeightCalculator
from src.infrastructure.mcp.server import MedicalCalculatorServer

LIMIT = 8192
UNITS = {"height_cm": "cm", "sex": "equation stratum", "actual_weight_kg": "kg", "delivered_tidal_volume_ml": "mL"}
KEYS = ("predicted_body_weight_kg", "bmi_kg_per_m2", "delivered_tidal_volume_ml", "delivered_ml_per_kg_pbw")


def _row(items: list[tuple[str, Any]]) -> dict[str, Any]:
    row = dict(items)
    if len(row) != len(items) or not {"height_cm", "sex"} <= row.keys() <= UNITS.keys():
        raise ValueError("Duplicate, unknown or missing size field")
    return row


async def read_sizes(raw: bytes) -> dict[str, Any]:
    if len(raw) > LIMIT:
        raise ValueError("Oversized grid")
    rows = json.loads(raw.decode(), object_pairs_hook=_row)
    if not isinstance(rows, list) or not 1 <= len(rows) <= 24 or not all(isinstance(r, dict) for r in rows):
        raise ValueError("Expected 1 to 24 rows")
    calculator = IdealBodyWeightCalculator()
    summaries = []
    async with Client(MedicalCalculatorServer().mcp) as client:
        for row in rows:
            result = await client.call_tool("calculate", {"tool_id": calculator.tool_id, "params": row})
            reply = result.structured_content
            if result.is_error or not reply or reply.get("success") is not True or reply.get("tool_id") != calculator.tool_id:
                raise ValueError("Size calculation rejected")
            details = reply["component_scores"]
            if details["pbw_formula"] != "ARDSNet-2008-inch" or details["delivered_tidal_volume_ml"] != row.get("delivered_tidal_volume_ml"):
                raise ValueError("Mismatched measurement or formula")
            summaries.append({"input": row, **{key: details[key] for key in KEYS}})
    return {
        "calculator_id": calculator.tool_id,
        "formula_version": "ARDSNet-2008-inch",
        "input_units": UNITS,
        "rounding": "no intermediate rounding, kg display excluded",
        "score": summaries,
        "reference": ["https://www.ardsnet.org/files/ventilator_protocol_2008-07.pdf", "PMID:10793162"],
    }


if __name__ == "__main__":
    logging.getLogger(MedicalCalculatorServer.__module__).setLevel(logging.WARNING)
    try:
        print(json.dumps(asyncio.run(read_sizes(sys.stdin.buffer.read(LIMIT + 1))), allow_nan=False, separators=(",", ":")))
    except (ValueError, RecursionError):
        sys.exit("Expected an array of adult size inputs and optional observed patient-side VT in mL.")

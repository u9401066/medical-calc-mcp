"""Run paired steady calorimetry rows through the actual local MCP calculate tool."""

import asyncio
import json
import logging
import sys
from typing import Any

from mcp import Client

from src.domain.services.calculators.weir_calorimetry import FIELDS, WeirCalorimetryCalculator
from src.infrastructure.mcp.server import MedicalCalculatorServer


def row(items: list[tuple[str, Any]]) -> dict[str, Any]:
    data = dict(items)
    if len(data) != len(items) or set(data) != set(FIELDS):
        raise ValueError("Unknown, repeated, or missing calorimetry field")
    return data


async def read(raw: bytes) -> dict[str, Any]:
    if len(raw) > 8192:
        raise ValueError("Large calorimetry request")
    requests = json.loads(raw.decode(), object_pairs_hook=row)
    if not isinstance(requests, list) or not 1 <= len(requests) <= 24:
        raise ValueError("Expected 1 to 24 independent synthetic windows.")
    calculator = WeirCalorimetryCalculator()
    rates = []
    async with Client(MedicalCalculatorServer().mcp) as client:
        for item in requests:
            if not isinstance(item, dict):
                raise ValueError("Expected a calorimetry window.")
            expected = calculator.calculate(**item)
            packet = await client.call_tool("calculate", {"tool_id": calculator.tool_id, "params": item})
            reply = packet.structured_content
            if packet.is_error or not reply or reply.get("success") is not True or reply["tool_id"] != calculator.tool_id:
                raise ValueError("Rejected calorimetry window.")
            if reply["unit"] != "kcal/day" or reply["result"] != expected.value or reply["component_scores"] != expected.calculation_details:
                raise ValueError("MCP calorimetry lost units, precision or interval metadata.")
            rates.append({"kcal_day": reply["result"], **reply["component_scores"]})
    return {
        "calculator_id": calculator.tool_id,
        "formula_version": "nonprotein-Weir-1949",
        "windows": rates,
        "limits": "Paired measurements only. Neither tissue demand nor organ masses are identified.",
    }


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    print(json.dumps(asyncio.run(read(sys.stdin.buffer.read(8193))), ensure_ascii=False, allow_nan=False))

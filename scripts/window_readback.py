"""Check a short sequence of synthetic measurement windows against local MCP."""

import json
from typing import Any

from mcp import Client

from src.domain.services.base import BaseCalculator
from src.infrastructure.mcp.server import MedicalCalculatorServer


async def windows(raw: bytes, calculator: BaseCalculator, fields: list[str], unit: str, key: str) -> list[dict[str, Any]]:
    def row(items: list[tuple[str, Any]]) -> dict[str, Any]:
        data = dict(items)
        if len(data) != len(items) or set(data) != set(fields):
            raise ValueError("Unknown, repeated or missing measurement field.")
        return data

    if len(raw) > 8192:
        raise ValueError("Large measurement request.")
    requests = json.loads(raw.decode(), object_pairs_hook=row)
    if not isinstance(requests, list) or not 1 <= len(requests) <= 24:
        raise ValueError("Expected 1 to 24 synthetic windows.")
    records = []
    async with Client(MedicalCalculatorServer().mcp) as client:
        for item in requests:
            if not isinstance(item, dict):
                raise ValueError("Expected a measurement window.")
            expected = calculator.calculate(**item)
            packet = await client.call_tool("calculate", {"tool_id": calculator.tool_id, "params": item})
            reply = packet.structured_content
            if packet.is_error or not reply or reply.get("success") is not True or reply["tool_id"] != calculator.tool_id:
                raise ValueError("MCP rejected the measurement window.")
            if reply["unit"] != unit or reply["result"] != expected.value or reply["component_scores"] != expected.calculation_details:
                raise ValueError("MCP lost units, precision or interval metadata.")
            records.append({key: reply["result"], **reply["component_scores"]})
    return records

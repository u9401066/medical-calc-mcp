"""Local synthetic readback and bounded handoff through the actual MCP calculate tool."""

import argparse
import asyncio
import json
import logging
import sys
from typing import Any

from mcp import Client

from src.infrastructure.mcp.server import MedicalCalculatorServer

WINDOW = "cardiac_output_window"
TRACE = "cardiac_output_trace"


async def calculate(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(rows, list) or not 1 <= len(rows) <= 64:
        raise ValueError("Supply a JSON array with 1 to 64 calls.")
    outputs = []
    async with Client(MedicalCalculatorServer().mcp) as client:
        for row in rows:
            if not isinstance(row, dict) or set(row) != {"tool_id", "params"} or row["tool_id"] not in (WINDOW, TRACE):
                raise ValueError("Only cardiac output calls with tool_id and params are allowed.")
            response = await client.call_tool("calculate", row)
            data = response.structured_content
            if response.is_error or not data or not data.get("success"):
                raise ValueError(f"Rejected input at call {len(outputs) + 1}.")
            outputs.append({key: data[key] for key in ("tool_id", "result", "unit", "component_scores")})
    return outputs


def main() -> None:
    logging.getLogger(MedicalCalculatorServer.__module__).setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stdin", action="store_true", help="Read bounded JSON calls on stdin and emit compact results.")
    options = parser.parse_args()
    if options.stdin:
        raw = sys.stdin.buffer.read(1_048_577)
        if len(raw) > 1_048_576:
            raise ValueError("Input exceeds 1 MiB.")
        rows = json.loads(raw)
        answer = asyncio.run(calculate(rows))
        print(json.dumps(answer, allow_nan=False, separators=(",", ":")))
        return
    bins = dict(interval_seconds=[0.5, 1.0], volume_ml=[30, 90], interval_kind="complete_rr", volume_kind="net")
    trace = dict(time_seconds=[0, 1], flow_ml_per_second=[100, -100], start_seconds=0, end_seconds=1)
    calls = [dict(tool_id=WINDOW, params=bins)] + [dict(tool_id=TRACE, params=trace | {"volume_kind": kind}) for kind in ("net", "forward")]
    beats, net, forward = asyncio.run(calculate(calls))
    b = beats["component_scores"]
    t = net["component_scores"]
    print("MedicalCalc    /    MCP calculate    /    synthetic inputs")
    print(f"\n{WINDOW}    R-R [0.5, 1] s    volumes [30, 90] mL")
    print(f"{b['interval_count']} beats in {b['duration_seconds']} s    {b['heart_rate_per_min']:g} /min    {b['mean_stroke_ml']:g} mL/beat")
    print(f"Mean net output      {beats['result']:.2f} {beats['unit']}")
    print(f"\n{TRACE}    linear flow +100 to -100 mL/s in 1 s")
    print(f"Forward {t['forward_ml']:g} mL    Reverse {t['reverse_ml']:g} mL    Net {t['net_ml']:g} mL")
    print(f"Mean net output      {net['result']:.2f} {net['unit']}")
    print(f"Mean forward output  {forward['result']:.2f} {forward['unit']}")
    print("\nFlow must be supplied independently. No perfusion diagnosis.")


if __name__ == "__main__":
    main()

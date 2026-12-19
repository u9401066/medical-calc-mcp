"""Reproduce the synthetic first-day Phoenix MCP walkthrough, without a network service."""

import asyncio
import logging
from typing import Any

from mcp import Client

from src.infrastructure.mcp.server import MedicalCalculatorServer


async def main() -> None:
    logging.getLogger(MedicalCalculatorServer.__module__).setLevel(logging.WARNING)
    first = {"hour": 1, "gcs": 11, "glucose_mg_dl": 49, "anc_per_ul": 499, "creatinine_mg_dl": 0.6, "total_bilirubin_mg_dl": 4}
    second = {"hour": 2, "spo2_percent": 90, "fio2_fraction": 0.36, "respiratory_support": "non_invasive", "lactate_mmol_l": 5}
    context = {"age_months": 36, "birth_hospitalization": False, "postconceptional_age_at_least_37_weeks": True, "suspected_infection": True}
    print("MedicalCalc | MCP calculate / phoenix_sepsis | synthetic encounter")
    print("36 months, postconceptional age >=37 weeks, readmission with suspected infection")
    print("1 h   GCS 11, glucose 49 mg/dL, ANC 499/uL, creatinine 0.6 mg/dL, bilirubin 4 mg/dL")
    print("2 h   NIV, SpO2 90%, FiO2 0.36, lactate 5 mmol/L")
    print()
    async with Client(MedicalCalculatorServer().mcp) as client:

        async def score(**params: Any) -> dict[str, Any]:
            response = await client.call_tool("calculate", {"tool_id": "phoenix_sepsis", "params": {**context, **params}})
            data = response.structured_content
            if not isinstance(data, dict):
                raise RuntimeError("Missing MCP result.")
            return data

        for label, rows, suspected, expected in [
            ("1 h", [first], True, (0, 4, False, False)),
            ("1-2 h", [first, second], True, (2, 6, True, True)),
            ("1-2 h, infection not suspected", [first, second], False, (2, 6, None, None)),
        ]:
            payload = await score(observations=rows, suspected_infection=suspected)
            details = payload["component_scores"]
            observed = (payload["result"], details["phoenix8_score"], details["sepsis_criteria_met"], details["septic_shock_criteria_met"])
            if observed != expected:
                raise RuntimeError(f"Unexpected MCP result in {label}.")
            core, extended, sepsis, shock = observed
            flags = "criteria not assessed" if sepsis is None else f"sepsis met={sepsis}, shock met={shock}"
            print(f"{label:<32} Phoenix {core:>2}/13    Phoenix-8 {extended:>2}/17    {flags}")
        blocked = await score(observations=[first], birth_hospitalization=True)
        if blocked["success"] or not blocked["error"]:
            raise RuntimeError("Birth hospitalization must be rejected.")
        print("Birth hospitalization            rejected")
        print()
        print("Only the four core systems determine criteria. Missing values cannot exclude disease.")


if __name__ == "__main__":
    asyncio.run(main())

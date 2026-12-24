"""Regional Fick oxygen balance for matched steady blood flow and content measurements."""

import math
from decimal import Decimal
from typing import Any, Literal

from ...entities.score_result import ScoreResult
from ...entities.tool_metadata import ToolMetadata
from ...value_objects.interpretation import Interpretation
from ...value_objects.reference import Reference
from ...value_objects.tool_keys import ClinicalContext, HighLevelKey, LowLevelKey, Specialty
from ...value_objects.units import Unit
from ..base import BaseCalculator

BASIS = "matched_regional_steady_state"
FIELDS = ["flow_l_min", "arterial_ml_dl", "venous_ml_dl", "basis"]
MEASUREMENTS = {
    "flow_l_min": (1e-6, "L/min", "Total adult regional blood flow over the same steady interval. Exclude velocities or mass-indexed flows."),
    "arterial_ml_dl": (1e-6, "mL STPD/dL", "Arterial blood oxygen content entering the region, including bound and dissolved oxygen."),
    "venous_ml_dl": (0, "mL STPD/dL", "Matched outflow blood oxygen content from that region, including bound and dissolved oxygen."),
}


def oxygen_flux(flow_l_min: Decimal, content_ml_dl: Decimal) -> Decimal:
    """mL oxygen per minute from L blood per minute and mL oxygen per dL blood."""
    return flow_l_min * 10 * content_ml_dl


class RegionalFickOxygenCalculator(BaseCalculator):
    """Fick uptake with a positive inflow and an identified, co-sampled venous drainage bed."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            low_level=LowLevelKey(
                tool_id="regional_fick_oxygen",
                name="Regional Fick oxygen uptake and extraction",
                purpose="Calculate regional oxygen uptake from matched arterial and venous oxygen contents and steady regional flow.",
                input_params=list(FIELDS),
                output_type="Oxygen uptake (mL STPD/min), delivery, venous return and extraction fraction",
            ),
            high_level=HighLevelKey(
                specialties=(Specialty.CRITICAL_CARE, Specialty.ANESTHESIOLOGY, Specialty.NEUROLOGY),
                clinical_contexts=(ClinicalContext.PHYSIOLOGIC, ClinicalContext.MONITORING),
                conditions=("Steady regional oxygen exchange",),
                clinical_questions=("How much oxygen is removed from blood across this measured vascular bed in steady state?",),
                keywords=("Fick", "regional oxygen", "CMRO2", "VO2", "DO2", "OEF", "腦攝氧", "氧萃取率"),
            ),
            references=(
                Reference(
                    citation="Koep JL, Duffy JS, Carr JMJR, et al. Preferential lactate metabolism in the human brain during exogenous and endogenous hyperlactataemia. J Physiol. 2025;603:6783–6800. Equations 6, 10 and 14.",
                    doi="10.1113/JP289216",
                    pmid="41037311",
                    pmcid="PMC12645547",
                    year=2025,
                    level_of_evidence="Human physiology methods",
                ),
            ),
            validation_status="needs_review",
        )

    def get_input_schema(self) -> dict[str, Any]:
        properties: dict[str, Any] = {
            name: dict(type="number", minimum=low, maximum=50, unit=unit, description=description, required=True)
            for name, (low, unit, description) in MEASUREMENTS.items()
        }
        properties["basis"] = dict(
            type="string",
            required=True,
            enum=[BASIS],
            description="Confirm matched inflow, outflow and flow in the same steady bed and interval. No storage change, shunt contamination or proxy substitution.",
        )
        return {**super().get_input_schema(), "properties": properties, "additionalProperties": False}

    def calculate(self, flow_l_min: float, arterial_ml_dl: float, venous_ml_dl: float, basis: Literal["matched_regional_steady_state"]) -> ScoreResult:
        """Compute oxygen removed from flowing blood. No inference about unmet metabolic need."""
        if basis != BASIS:
            raise ValueError("Require the same steady vascular bed, synchronized blood contents and measured regional flow.")
        raw = dict(flow_l_min=flow_l_min, arterial_ml_dl=arterial_ml_dl, venous_ml_dl=venous_ml_dl)
        for field, value in raw.items():
            low, unit, _ = MEASUREMENTS[field]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= 50 or not math.isfinite(value):
                raise ValueError(f"{field} must be finite and in [{low}, 50] {unit}.")
        if venous_ml_dl > arterial_ml_dl:
            raise ValueError("Venous content exceeds arterial content. Check the bed, interval and measurement uncertainty.")
        flow, arterial, venous = (Decimal(str(x)) for x in (flow_l_min, arterial_ml_dl, venous_ml_dl))
        difference = arterial - venous
        return ScoreResult(
            tool_id=self.tool_id,
            tool_name=self.name,
            value=float(oxygen_flux(flow, difference)),
            unit=Unit.ML_STPD_MIN,
            raw_inputs={**raw, "basis": basis},
            formula_used="10 × flow_l_min × (arterial_ml_dl − venous_ml_dl)",
            calculation_details={
                "delivery_ml_min": float(oxygen_flux(flow, arterial)),
                "venous_return_ml_min": float(oxygen_flux(flow, venous)),
                "av_difference_ml_dl": float(difference),
                "extraction_fraction": float(difference / arterial),
            },
            interpretation=Interpretation(
                summary="Net regional oxygen uptake from paired blood contents under steady flow.",
                detail="Delivery and returning oxygen are in mL STPD/min. Extraction is a fraction of delivery, on a 0 to 1 scale.",
                warnings=(
                    "A shared window and representative drainage must be confirmed independently. Do not substitute pressure, saturation, NIRS or mixed systemic venous samples.",
                    "This does not measure demand, extraction capacity, oxygen debt or tissue injury. Storage changes invalidate the steady-state interpretation.",
                ),
            ),
            references=list(self.references),
        )

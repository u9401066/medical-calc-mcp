"""Signed hydraulic power from synchronized piecewise-constant pressure differences and flow."""

import math
import sys
from fractions import Fraction
from typing import Any, Literal

from ...entities.score_result import ScoreResult
from ...entities.tool_metadata import ToolMetadata
from ...value_objects.interpretation import Interpretation
from ...value_objects.reference import Reference
from ...value_objects.tool_keys import ClinicalContext, HighLevelKey, LowLevelKey, Specialty
from ...value_objects.units import Unit
from ..base import BaseCalculator

BASIS = "synchronized_same_site_piecewise_constant"
FIELDS = ["pressure_edges_s", "flow_edges_s", "delta_pressure_mmhg", "flow_l_min", "basis"]
MAX_BINS = 4096
# Conventional mmHg, then L/min to m³/s. Use the same multiplier for all terms.
W_PER_MMHG_L_MIN = Fraction("133.322387415") / 60000


def _series(values: list[float], name: str, *, edges: bool = False) -> list[Fraction]:
    count = int(edges)
    if not isinstance(values, list) or not 1 + count <= len(values) <= MAX_BINS + count:
        raise ValueError(f"{name} must describe 1 to {MAX_BINS} intervals.")
    result: list[Fraction] = []
    for value in values:
        if type(value) not in (int, float) or not -sys.float_info.max <= value <= sys.float_info.max or float(value) != value:
            raise ValueError(f"{name} requires finite numeric entries. Do not fill missing measurements.")
        result.append(Fraction(str(value)))
    return result


def _number(x: Fraction) -> float:
    try:
        f = float(x)
    except OverflowError as exc:
        raise ValueError("Hydraulic window exceeds numeric range.") from exc
    if not math.isfinite(f) or (x != 0 and abs(f) < sys.float_info.min):
        raise ValueError("Hydraulic window exceeds numeric range.")
    return f


class HydraulicPowerWindowCalculator(BaseCalculator):
    """Pressure work only. The caller verifies synchronization, calibration and sign convention."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            low_level=LowLevelKey(
                tool_id="hydraulic_power_window",
                name="Mean hydraulic power over a synchronized window",
                purpose="Compute signed pressure work and the covariance missed by multiplying mean pressure difference and mean flow.",
                input_params=list(FIELDS),
                output_type="Mean hydraulic power (W), product of means (W), covariance contribution (W), net energy (J)",
            ),
            high_level=HighLevelKey(
                specialties=(Specialty.CARDIOLOGY, Specialty.ANESTHESIOLOGY, Specialty.CRITICAL_CARE),
                clinical_contexts=(ClinicalContext.PHYSIOLOGIC, ClinicalContext.HEMODYNAMIC_MONITORING),
                conditions=("Synchronized pressure and volumetric flow recordings",),
                clinical_questions=("How much pressure work crosses this plane during the observed interval?",),
                keywords=("hydraulic power", "pressure work", "pressure-flow covariance", "水力功率", "壓差", "流量"),
            ),
            references=(
                Reference(
                    citation="Yttervoll I, Østvik A, Aadahl P, Mo R, Grenne B, Kirkeby-Garstad I. Non-invasive cardiac power measurements in decompensated heart failure in elderly adults: A prospective proof-of-concept study. Physiol Rep. 2026;14(6):e70795. Table 1.",
                    doi="10.14814/phy2.70795",
                    pmid="41866824",
                    pmcid="PMC13097327",
                    year=2026,
                    level_of_evidence="Methods reference for time-averaged pressure-flow products",
                ),
            ),
            validation_status="needs_review",
        )

    def get_input_schema(self) -> dict[str, Any]:
        series = dict(type="array", minItems=1, maxItems=MAX_BINS, required=True, items={"type": "number"})
        edges = dict(series, minItems=2, maxItems=MAX_BINS + 1, unit="s")
        return {
            **super().get_input_schema(),
            "additionalProperties": False,
            "properties": {
                "pressure_edges_s": dict(edges, description="All pressure bin boundaries in seconds, strictly increasing. No gaps."),
                "flow_edges_s": dict(edges, description="All synchronized flow boundaries. Must exactly match the pressure clock."),
                "delta_pressure_mmhg": dict(
                    series, unit="mmHg", description="Signed pressure after subtraction of the downstream reference, constant within each bin."
                ),
                "flow_l_min": dict(
                    series, unit="L/min", description="Signed volumetric flow at the same plane, constant within each bin. Reverse flow is negative."
                ),
                "basis": dict(
                    type="string", enum=[BASIS], required=True, description="Confirm common plane, reference, clock and piecewise-constant paired measurements."
                ),
            },
        }

    def calculate(
        self,
        pressure_edges_s: list[float],
        flow_edges_s: list[float],
        delta_pressure_mmhg: list[float],
        flow_l_min: list[float],
        basis: Literal["synchronized_same_site_piecewise_constant"],
    ) -> ScoreResult:
        """Use exact rational arithmetic on the decimal representation of each supplied number."""
        if basis != BASIS:
            raise ValueError("Confirm synchronized, co-located, piecewise-constant measurements.")
        t = _series(pressure_edges_s, "pressure_edges_s", edges=True)
        if t != _series(flow_edges_s, "flow_edges_s", edges=True):
            raise ValueError("Pressure and flow must have identical time boundaries.")
        p = _series(delta_pressure_mmhg, "delta_pressure_mmhg")
        q = _series(flow_l_min, "flow_l_min")
        dt = [end - start for start, end in zip(t[:-1], t[1:], strict=True)]
        if len(dt) != len(p) or len(dt) != len(q) or min(dt) <= 0:
            raise ValueError("Require one pressure and one flow per strictly increasing interval.")

        duration = t[-1] - t[0]
        mean_p = sum((v * d for v, d in zip(p, dt, strict=True)), Fraction()) / duration
        mean_q = sum((v * d for v, d in zip(q, dt, strict=True)), Fraction()) / duration
        energy = W_PER_MMHG_L_MIN * sum((a * b * d for a, b, d in zip(p, q, dt, strict=True)), Fraction())
        power = energy / duration
        product = mean_p * mean_q * W_PER_MMHG_L_MIN
        return ScoreResult(
            tool_id=self.tool_id,
            tool_name=self.name,
            value=_number(power),
            unit=Unit.WATT,
            raw_inputs=dict(
                pressure_edges_s=pressure_edges_s, flow_edges_s=flow_edges_s, delta_pressure_mmhg=delta_pressure_mmhg, flow_l_min=flow_l_min, basis=basis
            ),
            formula_used="(133.322387415 / 60000) × sum(ΔP × Q × Δt) / sum(Δt)",
            calculation_details=dict(
                product_of_means_w=_number(product),
                covariance_w=_number(power - product),
                energy_j=_number(energy),
                mean_delta_pressure_mmhg=_number(mean_p),
                mean_flow_l_min=_number(mean_q),
                duration_seconds=_number(duration),
                interval_count=len(dt),
            ),
            interpretation=Interpretation(
                summary="Signed mean hydraulic power over the supplied interval.",
                detail="Pressure work only. The covariance contribution can have either sign. Flow reversal is retained.",
                warnings=(
                    "Verify alignment, site and pressure reference independently. Do not infer within-bin variation from averages.",
                    "No clinical cardiac power output score, perfusion inference or treatment guidance.",
                ),
            ),
            references=list(self.references),
        )

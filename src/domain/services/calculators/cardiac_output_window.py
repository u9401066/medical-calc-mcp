"""Time-averaged flow at one ventricular outflow plane, from supplied interval integrals."""

import math
import sys
from typing import Any, Literal

from ...entities.score_result import ScoreResult
from ...entities.tool_metadata import ToolMetadata
from ...value_objects.interpretation import Interpretation
from ...value_objects.reference import Reference
from ...value_objects.tool_keys import ClinicalContext, HighLevelKey, LowLevelKey, Specialty
from ...value_objects.units import Unit
from ..base import BaseCalculator

MAX_INTERVALS = 4096  # Bounded transport, not a clinical observation duration.
IntervalKind = Literal["complete_rr", "time_bins"]
VolumeKind = Literal["net", "forward"]


def _checked(value: float, field: str, *, nonzero: bool = False) -> float:
    """Keep true zeroes, but fail on overflow, subnormal results or known underflow."""
    if not math.isfinite(value) or 0 < abs(value) < sys.float_info.min or (nonzero and value == 0):
        raise ValueError(f"{field} outside usable floating-point range.")
    return value


def _numbers(values: list[float], field: str) -> None:
    if not isinstance(values, list) or not 1 <= len(values) <= MAX_INTERVALS:
        raise ValueError(f"{field} requires 1–{MAX_INTERVALS} numeric entries.")
    try:
        for v in values:
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise ValueError(f"{field} requires finite numbers. Never replace missing data with zero.")
            if _checked(float(v), field) != v:
                raise ValueError(f"{field} contains an integer that loses precision during conversion.")
    except OverflowError as exc:
        raise ValueError(f"{field} exceeds numeric range.") from exc


def _sum(values: list[float]) -> float:
    try:
        return _checked(math.fsum(values), "Integrated volume or time")
    except OverflowError as exc:
        raise ValueError("Integrated volume or time exceeds numeric range.") from exc


def _flow(volume: float, duration: float) -> float:
    return _checked((volume / duration) * 0.06, "Mean flow", nonzero=volume != 0)


def _volume_schema() -> dict[str, Any]:
    return {
        "type": "string",
        "required": True,
        "enum": ["net", "forward"],
        "description": "net counts reverse flow negatively. forward integrates the positive part of flow only.",
    }


def _metadata(low_level: LowLevelKey) -> ToolMetadata:
    return ToolMetadata(
        low_level=low_level,
        high_level=HighLevelKey(
            specialties=(Specialty.CARDIOLOGY, Specialty.ANESTHESIOLOGY, Specialty.CRITICAL_CARE),
            clinical_contexts=(ClinicalContext.PHYSIOLOGIC, ClinicalContext.HEMODYNAMIC_MONITORING),
            conditions=("Atrial fibrillation", "Irregular ventricular rhythm"),
            clinical_questions=("What mean cardiac output corresponds to these measured interval volumes and durations?",),
            keywords=("CO", "stroke volume", "cardiac output", "RR", "atrial fibrillation", "心輸出量", "心房顫動"),
        ),
        references=(
            Reference(
                citation="King J, Lowery DR. Physiology, Cardiac Output. In: StatPearls. StatPearls Publishing. Updated 2023.", pmid="29262215", year=2023
            ),
            Reference(
                citation="Clark DM, Plumb VJ, Epstein AE, Kay GN. Hemodynamic effects of an irregular sequence of ventricular cycle lengths during atrial fibrillation. J Am Coll Cardiol. 1997;30(4):1039-1045.",
                doi="10.1016/S0735-1097(97)00254-4",
                pmid="9316536",
                year=1997,
            ),
        ),
        validation_status="needs_review",
    )


class CardiacOutputWindowCalculator(BaseCalculator):
    """For consecutive intervals with independently supplied volumes at a common plane."""

    @property
    def metadata(self) -> ToolMetadata:
        return _metadata(
            LowLevelKey(
                tool_id="cardiac_output_window",
                name="Time-averaged cardiac output",
                purpose="Divide total measured outflow volume by matched elapsed time, including irregular beats.",
                input_params=["interval_seconds", "volume_ml", "interval_kind", "volume_kind"],
                output_type="Window mean outflow in L/min with volume convention and duration",
            )
        )

    def get_input_schema(self) -> dict[str, Any]:
        series = {"type": "array", "minItems": 1, "maxItems": MAX_INTERVALS, "required": True}
        return {
            **super().get_input_schema(),
            "additionalProperties": False,
            "properties": {
                "interval_seconds": {
                    **series,
                    "items": {"type": "number", "exclusiveMinimum": 0},
                    "unit": "s",
                    "description": "Successive, contiguous positive durations in seconds. Include all intervals.",
                },
                "volume_ml": {
                    **series,
                    "items": {"type": "number"},
                    "unit": "mL",
                    "description": "One integrated volume per matching interval at the same outflow plane. Preserve measured zeroes.",
                },
                "interval_kind": {
                    "type": "string",
                    "required": True,
                    "enum": ["complete_rr", "time_bins"],
                    "description": "complete_rr requires one complete R-to-R interval per entry. Use time_bins for clipped windows.",
                },
                "volume_kind": _volume_schema(),
            },
        }

    def calculate(self, interval_seconds: list[float], volume_ml: list[float], interval_kind: IntervalKind, volume_kind: VolumeKind) -> ScoreResult:
        """Volume is already integrated, including partial bins at a window edge."""
        if interval_kind not in ("complete_rr", "time_bins") or volume_kind not in ("net", "forward"):
            raise ValueError("Choose complete_rr or time_bins and specify net or forward volumes.")
        _numbers(interval_seconds, "interval_seconds")
        _numbers(volume_ml, "volume_ml")
        duration = _sum(interval_seconds)
        volume = _sum(volume_ml)
        if len(interval_seconds) != len(volume_ml):
            raise ValueError("Provide one integrated volume per interval.")
        if any(t <= 0 for t in interval_seconds):
            raise ValueError("All interval_seconds must be positive.")
        if volume_kind == "forward" and any(v < 0 for v in volume_ml):
            raise ValueError("Forward volume_ml cannot be negative.")
        count = len(interval_seconds)
        flow = _flow(volume, duration)
        details: dict[str, Any] = {
            "interval_kind": interval_kind,
            "volume_kind": volume_kind,
            "interval_count": count,
            "duration_seconds": duration,
            "total_volume_ml": volume,
        }
        if interval_kind == "complete_rr":
            rate = _checked(60 * count / duration, "Heart rate", nonzero=True)
            stroke = _checked(volume / count, "Mean stroke volume", nonzero=volume != 0)
            details.update(heart_rate_per_min=rate, mean_stroke_ml=stroke)
        return ScoreResult(
            tool_id=self.tool_id,
            tool_name=self.name,
            value=flow,
            unit=Unit.L_MIN,
            formula_used="(60 / 1000) * sum(volume_ml) / sum(interval_seconds)",
            raw_inputs=dict(interval_seconds=interval_seconds, volume_ml=volume_ml, interval_kind=interval_kind, volume_kind=volume_kind),
            calculation_details=details,
            interpretation=Interpretation(
                summary=f"Time-averaged {volume_kind} outflow over the supplied window. Timing alone cannot establish stroke volume or tissue perfusion.",
                detail="All integrals must use the same outflow plane, time boundaries and flow convention. Forward flow excludes reversal.",
                warnings=("Continuity and measurement quality require independent verification.",),
            ),
            references=list(self.references),
        )


def _interpolate(q0: float, q1: float, fraction: float) -> float:
    # A real zero crossing is valid. Detect underflow before the two terms can cancel.
    first = _checked(q0 * (1 - fraction), "Interpolated flow", nonzero=q0 != 0 and fraction < 1)
    second = _checked(q1 * fraction, "Interpolated flow", nonzero=q1 != 0 and fraction > 0)
    return _checked(first + second, "Interpolated flow")


def _areas(left: float, right: float, width: float) -> tuple[float, float]:
    """Magnitudes of the positive and negative pieces of one linear segment."""
    if (left < 0 < right) or (right < 0 < left):
        # Splitting at the zero is essential. Clipping negative endpoint
        # samples before the trapezoid integrates a different curve.
        pos, neg = max(left, right), -min(left, right)
        span = _sum([pos, neg])
        return (pos / span * width) * (pos / 2), (neg / span * width) * (neg / 2)
    area = (left / 2 + right / 2) * width
    return max(area, 0.0), max(-area, 0.0)


class CardiacOutputTraceCalculator(BaseCalculator):
    """Integrate a calibrated signed flow, clipping the first and last segments."""

    @property
    def metadata(self) -> ToolMetadata:
        return _metadata(
            LowLevelKey(
                tool_id="cardiac_output_trace",
                name="Cardiac output from sampled flow",
                purpose="Integrate signed, calibrated ventricular outflow over an explicit time window by linear interpolation.",
                input_params=["time_seconds", "flow_ml_per_second", "start_seconds", "end_seconds", "volume_kind"],
                output_type="Window mean outflow in L/min with forward, reverse and net volumes in mL",
            )
        )

    def get_input_schema(self) -> dict[str, Any]:
        series = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": MAX_INTERVALS, "required": True}
        edge = {"type": "number", "required": True, "unit": "s"}
        return {
            **super().get_input_schema(),
            "additionalProperties": False,
            "properties": {
                "time_seconds": {**series, "unit": "s", "description": "Strictly increasing sample times in seconds. Verify there are no missing segments."},
                "flow_ml_per_second": {
                    **series,
                    "unit": "mL/s",
                    "description": "Signed calibrated ventricular outflow, one per sample. Pressure, PPG and velocity alone are insufficient.",
                },
                "start_seconds": {**edge, "description": "Window start within the measured trace."},
                "end_seconds": {**edge, "description": "Window end within the trace, strictly after start."},
                "volume_kind": _volume_schema(),
            },
        }

    def calculate(
        self, time_seconds: list[float], flow_ml_per_second: list[float], start_seconds: float, end_seconds: float, volume_kind: VolumeKind
    ) -> ScoreResult:
        if volume_kind not in ("net", "forward"):
            raise ValueError("Specify net or forward flow.")
        _numbers(time_seconds, "time_seconds")
        _numbers(flow_ml_per_second, "flow_ml_per_second")
        _numbers([start_seconds, end_seconds], "Window endpoints")
        if len(time_seconds) < 2 or len(time_seconds) != len(flow_ml_per_second):
            raise ValueError("Provide matching times and flow rates with at least two samples.")
        if not (time_seconds[0] <= start_seconds < end_seconds <= time_seconds[-1]):
            raise ValueError("Window must have a finite positive duration within the sampled trace.")
        duration = _checked(float(end_seconds) - float(start_seconds), "Window duration", nonzero=True)
        positive: list[float] = []
        negative: list[float] = []
        for i in range(1, len(time_seconds)):
            t0, t1 = time_seconds[i - 1 : i + 1]
            if t1 <= t0:
                raise ValueError("Time must increase strictly with finite spacing.")
            spacing = _checked(float(t1) - float(t0), "Sample spacing", nonzero=True)
            start, end = max(t0, start_seconds), min(t1, end_seconds)
            if end <= start:
                continue
            q0, q1 = flow_ml_per_second[i - 1 : i + 1]
            a, b = (start - t0) / spacing, (end - t0) / spacing
            if not 0 <= a < b <= 1 or (a == 0 and start != t0) or (b == 1 and end != t1):
                raise ValueError("Clipped time boundaries lose precision within a sample interval.")
            left, right = _interpolate(q0, q1, a), _interpolate(q0, q1, b)
            fwd, rev = _areas(left, right, end - start)
            # A positive-width linear segment has positive area on each side it visits.
            positive.append(_checked(fwd, "Forward volume", nonzero=max(left, right) > 0))
            negative.append(_checked(rev, "Reverse volume", nonzero=min(left, right) < 0))
        forward, reverse = _sum(positive), _sum(negative)
        net = _sum(positive + [-v for v in negative])
        volume = forward if volume_kind == "forward" else net
        return ScoreResult(
            tool_id=self.tool_id,
            tool_name=self.name,
            value=_flow(volume, duration),
            unit=Unit.L_MIN,
            formula_used="0.06 * integral(Q or max(Q,0)) / duration",
            raw_inputs=dict(
                time_seconds=time_seconds, flow_ml_per_second=flow_ml_per_second, start_seconds=start_seconds, end_seconds=end_seconds, volume_kind=volume_kind
            ),
            calculation_details={
                "interval_kind": "piecewise_linear",
                "volume_kind": volume_kind,
                "start_seconds": start_seconds,
                "end_seconds": end_seconds,
                "duration_seconds": duration,
                "segments_used": len(positive),
                "forward_ml": forward,
                "reverse_ml": reverse,
                "net_ml": net,
                "total_volume_ml": volume,
            },
            interpretation=Interpretation(
                summary=f"Time-averaged {volume_kind} flow under linear interpolation. Verify flow calibration, sampling gaps and measurement plane.",
                detail="Reverse volume is a nonnegative magnitude. Net volume subtracts it from forward volume. No beat timing is inferred.",
            ),
            references=list(self.references),
        )

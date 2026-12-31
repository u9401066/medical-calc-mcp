"""Weight-normalized urine collection over one observed interval, without staging."""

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

FIELDS = ["start_ml", "end_ml", "emptied_ml", "window_seconds", "weight_kg", "basis"]
BASIS = "complete_uncontaminated_collection"
LIMITS = [(0, 100000)] * 3 + [(1, 604800), (20, 500)]


class TimedUrineOutputCalculator(BaseCalculator):
    """Normalize a timed collection at the bag. This result cannot identify production or anuria."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            low_level=LowLevelKey(
                tool_id="timed_urine_output",
                name="Timed urine collection per body weight",
                purpose="Normalize a complete urine collection for its actual measurement interval and explicitly supplied adult body weight.",
                input_params=list(FIELDS),
                output_type="Collected rate (mL/kg/h), volume and elapsed seconds",
            ),
            high_level=HighLevelKey(
                specialties=(Specialty.NEPHROLOGY, Specialty.CRITICAL_CARE, Specialty.ANESTHESIOLOGY),
                clinical_contexts=(ClinicalContext.PHYSIOLOGIC, ClinicalContext.MONITORING),
                conditions=("Timed urine collection",),
                clinical_questions=("How much urine reached the collection bag per kilogram per hour during this interval?",),
                keywords=("urine volume", "bag", "timed collection", "mL/kg/hour", "每公斤每小時尿量", "尿袋"),
            ),
            references=(
                Reference(
                    citation="KDIGO Acute Kidney Injury Work Group. KDIGO Clinical Practice Guideline for Acute Kidney Injury. Kidney Int Suppl. 2012;2(1):1–138. Table 2, units and duration.",
                    url="https://kdigo.org/wp-content/uploads/2016/10/KDIGO-2012-AKI-Guideline-English.pdf",
                    year=2012,
                    level_of_evidence="Clinical guideline",
                ),
                Reference(
                    citation="Kellum JA, Lameire N; KDIGO AKI Guideline Work Group. Diagnosis, evaluation, and management of acute kidney injury: a KDIGO summary (Part 1). Crit Care. 2013;17(1):204.",
                    doi="10.1186/cc11454",
                    pmid="23394211",
                    year=2013,
                ),
            ),
            validation_status="needs_review",
        )

    def get_input_schema(self) -> dict[str, Any]:
        properties = {}
        labels = [
            ("mL", "Volume in the bag at the beginning of the window."),
            ("mL", "Volume in the bag at the end, after recorded removals."),
            ("mL", "Total urine removed from the bag between the readings. Enter 0 only if none was removed."),
            ("s", "Elapsed seconds between bag readings. Exclude report latency."),
            ("kg", "Documented adult reference weight used for this normalization."),
        ]
        for key, (low, high), (unit, description) in zip(FIELDS[:-1], LIMITS, labels, strict=True):
            properties[key] = dict(type="number", minimum=low, maximum=high, unit=unit, required=True, description=description)
        properties["basis"] = dict(
            type="string",
            required=True,
            enum=[BASIS],
            description="Complete collection at the bag with all emptying recorded. Exclude leakage, irrigation and unmeasured additions.",
        )
        return {**super().get_input_schema(), "additionalProperties": False, "properties": properties}

    def calculate(
        self, start_ml: float, end_ml: float, emptied_ml: float, window_seconds: float, weight_kg: float, basis: Literal["complete_uncontaminated_collection"]
    ) -> ScoreResult:
        """Use the observation clock and preserve zero as a measured volume."""
        if basis != BASIS:
            raise ValueError("Confirm a complete collection, all removals and no other fluids.")
        numbers = (start_ml, end_ml, emptied_ml, window_seconds, weight_kg)
        for key, (low, high), x in zip(FIELDS[:-1], LIMITS, numbers, strict=True):
            if isinstance(x, bool) or not isinstance(x, (int, float)) or not low <= x <= high or not math.isfinite(x):
                raise ValueError(f"{key} must be finite and in [{low}, {high}] in the stated units.")
        start, end, removed, seconds, kg = map(lambda x: Decimal(str(x)), numbers)
        # Subtract similar readings before adding removals to avoid swallowing a small volume.
        collected = end - start + removed
        if collected < 0:
            raise ValueError("Recorded emptying does not account for the fall in bag volume.")
        per_hour = collected * 3600 / seconds
        return ScoreResult(
            tool_id=self.tool_id,
            tool_name=self.name,
            value=float(per_hour / kg),
            unit=Unit.ML_KG_H,
            formula_used="(end_ml − start_ml + emptied_ml) × 3600 / (window_seconds × weight_kg)",
            raw_inputs=dict(zip(FIELDS, (*numbers, basis), strict=True)),
            calculation_details={
                "collected_ml": float(collected),
                "window_seconds": window_seconds,
                "weight_kg": weight_kg,
                "collected_ml_hour": float(per_hour),
            },
            interpretation=Interpretation(
                summary="Average rate reaching the collection bag over the recorded window.",
                detail="The hourly unit normalizes elapsed time. It does not establish an hour of observation.",
                warnings=(
                    "Drainage delay or retained urine may separate collection from renal excretion. A dry bag alone does not establish anuria.",
                    "Do not infer filtration, sustained oliguria or an AKI stage from this average. Check patency, the clinical timeline and the weight basis separately.",
                ),
            ),
            references=list(self.references),
        )

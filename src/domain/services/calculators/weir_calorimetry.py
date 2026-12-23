"""Nonprotein Weir arithmetic from paired mean gas exchange at STPD."""

import math
from typing import Any, Literal

from ...entities.score_result import ScoreResult
from ...entities.tool_metadata import ToolMetadata
from ...value_objects.interpretation import Interpretation
from ...value_objects.reference import Reference
from ...value_objects.tool_keys import ClinicalContext, HighLevelKey, LowLevelKey, Specialty
from ...value_objects.units import Unit
from ..base import BaseCalculator

FIELDS = ["vo2_ml_stpd_min", "vco2_ml_stpd_min", "window_seconds", "basis"]
BASIS = "same_steady_window"


class WeirCalorimetryCalculator(BaseCalculator):
    """Estimate a daily rate from measured gas exchange. No nitrogen term or weight extrapolation."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            low_level=LowLevelKey(
                tool_id="weir_calorimetry",
                name="Weir energy expenditure from paired gases",
                purpose="Calculate the nonprotein Weir energy rate and respiratory exchange ratio from simultaneous steady gas exchange.",
                input_params=list(FIELDS),
                output_type="Energy expenditure rate (kcal/day), with gas exchange ratio and elapsed seconds",
            ),
            high_level=HighLevelKey(
                specialties=(Specialty.CRITICAL_CARE, Specialty.ANESTHESIOLOGY, Specialty.NUTRITION_MEDICINE),
                clinical_contexts=(ClinicalContext.PHYSIOLOGIC,),
                conditions=("Steady indirect calorimetry",),
                clinical_questions=("What energy rate corresponds to paired average oxygen uptake and carbon dioxide output?",),
                keywords=("VO2", "VCO2", "Weir", "RER", "indirect calorimetry", "間接熱量測定", "耗氧量"),
            ),
            references=(
                Reference(
                    citation="Weir JB. New methods for calculating metabolic rate with special reference to protein metabolism. J Physiol. 1949;109:1–9.",
                    doi="10.1113/jphysiol.1949.sp004363",
                    pmid="15394301",
                    year=1949,
                ),
            ),
            validation_status="needs_review",
        )

    def get_input_schema(self) -> dict[str, Any]:
        gas = {"type": "number", "minimum": 1, "maximum": 8000, "unit": "mL STPD/min", "required": True}
        return {
            **super().get_input_schema(),
            "additionalProperties": False,
            "properties": {
                FIELDS[0]: {**gas, "description": "Measured mean oxygen uptake over the same steady window."},
                FIELDS[1]: {**gas, "description": "Measured mean carbon dioxide output over the same steady window."},
                FIELDS[2]: {
                    "type": "number",
                    "minimum": 1,
                    "maximum": 86400,
                    "required": True,
                    "unit": "s",
                    "description": "Shared elapsed seconds. Duration alone does not establish steady state.",
                },
                FIELDS[3]: {"type": "string", "required": True, "enum": [BASIS], "description": "Assert both STPD means share one stable measurement window."},
            },
        }

    def calculate(self, vo2_ml_stpd_min: float, vco2_ml_stpd_min: float, window_seconds: float, basis: Literal["same_steady_window"]) -> ScoreResult:
        """Adult research arithmetic on measured window means. Bounds are technical input guards."""
        if basis != BASIS:
            raise ValueError("Paired STPD rates over the same steady window are required.")
        for field, value, high in ((FIELDS[0], vo2_ml_stpd_min, 8000), (FIELDS[1], vco2_ml_stpd_min, 8000), (FIELDS[2], window_seconds, 86400)):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 1 <= value <= high or not math.isfinite(value):
                raise ValueError(f"{field} must be a finite number in [1, {high}] with the specified units.")
        rer = vco2_ml_stpd_min / vo2_ml_stpd_min
        kcal_per_day = 1.44 * (3.941 * vo2_ml_stpd_min + 1.106 * vco2_ml_stpd_min)
        return ScoreResult(
            tool_id=self.tool_id,
            tool_name=self.name,
            value=kcal_per_day,
            unit=Unit.KCAL_DAY,
            formula_used="1.44 × (3.941 × VO2 + 1.106 × VCO2), mL STPD/min",
            raw_inputs=dict(vo2_ml_stpd_min=vo2_ml_stpd_min, vco2_ml_stpd_min=vco2_ml_stpd_min, window_seconds=window_seconds, basis=basis),
            calculation_details={
                "respiratory_exchange_ratio": rer,
                "window_seconds": window_seconds,
                "energy_in_window_kcal": kcal_per_day * window_seconds / 86400,
            },
            interpretation=Interpretation(
                summary="Nonprotein energy expenditure rate from paired gas measurements.",
                detail="A rate extrapolated from a steady interval. The respiratory exchange ratio is measured at the airway. Tissue respiratory quotient can differ.",
                warnings=(
                    "Ignores urinary nitrogen. Confirm STPD conversion, leak, calibration and steady gas stores independently.",
                    "Supply-limited uptake cannot identify latent demand. This estimate does not determine a feeding target or tissue composition.",
                ),
            ),
            references=list(self.references),
        )

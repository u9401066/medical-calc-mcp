"""Pediatric SOFA (2017) Table 1, six organ scores for a single 24-hour period.

This adapter accepts the arterial P/F pathway and a caller-selected qualifying
vasoactive infusion. It does not infer infection, baseline change or prognosis.
"""

import math
from typing import Any

from ...entities.score_result import ScoreResult
from ...entities.tool_metadata import ToolMetadata
from ...value_objects.interpretation import Interpretation
from ...value_objects.reference import Reference
from ...value_objects.tool_keys import ClinicalContext, HighLevelKey, LowLevelKey, Specialty
from ...value_objects.units import Unit
from ..base import BaseCalculator

# Matics & Sanchez-Pinto (2017), Table 1. MAP lower limit in mmHg and
# inclusive creatinine cutoffs in mg/dL for 1, 2, 3 and 4 points.
_BANDS = {
    "0-1m": (46, (0.8, 1.0, 1.2, 1.6)),
    "1-12m": (55, (0.3, 0.5, 0.8, 1.2)),
    "1-2y": (60, (0.4, 0.6, 1.1, 1.5)),
    "2-5y": (62, (0.6, 0.9, 1.6, 2.3)),
    "5-12y": (65, (0.7, 1.1, 1.8, 2.6)),
    "12-18y": (67, (1.0, 1.7, 2.9, 4.2)),
}
_DRUGS = ("dobutamine", "dopamine", "epinephrine", "norepinephrine")
_REQUIRED = ("age_group", "pao2_fio2_ratio", "platelets", "bilirubin", "gcs_score", "creatinine")
_VERSION = "2017.2.0"


def _nonnegative(name: str, value: Any) -> None:
    if type(value) not in (int, float) or (type(value) is int and abs(value) > 2**53 - 1) or not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a finite nonnegative measurement.")


def _cardiovascular(threshold: int, pressure: float | None, drug: str | None, dose: float | None, hours: float | None) -> int:
    if pressure is not None:
        _nonnegative("map_value", pressure)
    if drug is None and dose is None and hours is None:
        return int(pressure is not None and pressure < threshold)
    if drug not in _DRUGS or dose is None or hours is None:
        raise ValueError("Supply one eligible infusion with its drug, dose in mcg/kg/min and duration in hours.")
    _nonnegative("vasopressor_dose", dose)
    _nonnegative("vasopressor_duration_hours", hours)
    if dose <= 0 or not 1 <= hours <= 24:
        raise ValueError("Supply a positive infusion dose sustained for at least one hour within the selected 24-hour period.")
    if drug == "dobutamine":
        return 2
    if drug == "dopamine":
        return 2 + int(dose > 5) + int(dose > 15)
    return 3 + int(dose > 0.1)


class PediatricSOFACalculator(BaseCalculator):
    """Age-specific 2017 pSOFA arithmetic with explicit respiratory and infusion context."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            low_level=LowLevelKey(
                tool_id="pediatric_sofa",
                name="Pediatric SOFA (pSOFA) Score",
                purpose="2017 six-system pediatric organ dysfunction assessment (pSOFA). A single value cannot establish sepsis.",
                input_params=list(_REQUIRED),
                output_type="pSOFA score (0-24) with organ-specific subscores",
            ),
            high_level=HighLevelKey(
                specialties=(Specialty.PEDIATRICS, Specialty.CRITICAL_CARE, Specialty.PEDIATRIC_CRITICAL_CARE, Specialty.EMERGENCY_MEDICINE),
                conditions=("Organ dysfunction", "PICU assessment", "Multi-organ failure"),
                clinical_contexts=(ClinicalContext.SEVERITY_ASSESSMENT, ClinicalContext.ICU_ASSESSMENT),
                keywords=("pSOFA", "Pediatric SOFA"),
            ),
            references=(
                Reference(
                    citation="Matics TJ, Sanchez-Pinto LN. Adaptation and Validation of a Pediatric Sequential Organ Failure Assessment Score and Evaluation of the Sepsis-3 Definitions in Critically Ill Children. JAMA Pediatr. 2017;171(10):e172352.",
                    doi="10.1001/jamapediatrics.2017.2352",
                    pmid="28783810",
                    year=2017,
                ),
            ),
            validation_status="needs_review",
            version=_VERSION,
        )

    def get_input_schema(self) -> dict[str, Any]:
        fields: dict[str, dict[str, Any]] = {
            "age_group": {"type": "string", "enum": list(_BANDS), "description": "Month bands [0,1), [1,12), [12,24), [24,60), [60,144), [144,216]."},
            "pao2_fio2_ratio": {"type": "number", "minimum": 0, "unit": "mmHg", "description": "Use the arterial P/F pathway only."},
            "platelets": {"type": "number", "minimum": 0, "unit": "10^3/µL"},
            "bilirubin": {"type": "number", "minimum": 0, "unit": "mg/dL", "description": "Total bilirubin."},
            "gcs_score": {"type": "integer", "minimum": 3, "maximum": 15, "description": "Pediatric GCS."},
            "creatinine": {"type": "number", "minimum": 0, "unit": "mg/dL"},
            "map_value": {"type": "number", "minimum": 0, "unit": "mmHg", "description": "If unmeasured, the pressure term adds zero."},
            "on_respiratory_support": {"type": "boolean", "description": "Support concurrent with P/F. Required below 200 mmHg."},
            "vasopressor_type": {"type": "string", "enum": list(_DRUGS), "description": "Select the highest scoring qualifying infusion in this 24 h period."},
            "vasopressor_dose": {"type": "number", "unit": "mcg/kg/min", "exclusiveMinimum": 0, "description": "Supply with the drug and duration."},
            "vasopressor_duration_hours": {
                "type": "number",
                "unit": "h",
                "minimum": 1,
                "maximum": 24,
                "description": "Continuous time at that dose within the period.",
            },
        }
        return {
            **super().get_input_schema(),
            "additionalProperties": False,
            "properties": {name: {**spec, "required": name in _REQUIRED} for name, spec in fields.items()},
        }

    def calculate(
        self,
        age_group: str,
        pao2_fio2_ratio: float,
        platelets: float,
        bilirubin: float,
        gcs_score: int,
        creatinine: float,
        map_value: float | None = None,
        vasopressor_type: str | None = None,
        vasopressor_dose: float | None = None,
        vasopressor_duration_hours: float | None = None,
        on_respiratory_support: bool | None = None,
    ) -> ScoreResult:
        """Use the worst qualifying inputs within one period. Preserve the support status paired with P/F."""
        if not isinstance(age_group, str) or age_group not in _BANDS:
            raise ValueError(f"Select an age_group from {list(_BANDS)}.")
        for name, value in (("pao2_fio2_ratio", pao2_fio2_ratio), ("platelets", platelets), ("bilirubin", bilirubin), ("creatinine", creatinine)):
            _nonnegative(name, value)
        if type(gcs_score) is not int or not 3 <= gcs_score <= 15:
            raise ValueError("gcs_score must be an integer from 3 to 15.")
        if on_respiratory_support is not None and type(on_respiratory_support) is not bool:
            raise ValueError("on_respiratory_support must be a boolean.")
        if pao2_fio2_ratio < 200 and on_respiratory_support is None:
            raise ValueError("For P/F below 200, document concurrent on_respiratory_support.")
        map_limit, renal_limits = _BANDS[age_group]
        # Without respiratory support, even P/F <100 contributes at most two.
        respiratory_limits = (400, 300, 200, 100) if on_respiratory_support else (400, 300)
        components = {
            "Respiratory": sum(pao2_fio2_ratio < limit for limit in respiratory_limits),
            "Coagulation": sum(platelets < limit for limit in (150, 100, 50, 20)),
            "Hepatic": sum(bilirubin >= limit for limit in (1.2, 2.0, 6.0, 12.0)),
            "Cardiovascular": _cardiovascular(map_limit, map_value, vasopressor_type, vasopressor_dose, vasopressor_duration_hours),
            "Neurological": sum(gcs_score < limit for limit in (15, 13, 10, 6)),
            "Renal": sum(creatinine >= limit for limit in renal_limits),
        }
        total = sum(components.values())
        peak = max(components.values())
        warnings = [
            "Use the worst qualifying measurements in one 24-hour period. Only the arterial P/F pathway is supported.",
            "This score cannot establish infection or direct treatment. No individual mortality estimate is provided.",
        ]
        if bilirubin == 12:
            warnings.append("Table 1 leaves bilirubin exactly 12 mg/dL unspecified. This implementation uses 4 points at 12. Verify the local convention.")
        if map_value is None and vasopressor_type is None:
            warnings.append("No MAP or eligible infusion supplied. Cardiovascular score defaults to zero and may underestimate dysfunction.")
        next_step = "Review the 24-hour period, age band, support at P/F measurement and infusion records."
        return ScoreResult(
            value=total,
            unit=Unit.SCORE,
            interpretation=Interpretation(
                summary=f"pSOFA {total}/24 across six organ systems.",
                detail="A single pSOFA value does not determine a change from baseline or infection. Use phoenix_sepsis for 2024 consensus criteria.",
                warnings=tuple(warnings),
                next_steps=(next_step,),
            ),
            references=list(self.references),
            tool_id=self.tool_id,
            tool_name=self.name,
            raw_inputs={
                "age_group": age_group,
                "pao2_fio2_ratio": pao2_fio2_ratio,
                "platelets": platelets,
                "bilirubin": bilirubin,
                "gcs_score": gcs_score,
                "creatinine": creatinine,
                "map_value": map_value,
                "vasopressor_type": vasopressor_type,
                "vasopressor_dose": vasopressor_dose,
                "vasopressor_duration_hours": vasopressor_duration_hours,
                "on_respiratory_support": on_respiratory_support,
            },
            calculation_details={
                "formula_version": _VERSION,
                "total_score": total,
                "age_group": age_group,
                "component_scores": components,
                "worst_organs": [key for key, score in components.items() if score == peak and score >= 2] or None,
                "on_respiratory_support": on_respiratory_support,
                "limitations": warnings,
                "next_step": next_step,
            },
        )

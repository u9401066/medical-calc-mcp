"""Phoenix pediatric sepsis criteria (2024) and descriptive eight-organ extension.

One observation holds aligned values at a single time in the first 24 h.
No chart extraction, carry-forward, infection inference or treatment.
"""

import math
from copy import deepcopy
from fractions import Fraction
from typing import Any

from ...entities.score_result import ScoreResult
from ...entities.tool_metadata import ToolMetadata
from ...value_objects.interpretation import Interpretation
from ...value_objects.reference import Reference
from ...value_objects.tool_keys import ClinicalContext, HighLevelKey, LowLevelKey, Specialty
from ...value_objects.units import Unit
from ..base import BaseCalculator

# Exclusive age end (months), MAP boundaries (mmHg), creatinine threshold
# (mg/dL). The authors' phoenix 1.1.3 uses strict < for both MAP boundaries.
_BANDS = (
    (1, 17, 31, 0.8),
    (12, 25, 39, 0.3),
    (24, 31, 44, 0.4),
    (60, 32, 45, 0.6),
    (144, 36, 49, 0.7),
    (216, 38, 52, 1.0),
)
_CORE = ("respiratory", "cardiovascular", "coagulation", "neurologic")
_EXTRA = ("endocrine", "immunologic", "renal", "hepatic")
_SUPPORT = ("none", "supplemental_oxygen", "high_flow", "non_invasive", "invasive_mv")
_DRUGS = ("epinephrine", "norepinephrine", "dopamine", "dobutamine", "milrinone", "vasopressin")
_LIMIT = 1441  # Adapter bound, enough for one aligned snapshot per minute including endpoints.
_VERSION = "2024.1.1.3"


def _number(unit: str, low: float = 0, high: float | None = None, *, integer: bool = False) -> dict[str, Any]:
    spec: dict[str, Any] = {"type": "integer" if integer else "number", "unit": unit, "minimum": low}
    if high is not None:
        spec["maximum"] = high
    return spec


# Units are part of the field names. Share definitions between schema and validation.
_FIELDS: dict[str, dict[str, Any]] = {
    "hour": {**_number("h", 0, 24), "description": "Hours since presentation. Strictly increasing in this encounter."},
    "respiratory_support": {"type": "string", "enum": list(_SUPPORT)},
    "fio2_fraction": {**_number("fraction", 0.21, 1), "description": "Current FiO2 fraction at oxygen measurement."},
    "pao2_mmhg": {**_number("mmHg"), "description": "Arterial PaO2 takes priority over simultaneous SpO2."},
    "spo2_percent": {**_number("%", 0, 100, integer=True), "description": "Use S/F only at SpO2 <=97%. Report percent."},
    "vasoactives": {
        "type": "array",
        "items": {"type": "string", "enum": list(_DRUGS)},
        "uniqueItems": True,
        "maxItems": len(_DRUGS),
        "description": "Distinct continuous systemic infusions. Count vasopressin only for shock. [] means measured none.",
    },
    "lactate_mmol_l": _number("mmol/L", 0, 50),
    "map_mmhg": {**_number("mmHg", 1, 300), "description": "Prefer invasive arterial MAP. Use estimated MAP only if measurement unavailable."},
    "platelets_billion_l": _number("10^9/L"),
    "inr": _number("ratio"),
    "d_dimer_mg_l_feu": _number("mg/L FEU", 0, 500),
    "fibrinogen_mg_dl": _number("mg/dL"),
    "gcs": _number("points", 3, 15, integer=True),
    "bilaterally_fixed_pupils": {"type": "boolean", "description": "True only if both pupils are fixed."},
    "glucose_mg_dl": _number("mg/dL", 5, 2000),
    "anc_per_ul": {**_number("cells/µL"), "description": "Absolute neutrophil count in cells per microliter."},
    "alc_per_ul": {**_number("cells/µL"), "description": "Absolute lymphocyte count in cells per microliter."},
    "creatinine_mg_dl": _number("mg/dL", 0, 50),
    "total_bilirubin_mg_dl": _number("mg/dL", 0, 100),
    "alt_iu_l": _number("IU/L"),
}
_PARAMETERS: dict[str, dict[str, Any]] = {
    "age_months": {**_number("months"), "exclusiveMaximum": 216, "description": "Chronological age at encounter start. Do not correct for prematurity."},
    "birth_hospitalization": {"type": "boolean", "description": "Exclude the original birth admission."},
    "postconceptional_age_at_least_37_weeks": {
        "type": "boolean",
        "description": "Must be confirmed at encounter start, independent of gestational age at birth.",
    },
    "suspected_infection": {"type": "boolean", "description": "Explicit suspected or confirmed infection. False gives arithmetic only."},
    "observations": {
        "type": "array",
        "minItems": 1,
        "maxItems": _LIMIT,
        "description": "One encounter. Supply aligned values per hour stamp. Omit unmeasured fields. Pair a gas with support and FiO2.",
        "items": {"type": "object", "additionalProperties": False, "required": ["hour"], "properties": _FIELDS},
    },
}


def _validate_number(field: str, value: Any, spec: dict[str, Any]) -> None:
    if type(value) not in (int, float) or (type(value) is float and not math.isfinite(value)):
        raise ValueError(f"{field} must be a finite number in {spec['unit']}.")
    if type(value) is int and abs(value) > 2**53 - 1:
        raise ValueError(f"{field} is outside the exact JSON integer range.")
    if spec["type"] == "integer" and type(value) is not int:
        raise ValueError(f"{field} must be an integer.")
    if value < spec["minimum"] or value > spec.get("maximum", math.inf) or value >= spec.get("exclusiveMaximum", math.inf):
        raise ValueError(f"{field} is outside the supported range in {spec['unit']}.")


def _check_observation(row: dict[str, Any]) -> None:
    if not isinstance(row, dict) or "hour" not in row or len(row) < 2:
        raise ValueError("Each observation requires hour and at least one measurement.")
    for field, value in row.items():
        if field not in _FIELDS:
            raise ValueError("Unknown observation field. Use the exact names and units from get_tool_schema.")
        if field == "vasoactives":
            if not isinstance(value, list) or len(value) > len(_DRUGS) or any(x not in _DRUGS for x in value) or len(set(value)) != len(value):
                raise ValueError("vasoactives must be a list of distinct eligible systemic medications.")
        elif field == "respiratory_support":
            if value not in _SUPPORT:
                raise ValueError("Invalid respiratory_support.")
        elif field == "bilaterally_fixed_pupils":
            if type(value) is not bool:
                raise ValueError("bilaterally_fixed_pupils must be a boolean.")
        else:
            _validate_number(field, value, _FIELDS[field])


def _respiratory(row: dict[str, Any]) -> tuple[int | None, str | None]:
    if row.keys().isdisjoint({"pao2_mmhg", "spo2_percent", "fio2_fraction", "respiratory_support"}):
        return None, None
    if not {"fio2_fraction", "respiratory_support"} <= row.keys() or row.keys().isdisjoint({"pao2_mmhg", "spo2_percent"}):
        raise ValueError("Pair PaO2 or SpO2 with the contemporary fio2_fraction and respiratory_support.")
    support = row["respiratory_support"]
    if support == "none" and row["fio2_fraction"] != 0.21:
        raise ValueError("An elevated FiO2 requires respiratory support, including supplemental oxygen.")
    # For simultaneous measurements the authors' EHR guidance selects P/F.
    if "pao2_mmhg" in row:
        basis, numerator, thresholds = "P/F", row["pao2_mmhg"], (400, 200, 100)
    elif row["spo2_percent"] <= 97:
        basis, numerator, thresholds = "S/F", row["spo2_percent"], (292, 220, 148)
    else:
        return None, None
    if support == "none":
        return 0, basis
    # Compare in the supplied decimal units without rounding the ratio.
    fio2 = Fraction(str(row["fio2_fraction"]))
    observed = Fraction(str(numerator))
    limits = thresholds if support == "invasive_mv" else thresholds[:1]
    return sum(observed < limit * fio2 for limit in limits), basis


def _organ_points(row: dict[str, Any], low: int, upper: int, renal_limit: float) -> tuple[dict[str, int], str | None]:
    """Only observed organs appear, so a measured zero differs from missing."""
    points: dict[str, int] = {}
    respiration, basis = _respiratory(row)
    if respiration is not None:
        points["respiratory"] = respiration
    if not row.keys().isdisjoint({"vasoactives", "lactate_mmol_l", "map_mmhg"}):
        vasoactive = min(2, len(row.get("vasoactives", [])))
        lactate = sum(row["lactate_mmol_l"] >= limit for limit in (5, 11)) if "lactate_mmol_l" in row else 0
        pressure = sum(row["map_mmhg"] < limit for limit in (low, upper)) if "map_mmhg" in row else 0
        points["cardiovascular"] = vasoactive + lactate + pressure
    if not row.keys().isdisjoint({"platelets_billion_l", "inr", "d_dimer_mg_l_feu", "fibrinogen_mg_dl"}):
        hits = (
            "platelets_billion_l" in row and row["platelets_billion_l"] < 100,
            "inr" in row and row["inr"] > 1.3,
            "d_dimer_mg_l_feu" in row and row["d_dimer_mg_l_feu"] > 2,
            "fibrinogen_mg_dl" in row and row["fibrinogen_mg_dl"] < 100,
        )
        points["coagulation"] = min(2, sum(hits))
    if "gcs" in row or "bilaterally_fixed_pupils" in row:
        points["neurologic"] = 2 if row.get("bilaterally_fixed_pupils") else int("gcs" in row and row["gcs"] <= 10)
    if "glucose_mg_dl" in row:
        points["endocrine"] = int(not 50 <= row["glucose_mg_dl"] <= 150)
    if "anc_per_ul" in row or "alc_per_ul" in row:
        points["immunologic"] = int(("anc_per_ul" in row and row["anc_per_ul"] < 500) or ("alc_per_ul" in row and row["alc_per_ul"] < 1000))
    if "creatinine_mg_dl" in row:
        points["renal"] = int(row["creatinine_mg_dl"] >= renal_limit)
    if "total_bilirubin_mg_dl" in row or "alt_iu_l" in row:
        points["hepatic"] = int(("total_bilirubin_mg_dl" in row and row["total_bilirubin_mg_dl"] >= 4) or ("alt_iu_l" in row and row["alt_iu_l"] > 102))
    return points, basis


class PhoenixSepsisCalculator(BaseCalculator):
    """Phoenix score and separate Phoenix-8 extension, first 24 h of one pediatric encounter."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            low_level=LowLevelKey(
                tool_id="phoenix_sepsis",
                name="Phoenix Sepsis Score and Phoenix-8",
                purpose="Score pediatric organ dysfunction in the first 24 h. Assess 2024 Phoenix criteria only with suspected infection.",
                input_params=list(_PARAMETERS),
                output_type="Phoenix (0-13), descriptive Phoenix-8 (0-17), organ maxima, coverage and conditional criteria",
            ),
            high_level=HighLevelKey(
                specialties=(
                    Specialty.PEDIATRICS,
                    Specialty.PEDIATRIC_CRITICAL_CARE,
                    Specialty.CRITICAL_CARE,
                    Specialty.EMERGENCY_MEDICINE,
                    Specialty.INFECTIOUS_DISEASE,
                ),
                conditions=("Pediatric sepsis", "Pediatric septic shock", "Organ dysfunction"),
                clinical_contexts=(ClinicalContext.SEPSIS_EVALUATION, ClinicalContext.SHOCK_ASSESSMENT, ClinicalContext.ICU_ASSESSMENT),
                clinical_questions=(
                    "Which observed organs contribute to the Phoenix Sepsis Score?",
                    "With suspected infection, are the pediatric Phoenix criteria met?",
                ),
                keywords=("Phoenix", "Phoenix Sepsis Score", "Phoenix-8", "pediatric sepsis", "septic shock", "小兒敗血症", "兒童敗血性休克"),
            ),
            references=(
                Reference(
                    citation="Schlapbach LJ, Watson RS, Sorce LR, et al. International Consensus Criteria for Pediatric Sepsis and Septic Shock. JAMA. 2024;331(8):665-674.",
                    doi="10.1001/jama.2024.0179",
                    pmid="38245889",
                    year=2024,
                ),
                Reference(
                    citation="Sanchez-Pinto LN, Bennett TD, DeWitt PE, et al. Development and Validation of the Phoenix Criteria for Pediatric Sepsis and Septic Shock. JAMA. 2024;331(8):675-686. Corrected March 6, 2024, eFigure 9.",
                    doi="10.1001/jama.2024.0196",
                    pmid="38245897",
                    year=2024,
                ),
                Reference(
                    citation="DeWitt PE, Russell S, Rebull MN, et al. phoenix: an R package and Python module for calculating the Phoenix pediatric sepsis score and criteria. JAMIA Open. 2024;7(3):ooae066.",
                    doi="10.1093/jamiaopen/ooae066",
                    pmid="38966078",
                    year=2024,
                ),
            ),
            validation_status="needs_review",
            version=_VERSION,
        )

    def get_input_schema(self) -> dict[str, Any]:
        return {
            **super().get_input_schema(),
            "additionalProperties": False,
            "properties": {k: {**deepcopy(v), "required": True} for k, v in _PARAMETERS.items()},
        }

    def calculate(
        self,
        age_months: float,
        birth_hospitalization: bool,
        postconceptional_age_at_least_37_weeks: bool,
        suspected_infection: bool,
        observations: list[dict[str, Any]],
    ) -> ScoreResult:
        """Score the worst documented subscore of each organ, preserving the first time of a tie."""
        _validate_number("age_months", age_months, _PARAMETERS["age_months"])
        if birth_hospitalization is not False or postconceptional_age_at_least_37_weeks is not True:
            raise ValueError("Require a non-birth admission and confirmed postconceptional age >=37 weeks at presentation.")
        if type(suspected_infection) is not bool:
            raise ValueError("Explicitly specify suspected_infection as true or false.")
        if not isinstance(observations, list) or not 1 <= len(observations) <= _LIMIT:
            raise ValueError(f"Supply 1 to {_LIMIT} time-aligned observations.")
        _, low, upper, renal_limit = next(band for band in _BANDS if age_months < band[0])
        peak: dict[str, int] = {}
        times: dict[str, float] = {}
        basis = None
        ignored_spo2 = 0
        supplied: set[str] = set()
        last_hour = -1.0
        for row in observations:
            _check_observation(row)
            if row["hour"] <= last_hour:
                raise ValueError("Observation hours must be unique and strictly increasing.")
            last_hour = row["hour"]
            scores, source = _organ_points(row, low, upper, renal_limit)
            ignored_spo2 += int("spo2_percent" in row and row["spo2_percent"] > 97)
            supplied.update(row)
            for organ, score in scores.items():
                if score > peak.get(organ, -1):
                    peak[organ] = score
                    times[organ] = last_hour
                    if organ == "respiratory":
                        basis = source
        if peak.keys().isdisjoint(_CORE):
            raise ValueError("At least one usable core measurement is required. SpO2 above 97% cannot be used for S/F.")
        organs = _CORE + _EXTRA
        total = sum(peak.get(k, 0) for k in _CORE)
        extended = sum(peak.values())
        sepsis = total >= 2 if suspected_infection else None
        shock = total >= 2 and peak.get("cardiovascular", 0) >= 1 if suspected_infection else None
        if not suspected_infection:
            context = "Infection not suspected. Criteria not assessed."
        elif shock:
            context = "Sepsis and septic shock criteria met on supplied observations."
        elif sepsis:
            context = "Sepsis criteria met. Shock threshold not documented."
        else:
            context = "Sepsis threshold not documented. Sepsis remains possible."
        warnings = [
            "Unmeasured variables add zero points. Missing values cannot exclude sepsis or shock.",
            "Phoenix-8 is descriptive. No independent sepsis cutoff applies.",
            "Do not use this score for screening, individual prognosis or treatment selection.",
        ]
        if ignored_spo2:
            warnings.append("SpO2 above 97% was excluded from S/F scoring.")
        details = {
            "formula_version": _VERSION,
            "total_score": total,
            "phoenix8_score": extended,
            "organ_scores": {k: peak.get(k, 0) for k in organs},
            "peak_hour": {k: times.get(k) for k in organs},
            "missing_organs": [k for k in organs if k not in peak],
            "unmeasured_fields": sorted(_FIELDS.keys() - supplied),
            "respiratory_basis": basis,
            "excluded_spo2_over_97": ignored_spo2,
            "observations": len(observations),
            "through_hour": last_hour,
            "suspected_infection": suspected_infection,
            "sepsis_criteria_met": sepsis,
            "septic_shock_criteria_met": shock,
            "limitations": warnings,
        }
        return ScoreResult(
            value=total,
            unit=Unit.SCORE,
            tool_id=self.tool_id,
            tool_name=self.name,
            interpretation=Interpretation(
                summary=f"Phoenix {total}/13. {context} Phoenix-8 {extended}/17.",
                detail="Highest supplied score per organ in the first 24 h. Only the four core systems determine the criteria.",
                warnings=tuple(warnings),
                next_steps=("Review infection context, observation timing and missing data with the clinical team.",),
            ),
            references=list(self.references),
            raw_inputs={
                "age_months": age_months,
                "birth_hospitalization": birth_hospitalization,
                "postconceptional_age_at_least_37_weeks": postconceptional_age_at_least_37_weeks,
                "suspected_infection": suspected_infection,
                "observations": observations,
            },
            calculation_details=details,
            formula_used="Phoenix = respiratory + cardiovascular + coagulation + neurologic. Phoenix-8 adds endocrine, immunologic, renal and hepatic.",
        )

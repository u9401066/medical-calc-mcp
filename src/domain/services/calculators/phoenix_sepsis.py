"""
Phoenix Sepsis Score Calculator - 2024 小兒敗血症共識

Four-domain organ dysfunction score for pediatric patients (0-17 years)
with suspected or confirmed infection. Includes Phoenix-8 interpretation
for severe organ dysfunction screening in resource-limited settings.

Reference:
    Schlapbach LJ, Watson RS, Sorce LR, et al. International Consensus
    Criteria for Pediatric Sepsis and Septic Shock. JAMA. 2024;331(8):665-674.
    PMID: 38245889
"""

from typing import Literal, Optional

from ...entities.score_result import ScoreResult
from ...entities.tool_metadata import ToolMetadata
from ...value_objects.interpretation import Interpretation, RiskLevel, Severity
from ...value_objects.reference import Reference
from ...value_objects.tool_keys import ClinicalContext, HighLevelKey, LowLevelKey, Specialty
from ...value_objects.units import Unit
from ..base import BaseCalculator

RespiratorySupport = Literal["none", "non_invasive", "invasive_mv"]


class PhoenixSepsisCalculator(BaseCalculator):
    """Phoenix Sepsis Score and Phoenix-8 pediatric sepsis calculator."""

    MAP_THRESHOLDS = (
        (1, 30, 17, "<1 month"),
        (12, 38, 25, "1-11 months"),
        (24, 43, 31, "1-2 years"),
        (60, 44, 32, "2-4 years"),
        (120, 48, 36, "5-9 years"),
        (216, 51, 38, "10-17 years"),
    )

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            low_level=LowLevelKey(
                tool_id="phoenix_sepsis",
                name="Phoenix Sepsis Score / Phoenix-8",
                purpose="2024 pediatric sepsis and septic shock organ dysfunction assessment",
                input_params=[
                    "spo2_fio2_ratio",
                    "pao2_fio2_ratio",
                    "respiratory_support",
                    "vasoactive_agents",
                    "lactate",
                    "map_mmhg",
                    "age_months",
                    "platelets",
                    "inr",
                    "ddimer",
                    "fibrinogen",
                    "gcs",
                    "suspected_infection",
                ],
                output_type="Phoenix Sepsis Score (0-13) with Phoenix-8 threshold interpretation",
            ),
            high_level=HighLevelKey(
                specialties=(
                    Specialty.PEDIATRICS,
                    Specialty.PEDIATRIC_CRITICAL_CARE,
                    Specialty.CRITICAL_CARE,
                    Specialty.EMERGENCY_MEDICINE,
                    Specialty.INFECTIOUS_DISEASE,
                ),
                conditions=("Pediatric sepsis", "Pediatric septic shock", "Organ dysfunction", "Severe infection"),
                clinical_contexts=(
                    ClinicalContext.SEPSIS_EVALUATION,
                    ClinicalContext.SHOCK_ASSESSMENT,
                    ClinicalContext.SEVERITY_ASSESSMENT,
                    ClinicalContext.ICU_ASSESSMENT,
                ),
                clinical_questions=(
                    "Does this child meet 2024 Phoenix criteria for sepsis?",
                    "Does this child meet criteria for pediatric septic shock?",
                    "Is Phoenix-8 severe organ dysfunction threshold met?",
                ),
                keywords=("Phoenix Sepsis Score", "Phoenix-8", "pediatric sepsis", "septic shock", "2024 consensus"),
            ),
            references=(
                Reference(
                    citation="Schlapbach LJ, Watson RS, Sorce LR, et al. International Consensus Criteria for Pediatric Sepsis and Septic Shock. JAMA. 2024;331(8):665-674.",
                    doi="10.1001/jama.2024.0179",
                    pmid="38245889",
                    year=2024,
                ),
            ),
            version="1.0.0",
            validation_status="needs_review",
        )

    def calculate(
        self,
        spo2_fio2_ratio: Optional[float] = None,
        pao2_fio2_ratio: Optional[float] = None,
        respiratory_support: RespiratorySupport = "none",
        vasoactive_agents: int = 0,
        lactate: Optional[float] = None,
        map_mmhg: Optional[float] = None,
        age_months: Optional[int] = None,
        platelets: Optional[float] = None,
        inr: Optional[float] = None,
        ddimer: Optional[float] = None,
        fibrinogen: Optional[float] = None,
        gcs: Optional[int] = None,
        suspected_infection: bool = True,
    ) -> ScoreResult:
        """
        Calculate Phoenix Sepsis Score.

        Missing optional organ variables are scored as 0 for that criterion.
        GCS is accepted directly; use the pediatric GCS calculator first when
        age-adapted component scoring is needed.
        """
        self._validate_inputs(
            spo2_fio2_ratio,
            pao2_fio2_ratio,
            respiratory_support,
            vasoactive_agents,
            lactate,
            map_mmhg,
            age_months,
            platelets,
            inr,
            ddimer,
            fibrinogen,
            gcs,
        )

        respiratory_score = self._calc_respiratory(spo2_fio2_ratio, pao2_fio2_ratio, respiratory_support)
        cardiovascular_score = self._calc_cardiovascular(vasoactive_agents, lactate, map_mmhg, age_months)
        coagulation_score = self._calc_coagulation(platelets, inr, ddimer, fibrinogen)
        neurological_score = self._calc_neurological(gcs)
        total_score = respiratory_score + cardiovascular_score + coagulation_score + neurological_score

        sepsis_criteria_met = suspected_infection and total_score >= 2
        septic_shock_criteria_met = sepsis_criteria_met and cardiovascular_score >= 1
        phoenix_8_threshold_met = total_score >= 8

        if septic_shock_criteria_met:
            severity = Severity.CRITICAL
            risk_level = RiskLevel.VERY_HIGH
            stage = "Pediatric Septic Shock"
            summary = f"Phoenix {total_score}: pediatric septic shock criteria met"
            next_step = "Urgent sepsis bundle, hemodynamic resuscitation, vasoactive support assessment, and PICU consultation"
        elif sepsis_criteria_met:
            severity = Severity.SEVERE
            risk_level = RiskLevel.HIGH
            stage = "Pediatric Sepsis"
            summary = f"Phoenix {total_score}: pediatric sepsis criteria met"
            next_step = "Treat suspected infection promptly and monitor organ dysfunction trend"
        elif total_score >= 2:
            severity = Severity.MODERATE
            risk_level = RiskLevel.INTERMEDIATE
            stage = "Organ Dysfunction Without Infection Context"
            summary = f"Phoenix {total_score}: organ dysfunction threshold met; infection not indicated"
            next_step = "Reassess infection status and evaluate noninfectious causes of organ dysfunction"
        else:
            severity = Severity.NORMAL
            risk_level = RiskLevel.LOW
            stage = "No Phoenix Sepsis"
            summary = f"Phoenix {total_score}: sepsis organ dysfunction threshold not met"
            next_step = "Continue clinical monitoring and repeat scoring if condition changes"

        component_scores = {
            "respiratory": respiratory_score,
            "cardiovascular": cardiovascular_score,
            "coagulation": coagulation_score,
            "neurological": neurological_score,
        }

        interpretation = Interpretation(
            summary=summary,
            detail=(
                f"Component scores: respiratory={respiratory_score}, cardiovascular={cardiovascular_score}, "
                f"coagulation={coagulation_score}, neurological={neurological_score}. "
                f"Phoenix sepsis requires score ≥2 with suspected/confirmed infection. "
                f"Septic shock requires Phoenix sepsis plus cardiovascular score ≥1. "
                f"Phoenix-8 severe organ dysfunction threshold (≥8): {'met' if phoenix_8_threshold_met else 'not met'}."
            ),
            severity=severity,
            risk_level=risk_level,
            stage=stage,
            recommendations=(next_step,),
            warnings=(
                "Use as an adjunct to clinical judgment; do not delay antimicrobial therapy or resuscitation when sepsis is suspected.",
                "This implementation follows the 2024 Phoenix criteria scoring structure and should be reviewed against local protocols.",
            ),
            next_steps=(next_step,),
        )

        details = {
            "total_score": total_score,
            "component_scores": component_scores,
            "suspected_infection": suspected_infection,
            "sepsis_criteria_met": sepsis_criteria_met,
            "septic_shock_criteria_met": septic_shock_criteria_met,
            "phoenix_8_threshold_met": phoenix_8_threshold_met,
            "phoenix_8_interpretation": "Severe organ dysfunction threshold met" if phoenix_8_threshold_met else "Below Phoenix-8 threshold",
            "age_band": self._age_band(age_months)[3] if age_months is not None else None,
            "next_step": next_step,
        }

        return ScoreResult(
            value=total_score,
            unit=Unit.SCORE,
            interpretation=interpretation,
            references=list(self.references),
            tool_id=self.tool_id,
            tool_name=self.name,
            raw_inputs={
                "spo2_fio2_ratio": spo2_fio2_ratio,
                "pao2_fio2_ratio": pao2_fio2_ratio,
                "respiratory_support": respiratory_support,
                "vasoactive_agents": vasoactive_agents,
                "lactate": lactate,
                "map_mmhg": map_mmhg,
                "age_months": age_months,
                "platelets": platelets,
                "inr": inr,
                "ddimer": ddimer,
                "fibrinogen": fibrinogen,
                "gcs": gcs,
                "suspected_infection": suspected_infection,
            },
            calculation_details=details,
            formula_used="Respiratory (0-3) + Cardiovascular (0-6) + Coagulation (0-2) + Neurological (0-2)",
        )

    def _validate_inputs(
        self,
        spo2_fio2_ratio: Optional[float],
        pao2_fio2_ratio: Optional[float],
        respiratory_support: str,
        vasoactive_agents: int,
        lactate: Optional[float],
        map_mmhg: Optional[float],
        age_months: Optional[int],
        platelets: Optional[float],
        inr: Optional[float],
        ddimer: Optional[float],
        fibrinogen: Optional[float],
        gcs: Optional[int],
    ) -> None:
        if respiratory_support not in ("none", "non_invasive", "invasive_mv"):
            raise ValueError("respiratory_support must be one of: none, non_invasive, invasive_mv")
        if spo2_fio2_ratio is not None and spo2_fio2_ratio <= 0:
            raise ValueError("spo2_fio2_ratio must be positive")
        if pao2_fio2_ratio is not None and pao2_fio2_ratio <= 0:
            raise ValueError("pao2_fio2_ratio must be positive")
        if vasoactive_agents < 0:
            raise ValueError("vasoactive_agents must be non-negative")
        if lactate is not None and lactate < 0:
            raise ValueError("lactate must be non-negative")
        if map_mmhg is not None:
            if map_mmhg <= 0:
                raise ValueError("map_mmhg must be positive")
            if age_months is None:
                raise ValueError("age_months is required when map_mmhg is provided")
        if age_months is not None and not 0 <= age_months < 216:
            raise ValueError("age_months must be between 0 and 215 for patients 0-17 years")
        if platelets is not None and platelets < 0:
            raise ValueError("platelets must be non-negative")
        if inr is not None and inr <= 0:
            raise ValueError("inr must be positive")
        if ddimer is not None and ddimer < 0:
            raise ValueError("ddimer must be non-negative")
        if fibrinogen is not None and fibrinogen < 0:
            raise ValueError("fibrinogen must be non-negative")
        if gcs is not None and not 3 <= gcs <= 15:
            raise ValueError("gcs must be between 3 and 15")

    def _calc_respiratory(self, spo2_fio2_ratio: Optional[float], pao2_fio2_ratio: Optional[float], respiratory_support: str) -> int:
        if respiratory_support == "none":
            return 0
        if pao2_fio2_ratio is not None:
            if pao2_fio2_ratio < 100:
                return 3
            if pao2_fio2_ratio < 200:
                return 2
            if pao2_fio2_ratio < 400:
                return 1
            return 0
        if spo2_fio2_ratio is None or spo2_fio2_ratio >= 292:
            return 0
        if respiratory_support == "invasive_mv":
            if spo2_fio2_ratio < 148:
                return 3
            if spo2_fio2_ratio < 220:
                return 2
        return 1

    def _calc_cardiovascular(self, vasoactive_agents: int, lactate: Optional[float], map_mmhg: Optional[float], age_months: Optional[int]) -> int:
        vasoactive_score = min(vasoactive_agents, 2)
        lactate_score = 0
        if lactate is not None:
            if lactate >= 11:
                lactate_score = 2
            elif lactate >= 5:
                lactate_score = 1

        map_score = 0
        if map_mmhg is not None and age_months is not None:
            _upper_months, low_map, very_low_map, _label = self._age_band(age_months)
            if map_mmhg < very_low_map:
                map_score = 2
            elif map_mmhg < low_map:
                map_score = 1

        return min(vasoactive_score + lactate_score + map_score, 6)

    def _calc_coagulation(self, platelets: Optional[float], inr: Optional[float], ddimer: Optional[float], fibrinogen: Optional[float]) -> int:
        criteria = 0
        if platelets is not None and platelets < 100:
            criteria += 1
        if inr is not None and inr > 1.3:
            criteria += 1
        if ddimer is not None and ddimer > 2:
            criteria += 1
        if fibrinogen is not None and fibrinogen < 100:
            criteria += 1
        return min(criteria, 2)

    def _calc_neurological(self, gcs: Optional[int]) -> int:
        if gcs is None or gcs >= 15:
            return 0
        if gcs >= 11:
            return 1
        return 2

    def _age_band(self, age_months: int) -> tuple[int, int, int, str]:
        for threshold in self.MAP_THRESHOLDS:
            if age_months < threshold[0]:
                return threshold
        return self.MAP_THRESHOLDS[-1]

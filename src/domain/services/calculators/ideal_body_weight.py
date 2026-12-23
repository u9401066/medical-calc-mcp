"""
Ideal Body Weight Calculator

Adult Devine weight and observed tidal volume per ARDS Network predicted kg.

Reference:
    Devine BJ. Gentamicin therapy. Drug Intell Clin Pharm. 1974;8:650-655.

    ARDS Network. Ventilation with lower tidal volumes as compared with
    traditional tidal volumes for acute lung injury and ARDS.
    N Engl J Med. 2000;342(18):1301-1308.
    DOI: 10.1056/NEJM200005043421801
    PMID: 10793162

    Pai MP, Paloucek FP. The origin of the "ideal" body weight equations.
    Ann Pharmacother. 2000;34(9):1066-1069.
    DOI: 10.1345/aph.19381
    PMID: 10981254
"""

import math
from typing import Literal, Optional

from ...entities.score_result import ScoreResult
from ...entities.tool_metadata import ToolMetadata
from ...value_objects.interpretation import Interpretation, RiskLevel, Severity
from ...value_objects.reference import Reference
from ...value_objects.tool_keys import (
    ClinicalContext,
    HighLevelKey,
    LowLevelKey,
    Specialty,
)
from ...value_objects.units import Unit
from ..base import BaseCalculator


def _number(value: object) -> bool:
    return (type(value) is int and value.bit_length() <= 1023) or (type(value) is float and math.isfinite(value))


class IdealBodyWeightCalculator(BaseCalculator):
    """
    Ideal Body Weight Calculator

    Calculates IBW using the Devine formula and standardizes an observed tidal volume.

    Formulas:
        Devine (1974) - Most commonly used:
            Male: IBW = 50 + 2.3 × (height_inches - 60)
            Female: IBW = 45.5 + 2.3 × (height_inches - 60)

        Approximate metric form (rounded coefficient, not used):
            Male: IBW = 50 + 0.91 × (height_cm - 152.4)
            Female: IBW = 45.5 + 0.91 × (height_cm - 152.4)

    Clinical Applications:
        - ARDSNet tidal volume: 6-8 mL/kg IBW
        - Drug dosing (aminoglycosides, chemotherapy)
        - Nutritional assessment
        - Obesity classification (Actual/IBW ratio)

    Adjusted Body Weight (for obesity, when actual > 120% IBW):
        ABW = IBW + 0.4 × (Actual - IBW)
    """

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            low_level=LowLevelKey(
                tool_id="ideal_body_weight",
                name="Ideal Body Weight (IBW)",
                purpose="Calculate ideal body weight for ventilator settings and drug dosing",
                input_params=["height_cm", "sex", "actual_weight_kg", "delivered_tidal_volume_ml"],
                output_type="IBW (kg) with adjusted body weight and tidal volume range",
            ),
            high_level=HighLevelKey(
                specialties=(
                    Specialty.CRITICAL_CARE,
                    Specialty.PULMONOLOGY,
                    Specialty.ANESTHESIOLOGY,
                    Specialty.EMERGENCY_MEDICINE,
                    Specialty.INTERNAL_MEDICINE,
                ),
                conditions=(
                    "ARDS",
                    "Acute respiratory distress syndrome",
                    "Mechanical ventilation",
                    "Respiratory failure",
                    "Obesity",
                    "Drug dosing",
                ),
                clinical_contexts=(
                    ClinicalContext.TREATMENT_DECISION,
                    ClinicalContext.DRUG_DOSING,
                    ClinicalContext.MONITORING,
                ),
                clinical_questions=(
                    "What tidal volume should I use for this patient?",
                    "What is the patient's ideal body weight?",
                    "How do I calculate ARDSNet tidal volume?",
                    "Should I use actual or ideal weight for drug dosing?",
                ),
                icd10_codes=("J80", "J96.0", "E66"),
                keywords=(
                    "ideal body weight",
                    "IBW",
                    "tidal volume",
                    "ARDSNet",
                    "lung protective ventilation",
                    "Devine formula",
                    "ABW",
                    "adjusted body weight",
                    "ventilator settings",
                ),
            ),
            references=self._get_references(),
        )

    def _get_references(self) -> tuple[Reference, ...]:
        return (
            Reference(
                citation="ARDS Network. Ventilation with lower tidal volumes as compared with traditional tidal volumes for acute lung injury and ARDS. N Engl J Med. 2000;342(18):1301-1308.",
                doi="10.1056/NEJM200005043421801",
                pmid="10793162",
                year=2000,
            ),
            Reference(
                citation="Devine BJ. Gentamicin therapy. Drug Intell Clin Pharm. 1974;8:650-655.",
                doi=None,
                pmid=None,
                year=1974,
            ),
            Reference(
                citation="Pai MP, Paloucek FP. The origin of the 'ideal' body weight equations. Ann Pharmacother. 2000;34(9):1066-1069.",
                doi="10.1345/aph.19381",
                pmid="10981254",
                year=2000,
            ),
        )

    def calculate(
        self,
        height_cm: float,
        sex: Literal["male", "female"],
        actual_weight_kg: Optional[float] = None,
        delivered_tidal_volume_ml: Optional[float] = None,
    ) -> ScoreResult:
        """
        Calculate ideal body weight.

        Args:
            height_cm: Height in centimeters
            sex: Patient sex ('male' or 'female')
            actual_weight_kg: Actual body weight in kg (optional, for ABW calculation)
            delivered_tidal_volume_ml: Optional observed patient-side VT in mL

        Returns:
            Devine weight, unrounded adult PBW and optional observed VT/PBW
        """
        if not _number(height_cm) or not 100 <= height_cm <= 250:
            raise ValueError("Height must be within 100-250 cm")
        if sex not in ("male", "female"):
            raise ValueError("Select the male or female equation stratum")
        if actual_weight_kg is not None and (not _number(actual_weight_kg) or not 20 <= actual_weight_kg <= 500):
            raise ValueError("Weight must be within 20-500 kg")
        if delivered_tidal_volume_ml is not None and (not _number(delivered_tidal_volume_ml) or delivered_tidal_volume_ml <= 0):
            raise ValueError("Expected a positive patient-side tidal volume in mL")

        # ARDS Network 2008, page 1. Do not round inches or substitute 0.91/cm.
        height_inches = height_cm / 2.54
        pbw = (50.0 if sex == "male" else 45.5) + 2.3 * (height_inches - 60)
        ibw = round(pbw, 1)
        if ibw <= 0:
            raise ValueError("Adult equation gives no positive displayed body weight at this height")
        per_kg = delivered_tidal_volume_ml / pbw if delivered_tidal_volume_ml is not None else None
        if per_kg is not None and (not math.isfinite(per_kg) or per_kg <= 0):
            raise ValueError("Tidal volume per predicted kg is outside numeric range")

        # Calculate adjusted body weight if actual weight provided
        abw = None
        weight_ratio = None
        if actual_weight_kg is not None and ibw > 0:
            weight_ratio = actual_weight_kg / ibw
            # ABW is used when actual weight > 120% IBW
            if weight_ratio > 1.2:
                abw = ibw + 0.4 * (actual_weight_kg - ibw)
                abw = round(abw, 1)

        # Calculate tidal volume range (ARDSNet: 6-8 mL/kg IBW)
        tv_low = round(6 * pbw)
        tv_high = round(8 * pbw)

        # Generate interpretation
        interpretation = self._interpret_ibw(ibw, actual_weight_kg, abw, weight_ratio, tv_low, tv_high, sex)

        # Build calculation details
        details: dict[str, object] = {
            "predicted_body_weight_kg": pbw,
            "pbw_formula": "ARDSNet-2008-inch",
            "delivered_tidal_volume_ml": delivered_tidal_volume_ml,
            "delivered_ml_per_kg_pbw": per_kg,
            "bmi_kg_per_m2": actual_weight_kg / (height_cm / 100) ** 2 if actual_weight_kg is not None else None,
            "Height": f"{height_cm} cm ({height_inches:.1f} inches)",
            "Sex": sex.capitalize(),
            "Formula": "Devine (1974)",
            "IBW": f"{ibw} kg",
            "Tidal_volume_range": f"{tv_low}-{tv_high} mL (6-8 mL/kg IBW)",
        }

        if actual_weight_kg is not None:
            details["Actual_weight"] = f"{actual_weight_kg} kg"
            details["Actual/IBW_ratio"] = f"{weight_ratio:.1%}" if weight_ratio else "N/A"
            if abw is not None:
                details["Adjusted_body_weight"] = f"{abw} kg (for drug dosing)"

        return ScoreResult(
            value=ibw,
            unit=Unit.KG,
            interpretation=interpretation,
            references=list(self._get_references()),
            tool_id=self.tool_id,
            tool_name=self.metadata.name,
            raw_inputs={
                "height_cm": height_cm,
                "sex": sex,
                "actual_weight_kg": actual_weight_kg,
                "delivered_tidal_volume_ml": delivered_tidal_volume_ml,
            },
            calculation_details=details,
            formula_used=f"IBW ({'male' if sex == 'male' else 'female'}) = {50 if sex == 'male' else 45.5} + 2.3 × (height_inches - 60)",
        )

    def _interpret_ibw(
        self,
        ibw: float,
        actual_weight: Optional[float],
        abw: Optional[float],
        weight_ratio: Optional[float],
        tv_low: int,
        tv_high: int,
        sex: str,
    ) -> Interpretation:
        """Generate interpretation and recommendations."""

        summary = f"Ideal Body Weight: {ibw} kg"

        if actual_weight is not None and weight_ratio is not None:
            if weight_ratio > 1.3:
                severity = Severity.MODERATE
                risk_level = RiskLevel.INTERMEDIATE
                weight_status = "significantly above IBW (obese)"
                detail = (
                    f"Actual weight is {weight_ratio:.0%} of IBW. Use adjusted body weight (ABW = {abw} kg) for aminoglycosides and some chemotherapy dosing."
                )
            elif weight_ratio > 1.2:
                severity = Severity.MILD
                risk_level = RiskLevel.LOW
                weight_status = "above IBW"
                detail = f"Actual weight is {weight_ratio:.0%} of IBW. Consider adjusted body weight for drug dosing."
            elif weight_ratio < 0.8:
                severity = Severity.MILD
                risk_level = RiskLevel.LOW
                weight_status = "below IBW (underweight)"
                detail = f"Actual weight is {weight_ratio:.0%} of IBW. Consider nutritional assessment."
            else:
                severity = Severity.NORMAL
                risk_level = RiskLevel.LOW
                weight_status = "near IBW"
                detail = f"Actual weight is {weight_ratio:.0%} of IBW, which is within normal range."
            summary = f"IBW: {ibw} kg, Actual: {actual_weight} kg ({weight_status})"
        else:
            severity = Severity.NORMAL
            risk_level = RiskLevel.LOW
            detail = f"IBW calculated using Devine formula for {sex}."

        recommendations = [
            f"Arithmetic reference only: 6–8 mL per predicted kg corresponds to {tv_low}–{tv_high} mL.",
            "Review delivered volume and measured mechanics separately. Weight alone does not establish a ventilator or drug setting.",
        ]

        warnings = []
        if ibw < 30:
            warnings.append("⚠️ Very low IBW - verify height measurement")

        return Interpretation(
            summary=summary,
            detail=detail,
            severity=severity,
            risk_level=risk_level,
            recommendations=tuple(recommendations),
            warnings=tuple(warnings),
            next_steps=("Verify adult equation applicability, measured height and the units of any recorded tidal volume.",),
        )

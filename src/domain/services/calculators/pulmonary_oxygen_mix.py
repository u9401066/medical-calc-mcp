"""Two-stream pulmonary oxygen content balance for synchronized adult research inputs."""

from decimal import Decimal
from typing import Any, Literal

from ...entities.score_result import ScoreResult
from ...entities.tool_metadata import ToolMetadata
from ...value_objects.interpretation import Interpretation
from ...value_objects.reference import Reference
from ...value_objects.tool_keys import ClinicalContext, HighLevelKey, LowLevelKey, Specialty
from ...value_objects.units import Unit
from ..base import BaseCalculator
from .regional_fick_oxygen import oxygen_flux

BASIS = "synchronized_two_stream"
CONTENT = Unit.ML_STPD_DL.value
MEASUREMENTS = {
    "flow_l_min": (1e-6, 50, "L/min", "Positive total flow through the mixer, common to both sides. No recirculation or storage."),
    "shunt_fraction": (0, 1, "fraction", "Assumed fraction of total flow bypassing exchange, from 0 to 1."),
    "capillary_ml_dl": (1e-6, 50, CONTENT, "End-capillary blood oxygen content of the exchanging stream, including bound and dissolved oxygen."),
    "venous_ml_dl": (0, 50, CONTENT, "Mixed venous blood oxygen content entering the bypass stream."),
    "arterial_ml_dl": (1e-6, 50, CONTENT, "Arterial blood oxygen content at the outlet on the same basis. No saturation or pressure proxies."),
    "resolution_ml_dl": (1e-6, 50, CONTENT, "Prespecified minimum resolvable end-capillary minus mixed venous content difference."),
}
FIELDS = [*MEASUREMENTS, "basis"]


MIX_REFERENCE = Reference(
    citation="Raimondi Cominesi D, Forcione M, Pozzi M, et al. Pulmonary shunt in critical care: a practical approach with clinical scenarios. J Anesth Analg Crit Care. 2024;4:18. Equations 12, 15 and 20.",
    doi="10.1186/s44158-024-00147-5",
    pmid="38449055",
    pmcid="PMC10916277",
    year=2024,
    level_of_evidence="Physiology review",
)


def mixed_content(capillary: Decimal, venous: Decimal, bypass: Decimal) -> Decimal:
    return capillary - bypass * (capillary - venous)


def effective_shunt(capillary: Decimal, venous: Decimal, arterial: Decimal, resolution: Decimal) -> tuple[str, float | None]:
    if not venous <= arterial <= capillary:
        return "incompatible_contents", None
    if capillary - venous <= resolution:
        return "unresolved_gradient", None
    return "identified", float((capillary - arterial) / (capillary - venous))


class PulmonaryOxygenMixCalculator(BaseCalculator):
    """Supply blood oxygen contents on one convention, with no implicit haemoglobin or saturation imputation."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            low_level=LowLevelKey(
                tool_id="pulmonary_oxygen_mix",
                name="Two-stream pulmonary oxygen mixing and effective shunt",
                purpose="Check flow-weighted arterial oxygen content, delivery and the inverse effective shunt fraction in a synchronized two-stream balance.",
                input_params=list(FIELDS),
                output_type="Predicted arterial oxygen content (mL STPD/dL), residual, effective shunt when identifiable, oxygen delivery and extraction fraction",
            ),
            high_level=HighLevelKey(
                specialties=(Specialty.PULMONOLOGY, Specialty.ANESTHESIOLOGY, Specialty.CRITICAL_CARE),
                clinical_contexts=(ClinicalContext.PHYSIOLOGIC, ClinicalContext.MONITORING),
                conditions=("Synchronized pulmonary oxygen content balance",),
                clinical_questions=("Does the proposed bypass fraction reproduce the outlet oxygen content under a two-stream model?",),
                keywords=("shunt", "venous admixture", "oxygen content", "DO2", "肺內分流", "氧輸送"),
            ),
            references=(MIX_REFERENCE,),
            validation_status="needs_review",
        )

    def get_input_schema(self) -> dict[str, Any]:
        properties: dict[str, Any] = {
            key: dict(type="number", minimum=low, maximum=high, unit=unit, description=description, required=True)
            for key, (low, high, unit, description) in MEASUREMENTS.items()
        }
        properties["basis"] = dict(
            type="string",
            enum=[BASIS],
            required=True,
            description="Confirm common reference, co-timed streams and no storage at the mixer. For transient simulations use the immediate outlet.",
        )
        return {**super().get_input_schema(), "properties": properties, "additionalProperties": False}

    def calculate(
        self,
        flow_l_min: float,
        shunt_fraction: float,
        capillary_ml_dl: float,
        venous_ml_dl: float,
        arterial_ml_dl: float,
        resolution_ml_dl: float,
        basis: Literal["synchronized_two_stream"],
    ) -> ScoreResult:
        if basis != BASIS:
            raise ValueError("Confirm synchronized blood contents at a two-stream mixer without storage.")
        raw = dict(
            flow_l_min=flow_l_min,
            shunt_fraction=shunt_fraction,
            capillary_ml_dl=capillary_ml_dl,
            venous_ml_dl=venous_ml_dl,
            arterial_ml_dl=arterial_ml_dl,
            resolution_ml_dl=resolution_ml_dl,
        )
        for key, value in raw.items():
            low, high, unit, _ = MEASUREMENTS[key]
            if type(value) not in (int, float) or not low <= value <= high:
                raise ValueError(f"{key} must be a finite number from {low} to {high} {unit}.")
        flow, shunt, capillary, venous, arterial, resolution = (Decimal(str(raw[k])) for k in MEASUREMENTS)
        if venous > capillary:
            raise ValueError("Mixed venous oxygen content exceeds end-capillary content. Review streams and timing.")
        gradient = capillary - venous
        predicted = mixed_content(capillary, venous, shunt)
        status, inferred = effective_shunt(capillary, venous, arterial, resolution)
        return ScoreResult(
            tool_id=self.tool_id,
            tool_name=self.name,
            value=float(predicted),
            unit=Unit.ML_STPD_DL,
            raw_inputs={**raw, "basis": basis},
            formula_used="(1 − shunt_fraction) × capillary_ml_dl + shunt_fraction × venous_ml_dl",
            calculation_details={
                "inverse_status": status,
                "inferred_shunt_fraction": inferred,
                "gradient_ml_dl": float(gradient),
                "residual_ml_dl": float(arterial - predicted),
                "delivery_ml_min": float(oxygen_flux(flow, arterial)),
                "predicted_delivery_ml_min": float(oxygen_flux(flow, predicted)),
                "extraction_fraction": float((arterial - venous) / arterial) if arterial >= venous else None,
            },
            interpretation=Interpretation(
                summary=f"Two-stream arterial oxygen content prediction. Inverse status is {status}.",
                detail="Residual is supplied minus predicted content. Delivery assumes the same flow in L/min. Extraction is the arterial to mixed venous difference divided by arterial content.",
                warnings=(
                    "The inverse quantifies effective admixture under these assumptions. It cannot establish an anatomical shunt, pulmonary oedema or the cause of hypoxaemia.",
                    "A recomputed outlet cannot independently validate the model. Extraction does not measure demand or tissue injury. Account for transit and storage before interpreting systemic values.",
                ),
            ),
            references=list(self.references),
        )

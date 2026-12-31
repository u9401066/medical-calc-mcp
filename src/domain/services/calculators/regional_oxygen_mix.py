"""Oxygen conservation across simultaneous pulmonary beds before venous residence."""

from decimal import Decimal, localcontext
from typing import Any, Literal

from ...entities.score_result import ScoreResult
from ...entities.tool_metadata import ToolMetadata
from ...value_objects.interpretation import Interpretation
from ...value_objects.tool_keys import ClinicalContext, HighLevelKey, LowLevelKey, Specialty
from ...value_objects.units import Unit
from ..base import BaseCalculator
from .pulmonary_oxygen_mix import CONTENT, MIX_REFERENCE, effective_shunt, mixed_content
from .regional_fick_oxygen import oxygen_flux

BASIS = "synchronized_regional_volumes"
SCALARS = {
    "seconds": (0.001, 86400, "s", "Shared crossing interval. Each regional content must be weighted by the volume of the corresponding stream."),
    "venous_ml_dl": (0, 50, CONTENT, "Common mixed venous donor at the bed inlet and at each bypass."),
    "ideal_capillary_ml_dl": (1e-6, 50, CONTENT, "Explicit ideal reference for effective admixture. Record the reference construction separately."),
    "resolution_ml_dl": (1e-6, 50, CONTENT, "Minimum resolvable reference minus venous difference."),
}
VECTORS = {
    "bed_ml": (12000, "mL", "Blood through each region, including its bypass volume."),
    "bypass_fraction": (1, "fraction", "Fraction of each bed volume bypassing exchange, from zero to one."),
    "capillary_ml_dl": (50, CONTENT, "Each exchanging outlet before bypass. Null is permitted only with zero exchanging volume."),
}
REGIONAL_FIELDS = [*SCALARS, *VECTORS, "basis"]
MAX_BEDS = 32


def _number(x: float | None, low: float, high: float, key: str) -> Decimal:
    if type(x) not in (int, float) or not low <= x <= high:
        raise ValueError(f"Require a finite {key} in [{low}, {high}].")
    return Decimal(str(x))


class RegionalOxygenMixCalculator(BaseCalculator):
    """Keep geometric bypass, reference-based admixture and mixed arterial content distinct."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            low_level=LowLevelKey(
                tool_id="regional_oxygen_mix",
                name="Regional pulmonary oxygen mixing by crossing volume",
                purpose="Combine parallel end-capillary outlets and their bypasses. Compare supplied bypass with effective shunt under a declared reference.",
                input_params=list(REGIONAL_FIELDS),
                output_type="Mixed oxygen content (mL STPD/dL), bypass and effective fractions, oxygen transfer and delivery",
            ),
            high_level=HighLevelKey(
                specialties=(Specialty.PULMONOLOGY, Specialty.ANESTHESIOLOGY, Specialty.CRITICAL_CARE),
                clinical_contexts=(ClinicalContext.PHYSIOLOGIC, ClinicalContext.MONITORING),
                conditions=("Heterogeneous pulmonary gas exchange",),
                clinical_questions=("Can different regional oxygen contents produce an effective shunt larger than the supplied bypass?",),
                keywords=("venous admixture", "V/Q", "effective shunt", "氧交換", "肺區分流"),
            ),
            references=(MIX_REFERENCE,),
            validation_status="needs_review",
        )

    def get_input_schema(self) -> dict[str, Any]:
        properties: dict[str, Any] = {
            key: dict(type="number", minimum=lo, maximum=hi, unit=unit, description=desc, required=True) for key, (lo, hi, unit, desc) in SCALARS.items()
        }
        for key, (high, unit, desc) in VECTORS.items():
            properties[key] = dict(
                type="array",
                minItems=1,
                maxItems=MAX_BEDS,
                required=True,
                unit=unit,
                description=desc,
                items=dict(type=["number", "null"] if key == "capillary_ml_dl" else "number", minimum=0, maximum=high),
            )
        properties["basis"] = dict(
            type="string", enum=[BASIS], required=True, description="Matched parallel beds in the same window and common venous donor. No downstream storage."
        )
        return {**super().get_input_schema(), "properties": properties, "additionalProperties": False}

    def calculate(
        self,
        seconds: float,
        venous_ml_dl: float,
        ideal_capillary_ml_dl: float,
        resolution_ml_dl: float,
        bed_ml: list[float],
        bypass_fraction: list[float],
        capillary_ml_dl: list[float | None],
        basis: Literal["synchronized_regional_volumes"],
    ) -> ScoreResult:
        arrays = (bed_ml, bypass_fraction, capillary_ml_dl)
        if basis != BASIS or any(type(a) is not list or not 1 <= len(a) <= MAX_BEDS for a in arrays) or len({len(a) for a in arrays}) != 1:
            raise ValueError("Require 1 to 32 synchronized regional volumes, bypass fractions and end-capillary contents.")
        scalars = dict(seconds=seconds, venous_ml_dl=venous_ml_dl, ideal_capillary_ml_dl=ideal_capillary_ml_dl, resolution_ml_dl=resolution_ml_dl)
        duration, venous, ideal, resolution = (_number(scalars[k], lo, hi, k) for k, (lo, hi, _, _) in SCALARS.items())
        with localcontext() as ctx:
            ctx.prec = 80
            total = skipped = volume_content = Decimal(0)
            outlets: list[float | None] = []
            for v, b, c in zip(*arrays, strict=True):
                volume = _number(v, 0, VECTORS["bed_ml"][0], "bed_ml")
                bypass = _number(b, 0, 1, "bypass_fraction")
                if c is None and volume > 0 and bypass < 1:
                    raise ValueError("Missing end-capillary content in a perfused exchanging bed.")
                if c is None or bypass == 1 or not volume:
                    if c is not None:
                        _number(c, 0, 50, "capillary_ml_dl")
                    outlet = venous
                else:
                    outlet = mixed_content(_number(c, 0, 50, "capillary_ml_dl"), venous, bypass)
                outlets.append(float(outlet) if volume else None)
                total += volume
                skipped += volume * bypass
                volume_content += volume * outlet
            if not total:
                raise ValueError("No crossing blood volume. Outlet content and bypass are undefined.")
            arterial = volume_content / total
            flow = total * 60 / (1000 * duration)
            status, effective = effective_shunt(ideal, venous, arterial, resolution)
            return ScoreResult(
                tool_id=self.tool_id,
                tool_name=self.name,
                value=float(arterial),
                unit=Unit.ML_STPD_DL,
                raw_inputs={**scalars, "basis": basis, "bed_ml": bed_ml, "bypass_fraction": bypass_fraction, "capillary_ml_dl": capillary_ml_dl},
                formula_used="Σ Vᵢ [(1 − sᵢ) Ccᵢ + sᵢ Cv] / Σ Vᵢ",
                calculation_details={
                    "actual_bypass_fraction": float(skipped / total),
                    "effective_shunt_fraction": effective,
                    "inverse_status": status,
                    "regional_outlet_ml_dl": outlets,
                    "oxygen_uptake_ml": float((volume_content - total * venous) / 100),
                    "delivery_ml_min": float(oxygen_flux(flow, arterial)),
                    "flow_l_min": float(flow),
                },
                interpretation=Interpretation(
                    summary=f"Flow-weighted oxygen content at the common outlet. Effective shunt status is {status}.",
                    detail="Each regional bypass is counted once. Oxygen uptake is a signed volume over the interval. Oxygen delivery is the outlet flux per minute.",
                    warnings=(
                        "Actual bypass here means the fraction specified by the input streams. Effective shunt also depends on regional exchange and the chosen ideal content.",
                        "A branch with low oxygen content can reflect low ventilation relative to perfusion or other limitations. These inputs cannot identify a cause or establish clinical validity.",
                    ),
                ),
                references=list(self.references),
            )

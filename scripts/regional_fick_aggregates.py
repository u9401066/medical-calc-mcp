"""Check two product identities against a fixed published table. No venous mean is imputed."""

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from src.domain.services.calculators.regional_fick_oxygen import oxygen_flux

SOURCE = Path(__file__).resolve().parents[1] / "examples" / "koep-2025-table-a1.json"


def contrast(product: Decimal, x: list[Decimal], y: list[Decimal], reported: Decimal, reporting_step: Decimal, n: int) -> dict[str, float | bool]:
    """Compare rounded positive means with E[XY]/100. SE interpretation is conditional."""
    # Both products in this table pair a whole-number column with a one-decimal column.
    dx, dy = Decimal("0.5"), Decimal("0.05")
    rounding = (dx * y[0] + dy * x[0] + dx * dy) / 100 + reporting_step / 2
    # Only if SE = sample SD / sqrt(n) for the same raw paired subjects:
    # |E[XY] - E[X]E[Y]| <= (n - 1) / n * sd_x * sd_y.
    sensitivity = rounding + (n - 1) * (x[1] + dx) * (y[1] + dy) / 100
    error = abs(product - reported)
    return {
        "product_ml_min": float(product),
        "reported_ml_min": float(reported),
        "absolute_gap_ml_min": float(error),
        "rounding_bound_ml_min": float(rounding),
        "exceeds_rounding": error > rounding,
        "conditional_bound_ml_min": float(sensitivity),
        "exceeds_conditional_bound": error > sensitivity,
    }


def review() -> dict[str, Any]:
    data = json.loads(SOURCE.read_text(encoding="utf-8"), parse_int=Decimal, parse_float=Decimal)
    rows = []
    for condition, n, _, flow, content, delivery, extraction, consumption in data["rows"]:
        rows.append(
            {
                "condition": condition,
                "delivery": contrast(oxygen_flux(flow[0] / 1000, content[0]), flow, content, delivery[0], Decimal(1), int(n)),
                "uptake": contrast(delivery[0] * extraction[0] / 100, delivery, extraction, consumption[0], Decimal("0.1"), int(n)),
            }
        )
    return {
        "doi": data["doi"],
        "table": "A1",
        "scope": "published-group-means",
        "rows": rows,
        "limits": [
            "Descriptive human group products only. A mean of products need not equal a product of means.",
            "The covariance bound assumes raw paired means and SE = sample SD / sqrt(n). The table alone does not establish that assumption.",
            "No matched venous content mean, individual validation, independent measurement of derived fluxes, prediction or injury endpoint.",
        ],
    }


if __name__ == "__main__":
    print(json.dumps(review(), ensure_ascii=False, allow_nan=False))

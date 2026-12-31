"""Independent arithmetic for the R23 synthetic partition hypothesis, outside the clinical registry."""

from decimal import Decimal, localcontext

# Numeric domains of the synthetic study. All concentrations use micrograms/mL.
BOUNDS = {
    "wholeUgMl": (0, 35),
    "hct": (Decimal("0.2"), Decimal("0.5")),
    "albuminGdl": (2, 5),
    "capacityPerGdl": (50, 100),
    "kdUgMl": (2, 6),
    "redCellPartition": (12, 36),
}


def _number(row: dict[str, object], key: str) -> Decimal:
    raw = row[key]
    if type(raw) not in (int, float, Decimal):
        raise ValueError(f"Expected a number for {key}")
    value = Decimal(str(raw))
    low, high = BOUNDS[key]
    if not value.is_finite() or not low <= value <= high:
        raise ValueError(f"Outside the R23 domain for {key}")
    if value and float(value) == 0:
        raise ValueError("Concentration is too small for the floating-point readback")
    return value


def check_partition(row: dict[str, object]) -> dict[str, float]:
    """Solve using monotonicity, without the circuit's quadratic root or any patient defaults."""
    if not isinstance(row, dict) or row.keys() != BOUNDS.keys():
        raise ValueError("Supply exactly the six R23 partition fields")

    with localcontext() as ctx:
        ctx.prec = 48
        whole = _number(row, "wholeUgMl")
        hct = _number(row, "hct")
        albumin = _number(row, "albuminGdl")
        capacity = _number(row, "capacityPerGdl")
        kd = _number(row, "kdUgMl")
        ratio = _number(row, "redCellPartition")
        plasma = 1 - hct

        def components(free: Decimal) -> tuple[Decimal, Decimal, Decimal]:
            return plasma * free, plasma * albumin * capacity * free / (kd + free), hct * ratio * free

        # The sum starts at zero. The unbound term alone reaches the total
        # at the upper endpoint. All three terms are strictly increasing.
        low, high = Decimal(0), whole / plasma
        for _ in range(128):
            mid = (low + high) / 2
            if sum(components(mid)) > whole:
                high = mid
            else:
                low = mid
        free = (low + high) / 2
        free_blood, bound, cells = components(free)
        if whole and float(free_blood) == 0:
            raise ValueError("Positive free amount would underflow to zero")
        return {
            "freeUgMl": float(free),
            "freeBloodUgMl": float(free_blood),
            "albuminBoundUgMl": float(bound),
            "redCellUgMl": float(cells),
        }

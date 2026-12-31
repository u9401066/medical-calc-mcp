"""Volume accounting for the synthetic R24 two-store circulation, outside the clinical registry."""

from decimal import Decimal, localcontext

FIELDS = {"seconds", "arterialMl", "venousMl", "urineMl", "filteredMl", "replacementMl"}


def _snapshot(data: object) -> dict[str, Decimal]:
    if not isinstance(data, dict) or data.keys() != FIELDS:
        raise ValueError("Expected the six R24 snapshot fields")
    result = {}
    for key, raw in data.items():
        if type(raw) not in (int, float, Decimal):
            raise ValueError("Expected numeric seconds and volumes")
        x = Decimal(str(raw))
        if not x.is_finite() or not 0 <= x <= 100_000:
            raise ValueError("Outside the R24 volume domain")
        # Keep bounded precision so subtraction preserves small differences
        # between decimal counters. Reject implausibly fine synthetic inputs.
        if len(x.as_tuple().digits) > 32 or (x and x.adjusted() < -32):
            raise ValueError("Unsupported counter precision")
        result[key] = x
    seconds = result["seconds"]
    if seconds > 300 or (seconds * 4) % 1:
        raise ValueError("Use a 0.25-second R24 boundary in the first 300 seconds")
    if result["urineMl"] > result["filteredMl"]:
        raise ValueError("Urine cannot exceed filtration in this model")
    return result


def check_renal_window(row: object) -> dict[str, float]:
    """Difference cumulative counters before rate conversion. Expose imbalances rather than correcting them."""
    if not isinstance(row, dict) or row.keys() != {"start", "end"}:
        raise ValueError("Expected start and end of one synthetic window")
    with localcontext() as ctx:
        ctx.prec = 80
        start, end = _snapshot(row["start"]), _snapshot(row["end"])
        change = {name: end[name] - start[name] for name in FIELDS}
        duration = change["seconds"]
        urine, filtered, replacement = change["urineMl"], change["filteredMl"], change["replacementMl"]
        if duration <= 0 or replacement < 0 or not 0 <= urine <= filtered:
            raise ValueError("Check the clock, cumulative counters and filtration before computing a rate")
        # Filtration is internal. Only excreted urine net of replacement
        # changes the total volume of both circulating stores.
        residual = change["arterialMl"] + change["venousMl"] + urine - replacement
        return {
            "seconds": float(duration),
            "filteredMl": float(filtered),
            "urineMl": float(urine),
            "returnedMl": float(filtered - urine),
            "meanGfrMlMin": float(filtered * 60 / duration),
            "meanUrineMlMin": float(urine * 60 / duration),
            "volumeResidualMl": float(residual),
            "replacementMl": float(replacement),
        }

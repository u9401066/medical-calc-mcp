"""Independent R23 blood/plasma volume basis and provenance checks."""

import json
from typing import Any

import pytest

from scripts.blood_partition_readback import readback
from src.domain.services.blood_partition import check_partition

# F = 1, H = .5, albumin capacity = 100 and KD = 4.
# Per mL of blood, 0.5 free + 10 albumin-bound + 6 RBC = 16.5.
ROW = dict(wholeUgMl=16.5, hct=0.5, albuminGdl=2, capacityPerGdl=50, kdUgMl=4, redCellPartition=12)


def test_observed_total_is_insufficient() -> None:
    first, second, zero = readback(json.dumps([ROW, ROW | {"albuminGdl": 4}, ROW | {"wholeUgMl": 0}]).encode())
    assert first == dict(freeUgMl=1, freeBloodUgMl=0.5, albuminBoundUgMl=10, redCellUgMl=6)
    assert 0 < second["freeUgMl"] < 1
    assert sum(second[k] for k in ("freeBloodUgMl", "albuminBoundUgMl", "redCellUgMl")) == pytest.approx(16.5, abs=1e-12)
    assert set(zero.values()) == {0}


def test_bounded_round_trip() -> None:
    for total in (1e-10, 35):
        out = check_partition(ROW | {"wholeUgMl": total, "hct": 0.2, "albuminGdl": 5, "kdUgMl": 6, "redCellPartition": 36, "capacityPerGdl": 100})
        f = out["freeUgMl"]
        assert 0.8 * (f + 500 * f / (6 + f)) + 0.2 * 36 * f == pytest.approx(total, rel=1e-14, abs=0)


@pytest.mark.parametrize("bad", [False, None, -1, 35.01, "0", float("inf"), float("nan")])
def test_reject_invalid_concentration(bad: object) -> None:
    with pytest.raises(ValueError):
        check_partition(ROW | {"wholeUgMl": bad})


@pytest.mark.parametrize("raw", [b"{}", b"[]", b"[null]", b'[{"hct":0.2,"hct":0.4}]', b" " * 1048577])
def test_reject_invalid_batch(raw: bytes) -> None:
    with pytest.raises(ValueError):
        readback(raw)


@pytest.mark.parametrize("value", [b"1e-400", b"5e-324", b"-1e-500", b"35.00000000000000001"])
def test_do_not_round_invalid_totals_into_range(value: bytes) -> None:
    with pytest.raises(ValueError):
        readback(json.dumps([ROW]).encode().replace(b"16.5", value))


def test_no_defaults_unknown_fields_or_partial_results() -> None:
    for row in [ROW | {"dose": 5}, ROW | {"hct": 40}, {k: v for k, v in ROW.items() if k != "albuminGdl"}]:
        with pytest.raises(ValueError):
            readback(json.dumps([ROW, row]).encode())


def test_previously_unclassified_readbacks_have_identified_sources(registry: Any) -> None:
    ids = {"hydraulic_power_window", "pulmonary_oxygen_mix", "regional_fick_oxygen", "regional_oxygen_mix", "timed_urine_output", "weir_calorimetry"}
    covered = {tool.tool_id: tool for tool in registry.list_all() if tool.tool_id in ids}
    assert set(covered) == ids
    for tool in covered.values():
        assert tool.formula_source_type == "derived"
        assert any(ref.doi or ref.pmid for ref in tool.references)

"""Only the synthetic two-store simulation has this renal bookkeeping boundary."""

import json

import pytest

from scripts.renal_window_readback import readback
from src.domain.services.renal_window import check_renal_window

START = dict(seconds=5, arterialMl=1010, venousMl=3990, filteredMl=11, urineMl=0.15, replacementMl=0)
END = dict(seconds=10, arterialMl=980, venousMl=4019.9, filteredMl=21, urineMl=0.25, replacementMl=0)
PAIR = dict(start=START, end=END)


def test_mean_rate_excludes_recovered_filtrate_from_loss() -> None:
    assert check_renal_window(PAIR) == dict(
        seconds=5, filteredMl=10, urineMl=0.1, returnedMl=9.9, meanGfrMlMin=120, meanUrineMlMin=1.2, volumeResidualMl=0, replacementMl=0
    )


def test_replacement_is_external_and_unexplained_losses_are_retained() -> None:
    fixed = dict(end=END | dict(replacementMl=0.1, venousMl=4020), start=START)
    wrong = dict(end=END | dict(venousMl=4010), start=START)
    first, second = readback(json.dumps([fixed, wrong]).encode())
    assert first["replacementMl"] == 0.1
    assert first["volumeResidualMl"] == 0
    assert second["volumeResidualMl"] == -9.9


def test_dry_step_and_elapsed_time() -> None:
    dry = check_renal_window(dict(start=START, end=START | dict(seconds=5.25, filteredMl=11.5)))
    assert dry["meanGfrMlMin"] == 120
    assert dry["meanUrineMlMin"] == 0
    assert dry["returnedMl"] == 0.5


@pytest.mark.parametrize(
    "patch",
    [
        {"seconds": False},
        {"seconds": 5},
        {"seconds": 4.75},
        {"seconds": 10.1},
        {"seconds": 301},
        {"arterialMl": -1},
        {"urineMl": 0.1},
        {"urineMl": 10.16},
        {"filteredMl": 10},
        {"filteredMl": None},
        {"venousMl": "1000"},
        {"replacementMl": float("inf")},
        {"urineMl": float("nan")},
        {"extra": 1},
    ],
)
def test_reject_invalid_counter_or_timing(patch: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        readback(json.dumps([PAIR, dict(start=START, end=END | patch)]).encode())


@pytest.mark.parametrize("raw", [b"{}", b"[]", b"[null]", b'[{"start":{},"start":{}}]', b" " * 1048577, b"[0" + b",0" * 2048 + b"]"])
def test_ambiguous_or_invalid_batch_is_not_partially_processed(raw: bytes) -> None:
    with pytest.raises(ValueError):
        readback(raw)


def test_missing_fields_and_precision_are_not_defaults() -> None:
    for raw in (json.dumps([PAIR]).encode().replace(b"4019.9", b"1e-400"), json.dumps([PAIR]).encode().replace(b'"seconds": 5, ', b"")):
        with pytest.raises(ValueError):
            readback(raw)

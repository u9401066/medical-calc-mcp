"""REST preserves interval and bypass units and refuses missing exchanging streams."""

import json
from pathlib import Path
from typing import Any


def test_regional_oxygen_rest(test_client: Any) -> None:
    url = "/api/v1/calculate/regional_oxygen_mix"
    case = json.loads(Path("examples/regional-oxygen-mix.json").read_text())[-1]
    reply = test_client.post(url, json={"params": case}).json()
    assert reply["success"] and reply["result"]["unit"] == "mL STPD/dL"
    assert reply["result"]["value"] == 18.5
    for patch in ({"bed_ml": [0, 0]}, {"bypass_fraction": [0, 1.1]}, {"capillary_ml_dl": [None, 16]}):
        failure = test_client.post(url, json={"params": case | patch}).json()
        assert not failure["success"] and failure.get("result") is None

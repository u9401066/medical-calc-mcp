"""Transport parity for the collection-only tool."""

from typing import Any


def test_timed_collection_rest(test_client: Any) -> None:
    bag = dict(start_ml=120, end_ml=45, emptied_ml=300, window_seconds=10800, weight_kg=75, basis="complete_uncontaminated_collection")
    endpoint = "/api/v1/calculate/timed_urine_output"
    result = test_client.post(endpoint, json={"params": bag})
    assert result.status_code == 200
    assert result.json()["success"] is True
    assert result.json()["result"]["value"] == 1
    assert result.json()["result"]["unit"] == "mL/kg/h"
    invalid = test_client.post(endpoint, json={"params": bag | {"basis": "incomplete"}})
    # Calculation failures use the application envelope even when HTTP succeeds.
    assert invalid.status_code == 200
    assert invalid.json()["success"] is False and invalid.json()["error"]
    assert invalid.json().get("result") is None

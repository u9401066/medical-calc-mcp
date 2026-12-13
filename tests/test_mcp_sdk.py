"""Local SDK boundary checks. No external server or patient data."""

from unittest.mock import patch

import pytest
from mcp import Client
from starlette.testclient import TestClient

from src.infrastructure.mcp.config import McpServerConfig
from src.infrastructure.mcp.server import MedicalCalculatorServer


async def test_sdk_discovery_and_execution() -> None:
    async with Client(MedicalCalculatorServer().mcp) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
        assert "ctx" not in tools["calculate"].input_schema["properties"]
        assert (await client.list_prompts()).prompts
        assert (await client.list_resources()).resources
        result = await client.call_tool("calculate", {"tool_id": "shock_index", "params": {"heart_rate": 80, "systolic_bp": 100}})
        assert not result.is_error
        assert "0.8" in str(result.structured_content)


@pytest.mark.parametrize("transport,path", [("http", "/mcp"), ("sse", "/sse")])
def test_network_transport(transport: str, path: str) -> None:
    server = MedicalCalculatorServer(McpServerConfig(host="127.0.0.1", port=9321))
    with patch("uvicorn.run") as serve:
        server.run(transport, ssl_keyfile="key", ssl_certfile="cert")
    app = serve.call_args.args[0]
    assert serve.call_args.kwargs == {"host": "127.0.0.1", "port": 9321, "ssl_keyfile": "key", "ssl_certfile": "cert"}
    assert path in {route.path for route in app.routes}
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code in (200, 503)


def test_stdio_and_incomplete_tls() -> None:
    server = MedicalCalculatorServer()
    with patch.object(server.mcp, "run") as run:
        server.run()
        run.assert_called_once_with(transport="stdio")
    with pytest.raises(ValueError, match="TLS"):
        server.run("http", ssl_keyfile="key")

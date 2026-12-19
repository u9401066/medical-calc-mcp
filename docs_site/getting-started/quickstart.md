# Quick Start

Get up and running with Medical-Calc-MCP in minutes.

## Architecture and workflow

**Choose a local interface**

```mermaid
flowchart LR
    N1["Local environment"] --> N2["MCP server"] --> N3["Tool call"]
    N1 --> N4["REST server"] --> N5["HTTP response"]
```

**First calculation**

```mermaid
flowchart LR
    N1["Install the package"] --> N2["Discover calculate"] --> N3["Supply parameters"] --> N4["Inspect structured output"]
```

### Example output

An in-process MCP client calls calculate with synthetic inputs of 80 bpm and 100 mmHg. The returned shock index is 0.8.

![An in-process MCP client calls calculate with synthetic inputs of 80 bpm and 100 mmHg](../assets/screenshots/sdk.png)

An in-process HTTP request returns a Glasgow Coma Scale score of 15 for the synthetic inputs 4, 5 and 6.

![An in-process HTTP request returns a Glasgow Coma Scale score of 15 for the synthetic inputs 4, 5 and 6.](../assets/screenshots/api.png)

## Prerequisites

- Python 3.12+
- [uv](https://github.com/astral-sh/uv) (recommended) or pip

## Installation

### Option 1: Clone Repository

```bash
git clone https://github.com/u9401066/medical-calc-mcp.git
cd medical-calc-mcp
uv sync
```

### Option 2: Docker

```bash
docker pull ghcr.io/u9401066/medical-calc-mcp:latest
```

## Running the Server

### MCP Mode (for AI Agents)

```bash
uv run python -m src.main
```

### REST API Mode

```bash
uv run python -m src.rest_server
```

Server runs at `http://localhost:8000`

## Your First Calculation

### Using MCP Tools

Once connected to an AI agent, you can use natural language:

> "Calculate the CKD-EPI eGFR for a 65-year-old male with creatinine 1.2 mg/dL"

### Using REST API

```bash
curl -X POST http://localhost:8000/api/v1/calculate/ckd_epi_2021 \
  -H "Content-Type: application/json" \
  -d '{"serum_creatinine": 1.2, "age": 65, "sex": "male"}'
```

## Next Steps

- [Installation Details](installation.md) - Advanced setup options
- [Configuration](configuration.md) - Environment variables
- [Calculator Reference](../calculators/index.md) - Browse all 155 calculators

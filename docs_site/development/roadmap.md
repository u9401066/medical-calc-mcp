# Roadmap

See the full [ROADMAP.md](https://github.com/u9401066/medical-calc-mcp/blob/main/ROADMAP.md) for detailed plans.

## Current Status (v1.6.2)

- ✅ 157 Medical Calculators
- Targeted local pre-commit checks
- ✅ MCP + REST API
- ✅ Docker support
- ✅ Security features (rate limiting, API key)
- ✅ Parameter matching with fuzzy search
- ✅ Boundary validation with literature citations

## Flow and volume calculations

**Where do the two cardiac output tools get their inputs?**

```mermaid
flowchart LR
    A["Measured interval integrals"] --> B["cardiac_output_window"]
    C["Signed sampled flow"] --> D["cardiac_output_trace"]
    B --> E["Domain result in L/min"]
    D --> E
```

**When can the agent report a result?**

```mermaid
flowchart LR
    I["Check time alignment and units"] --> J{"Data complete"}
    J -->|Yes| K["Choose net or forward volume"] --> L["Calculate and review limits"]
    J -->|No| M["Stop and obtain the missing input"]
```

## Completed Phases

| Phase | Specialty | Calculators |
|-------|-----------|-------------|
| 1-15 | Core specialties | 75 |
| 16-19 | Extended coverage | 8 |
| 20-23 | Oncology, Rheumatology | 11 |
| 24 | Psychiatry | 7 |
| 25 | Dermatology | 5 |
| 26 | Endocrinology | 5 |
| 27 | Urology | 4 |
| 28 | OB/GYN | 3 |
| 30 | Geriatrics | 6 |

## Planned Features

### 2026 Q1

- [ ] Clinical Knowledge Graph (tool relationships)
- [ ] PyPI package release
- [ ] Kubernetes deployment templates

### 2026 Q2

- [ ] Documentation site (you're looking at the preview!)
- [ ] i18n expansion (zh-CN, ja)
- [ ] More calculators (Ophthalmology, Rheumatology extended)

### 2026 Q3

- [x] MedCalc-Bench evaluation pipeline (script + sample dataset)
- [ ] CLI tool generator
- [ ] VS Code extension

## Research Direction

We're developing an academic framework:

> *"Medical-Calc-MCP: A Neuro-Symbolic Framework for Reliable Clinical Reasoning"*

Key contributions:
1. **Clinical Knowledge Graph**: Tool relationship hypergraph
2. **Parameter Slot Filling**: Semantic entity alignment ✅
3. **Literature-Based Constraints**: Evidence-based guardrails ✅

## Contributing

See [Contributing Guide](contributing.md) to help build the future of medical AI tools!

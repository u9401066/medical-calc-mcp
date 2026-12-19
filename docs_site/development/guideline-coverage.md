# Guideline Coverage

> Generated from the 2023-2025 guideline review and the live registry. Do not edit manually.
> Regenerate with `uv run python scripts/generate_tool_catalog_docs.py` (v1.6.2).

Current coverage tracks **66/66** guideline-recommended tools across **16** clinical domains.

**What does a coverage row count?**

```mermaid
flowchart LR
    A["Reviewed guideline table"] --> B["Entries per domain"]
    B --> C["Implemented and outstanding counts"]
    D["Calculator registry"] --> E["Tool IDs and publications"]
    C --> F["Check the mapping"]
    E --> F
```

**How do I check an entry before using it?**

```mermaid
flowchart TD
    A["Choose a guideline and year"] --> B{"Matching tool ID?"}
    B -->|No| C["Report a gap"]
    B -->|Yes| D{"Population and measurements suitable?"}
    D -->|No| E["Stop and review"]
    D -->|Yes| F["Check units and missing fields before calculation"]
```

Entries can recur across domains. A calculator can return multiple outputs. Phoenix and Phoenix-8 share one tool, and pSOFA has its own ID. Coverage measures implementation only.

## Coverage by Domain

| Domain | Implemented | Total | Coverage | Outstanding |
|--------|------------:|------:|---------:|-------------|
| Sepsis / Critical Care | 9 | 9 | 100% | - |
| Cardiovascular | 9 | 9 | 100% | - |
| GI Bleeding | 3 | 3 | 100% | - |
| Liver Disease | 6 | 6 | 100% | - |
| Kidney Disease | 2 | 2 | 100% | - |
| Respiratory / Pneumonia | 5 | 5 | 100% | - |
| Thromboembolism | 4 | 4 | 100% | - |
| Neurology | 7 | 7 | 100% | - |
| Anesthesiology | 6 | 6 | 100% | - |
| Trauma | 4 | 4 | 100% | - |
| Burns | 2 | 2 | 100% | - |
| Pediatrics | 3 | 3 | 100% | - |
| Oncology | 2 | 2 | 100% | - |
| Nutrition | 2 | 2 | 100% | - |
| Rheumatology | 1 | 1 | 100% | - |
| Osteoporosis | 1 | 1 | 100% | - |

## Source Documents

- [Website calculator catalog](../calculators/index.md)
- [2023-2025 detailed guideline review](../../docs/GUIDELINE_RECOMMENDED_TOOLS_2023_2025.md)
- [2020-2025 historical guideline review](../../docs/GUIDELINE_RECOMMENDED_TOOLS_2020_2025.md)

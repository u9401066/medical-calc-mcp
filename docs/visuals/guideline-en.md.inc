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

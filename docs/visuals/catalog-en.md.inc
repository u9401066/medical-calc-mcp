## Architecture and workflow

**Reading the registry**

```mermaid
flowchart LR
    N1["Registered calculator"] --> N2["Primary specialty"]
    N1 --> N3["Tool ID"] --> N4["Parameter schema"]
```

**Selecting a calculator**

```mermaid
flowchart LR
    N1["Choose a specialty"] --> N2["Look up a tool ID"] --> N3["Check the target population"] --> N4["Verify required inputs and units"]
```

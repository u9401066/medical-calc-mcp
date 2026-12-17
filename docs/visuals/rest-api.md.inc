## Architecture and workflow

**Request path**

```mermaid
flowchart LR
    N1["HTTP client"] --> N2["FastAPI route"] --> N3["Calculation use case"] --> N4["Domain calculator"]
```

**Review a response**

```mermaid
flowchart LR
    N1["Choose calculator"] --> N2["Send JSON parameters"] --> N3["Check HTTP status"] --> N4["Inspect value"]
```

### Example output

An in-process HTTP request returns a Glasgow Coma Scale score of 15 for the synthetic inputs 4, 5 and 6.

![An in-process HTTP request returns a Glasgow Coma Scale score of 15 for the synthetic inputs 4, 5 and 6.](../assets/screenshots/api.png)

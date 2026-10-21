# Architecture

Current design baseline: [technical design v0.1](technical/README.md), [requirements v0.2](requirements/README.md) and the [accepted decisions](decisions/README.md).

The implemented part is the reusable eDimension downloader and its English Windows portable entry. The complete desktop client, RAG and campus calendar are still planned; their diagrams describe the accepted direction, not completed functionality.

```mermaid
flowchart TB
    U[Student] --> D[eDimension downloader: implemented]
    U --> C[Electron / React client: planned]
    C --> P[Restricted preload IPC]
    P --> H[Local FastAPI / JSON / SSE: planned]
    H --> D
    D --> F[Private local course materials]
    H --> R[Parsing / metadata / lightweight RAG: planned]
    F --> R
    R --> E[Local embedding and retrieval]
    R --> M[User-configured model API]
    H --> S[SQLite business records]
    H --> I[Campus information and internal calendar: planned]
    I --> O[Outlook / eDimension / PDF sources]
    I --> X[Reviewed calendar and ICS export]
```

## Boundaries

- Reuse the same Python downloader SDK from the portable console and later desktop/backend callers. Multiple features should share one backend runtime.
- Use an application-owned Edge profile, normal user authentication and separate material/private-state directories. Edge password autofill and long-term session retention remain unverified.
- Keep browser calls on their owner worker. Concurrent attachment workers receive bounded request data, not browser objects. Coordinate authentication recovery and rate limits.
- Store source identity, versions, classification and learning records in the backend. Generate learning content on demand and retain evidence/citations. AnythingLLM is an optional adapter or comparison rather than the primary architecture.
- Outlook access requires separate delegated consent and school policy verification. Temporary email/PDF import is an accepted fallback. Candidate calendar information requires review; export ICS without writing an external calendar.
- Only question text and selected retrieved evidence go to the user's chosen model provider. Keep model keys, authentication state, private course data and runtime databases outside Git.
- Close-to-tray and explicit-exit behavior belong to the future desktop lifecycle. The current console's periodic scan requires explicit foreground start and stops when attention is needed.

Future cloud migration must reconsider identity, isolation, storage and local school connectors. It is not only an endpoint change. Evaluation thresholds are targets until measured; current downloader checks and their limits are in [verification](technical/verification/2026-10-19-edimension-v0.3.2-english.md).

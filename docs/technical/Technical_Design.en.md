# Unitflow Detailed Technical Design

English v0.1  16 October 2026

## 1 Goals and Agreed Technical Direction

This document is for the three-person Unitflow development team and its mentors. It explains the technologies needed for the three core capabilities, how the components work together, and how the existing Python tools can become a standalone Windows application. Product Requirements v0.2 is the requirements baseline. The current technical agreement adds decisions about installation, runtime behaviour, the calendar and AI processing. Other requirements marked P remain proposed product details. This design does not mean that every interaction has been approved.

The main design uses an Electron client with React and TypeScript, a local Python FastAPI backend, SQLite and lightweight RAG. Course files, learning records, email caches and the calendar stay on the student's computer by default. Selected text can be sent to the model API configured by the student. A future cloud edition can develop through the service interfaces.

### 1.1 Agreed Design Baseline

| Decision | Current agreement |
|---|---|
| Runtime location | The first version runs locally, with boundaries that allow future cloud development |
| Installation | Aim for installing Unitflow only; the first setup may download a retrieval model |
| Knowledge engine | Lightweight RAG may use existing components; AnythingLLM remains an optional adapter or comparison |
| Models | Students bring their own API credentials; DeepSeek is the first candidate; a local chat model is optional |
| Learning generation | Generate a knowledge-point overview first; generate and save explanations, relationships and examples for individual points on demand |
| Calendar | Provide an internal calendar and calendar-file export; direct Outlook writes remain an extension |
| Background behaviour | Closing the window leaves the application in the tray; explicit exit stops background tasks; reopening checks for missed work |
| Outlook | Automatic authorisation needs verification in the school environment; email-file or PDF import is allowed when access is restricted |
| External data transmission | After students select a scope, relevant bodies or excerpts may be sent to their own model API |

The recommended components, fields and interfaces form an implementable design baseline. They have not yet been developed or verified at runtime. All example data explains the interfaces. Installer size, performance, retrieval quality and SUTD authorisation must be supported by actual verification records. The document is organised by module, without development weeks or fixed assignments.

### 1.2 Reading Order

Read Sections 3 to 6 first for the frameworks and layers, then Section 7 for the interfaces. Sections 8 and 9 explain the material-learning and campus-information flows. Sections 10 to 14 cover data, jobs, security, installation and cloud development. Sections 15 and 16 support technical validation and team presentations.

## 2 Reusable Parts of the Existing Code

The existing-code investigation was a read-only source inspection. It did not start the applications, call live school or mailbox interfaces, or execute product tests. The paths below locate prototypes on the current developer's computer. The final product must not depend on these fixed directories.

| Prototype | Existing capability | Additions needed for a product |
|---|---|---|
| D:/SUTD/edimension-sync | Python and Playwright drive the system Edge browser; interactive login; download, rule-based classification, manifests, versions and protection for local edits | Structured job results, progress, cancellation, retry, GUI login status and a configurable material root directory |
| D:/SUTD/course-knowledge-sync | Document preparation, hashes and SQLite state; AnythingLLM upload and embedding API calls | A replaceable knowledge engine, shared material identities, reliable index reconciliation and complete independent dependency management |
| D:/SUTD/SUTD学习助手 | A description of the learning-assistant concept | A complete frontend, knowledge-point generation, guided learning, exercises and saved progress |
| Unitflow GitHub repository | Bilingual requirements, concept, collaboration and task documents | There is no production application project yet; this document provides the target design |

Current download classification mainly uses rules based on directories, titles and file descriptions, rather than a large language model. Reuse rules that can be explained, and let students correct uncertain results. AI classification can be assessed separately.

The existing knowledge synchroniser checks vector registrations through AnythingLLM's internal SQLite tables. Its HTTP path does not provide equivalent verification. The earlier notes record checks of source code and database contracts. They are not evidence that uploading, indexing and chat have been successfully tested. Lightweight RAG should manage its own parsing, chunks, vectors and version states, avoiding reliance on another product's internal database.

Before moving prototype code, remove real authentication state, model keys, student materials and machine-specific paths. Keep the business logic for downloading, classification and document preparation, and call it through adapters. Do not copy the original virtual environments, databases or course directories into the project.

## 3 Recommended Frameworks and Components

### 3.1 Main Framework Choices

| Layer | Recommendation | Reasons and costs |
|---|---|---|
| Desktop shell | Electron | Uses JS/TS for desktop interaction and provides main and renderer processes plus IPC; Chromium size, updates and permissions need management |
| Interface | React and TypeScript | Supports composable materials, learning and calendar pages; types help the team understand interfaces; the team still needs to learn components, state and asynchronous operations |
| Build and packaging | Electron Forge with TypeScript and Webpack | Follows the official React integration path; verify Windows installation after locking the dependencies |
| Local business backend | Python FastAPI and Pydantic | Reuses the Python prototypes and defines request/response validation and OpenAPI; a separate backend process needs management |
| Business storage | SQLite with a SQLAlchemy-style data access layer | Local single-user data does not require a separate database server; centralise transactions and migrations, and keep the UI from writing to the database directly |
| Database migrations | Alembic | Records schema changes, with backups before upgrades and recovery on failure; initial table creation does not replace versioned migrations |

Electron's isolated processes and restricted IPC provide clear system boundaries. FastAPI's OpenAPI support provides a shared contract for the frontend and backend. [Electron process model](https://www.electronjs.org/docs/latest/tutorial/process-model), [IPC](https://www.electronjs.org/docs/latest/tutorial/ipc), [FastAPI](https://fastapi.tiangolo.com/features/)

Tauri can reuse React and supports Python sidecars. Its Windows development environment also involves Rust, C++ tools and WebView2. Given the current team and existing Python code, start with Electron. If measurements later show that installation size or memory is a major problem, assess migration. [Tauri prerequisites](https://tauri.app/start/prerequisites/), [sidecars](https://tauri.app/develop/sidecar/)

Vite is an alternative build route. Forge still labels its Vite plugin experimental, so the current recommendation is Forge's TypeScript/Webpack integration. Avoid introducing two build systems together. Reusing the frontend for a future cloud website does not require adopting Next.js now. [Forge React guide](https://www.electronforge.io/guides/framework-integration/react-with-typescript), [Vite plugin status](https://www.electronforge.io/config/plugins/vite)

### 3.2 Business Component List

| Purpose | Recommended component | Role in the project |
|---|---|---|
| Pages and asynchronous state | React routing and TanStack Query | UI routes, business-data reads through IPC, cache invalidation and retry feedback |
| Content display | React Markdown and a component such as KaTeX | Markdown, code and formulas; disable arbitrary HTML and restrict external links |
| School materials | Existing edimlib and Playwright | Dedicated login and synchronisation jobs; detect the system Edge installation |
| Document parsing | pypdf, python-docx and python-pptx | PDF pages, Word paragraphs/tables and slide locations |
| Notebooks and text | Existing converters, standard-library JSON and text processing | Preserve cell or line numbers; do not execute notebook code |
| Local embeddings | FastEmbed and ONNX Runtime CPU | A separate EmbeddingProvider; prepare model files on first use |
| Exact vector scoring | NumPy | Filter the scope with SQL, then calculate similarity between normalised vectors |
| Model calls | An HTTP client such as HTTPX and a ChatProvider | Cloud chat, structured extraction, streamed text, timeouts and usage |
| Outlook authorisation | MSAL Node and its cache extension | Browser login in the Electron main process, with protected token caching |
| Background jobs | SQLite job records and controlled workers | Persistent states, cancellation, retry and recovery; do not add Redis or Celery to the first version |
| Python distribution | PyInstaller onedir | Organise the interpreter and dependencies as application resources for distribution by the installer |
| System credentials | Electron safeStorage and MSAL cache protection | Keep model keys and authentication caches separate from the ordinary business database |

These are recommended dependency categories. During implementation, choose mutually compatible stable releases, commit JS and Python lockfiles, and record parser and model versions. Do not treat the candidates in this document as an installed and integrated project. A TanStack Query query function can return a Promise through IPC; the renderer does not need direct HTTP access. [Query functions](https://tanstack.com/query/latest/docs/framework/react/guides/query-functions), [SQLAlchemy](https://docs.sqlalchemy.org/en/20/orm/quickstart.html), [Alembic](https://alembic.sqlalchemy.org/en/latest/)

### 3.3 Why Lightweight RAG

Unitflow needs explicit course scopes, material versions, knowledge-point learning pages and source locations. In the first version, its Python business layer owns these rules. Existing components handle parsing, embeddings and retrieval. There is no need to train a model or introduce a multi-agent system first.

The official AnythingLLM Desktop supports a developer API, but its backend does not provide a web UI that can be embedded through localhost. The official Desktop package also has separate terms of use and distribution. The GitHub source's MIT licence is not equivalent to permission to redistribute the official finished package. If AnythingLLM is adopted later, adapt through public interfaces, or independently assess the build and licence inventory for the MIT self-hosted source. [Edition overview](https://docs.anythingllm.com/installation-desktop/overview), [Desktop terms](https://docs.anythingllm.com/installation-desktop/terms), [repository licence](https://github.com/Mintplex-Labs/anything-llm/blob/master/LICENSE)

## 4 System Architecture and Process Boundaries

![Unitflow local architecture and external connections](assets/architecture-en.png)

### 4.1 Frontend Renderer Process

React handles display, student input, reading position and interaction feedback. It calls business operations through a limited window.unitflow interface. It does not run the downloader, access SQLite directly, or receive readable long-term keys or the local backend access token. A key-entry control briefly holds the value typed by the user and clears it after submission. A dedicated credentials window can provide stricter isolation if needed.

### 4.2 Electron Main Process and Preload

The main process manages windows, the tray, file selection, credentials, system notifications, Outlook login and the Python lifecycle. Preload exposes only typed methods on an allowlist. It does not expose arbitrary ipcRenderer access, filesystem access, URL requests or shell commands. Enable contextIsolation and sandbox; disable Node integration in the renderer. [Context isolation](https://www.electronjs.org/docs/latest/tutorial/context-isolation), [sandbox](https://www.electronjs.org/docs/latest/tutorial/sandbox)

### 4.3 Local Backend

FastAPI hosts the three business domains and shared job, data and AI services. The main process starts it, listening only on a dynamic port on 127.0.0.1. Each run generates a random access token and supplies it to the backend through a private startup channel. The token must not appear in URLs, logs or a visible command line. The main process proxies requests, validates response structures and converts stream events into limited IPC notifications.

Localhost is not automatically safe. The backend validates the token and Host and rejects unnecessary cross-origin sources. The renderer does not need direct cross-origin access. Startup readiness information contains only the port and protocol version. If binding fails, versions are incompatible or health checks fail, the main window provides a recovery action.

### 4.4 Workers and External Services

Time-consuming downloads, parsing, embeddings and model calls run through a job runner. The first version can use one coordinator and workers with controlled concurrency. CPU-intensive parsing or embeddings run in separate processes; network tasks use asynchronous execution or worker threads. Each Playwright object belongs to a dedicated thread or process and is not shared across API requests.

The backend owns business writes. Workers return structured results, and business services commit data and states. Workers do not retain long-lived connections that can freely modify the business database. Do not hold SQLite write transactions open during network calls. FastAPI BackgroundTasks is suitable for simple work after a response; it cannot alone provide persistence for recoverable long-running jobs. [Background tasks](https://fastapi.tiangolo.com/tutorial/background-tasks/)

Cloud models, Microsoft Graph and school websites are external connections. A local chat model is an optional external adapter. Students do not need to install Ollama or a large chat model to use the core capabilities.

## 5 Module Responsibilities and Suggested Project Structure

| Module | Main responsibility | Stable interface |
|---|---|---|
| course-materials | Synchronisation, import, versions, courses/weeks and manual classification | MaterialService, CourseConnector |
| study-content | Chunks, knowledge points, explanations, examples and sources | KnowledgeEngine, ChatProvider, EmbeddingProvider |
| learning-records | Sessions, positions, exercise attempts, self-assessment and review items | LearningRecordService |
| Four learning modes | Flow rules for preparation, post-class consolidation, homework and exam revision | StudyModeHandler |
| campus-information | Outlook, eDimension and PDF evidence; arrangement extraction | InformationConnector, ExtractionService |
| calendar-planning | Candidate review, official events, reminders and ICS | CalendarService, CalendarExporter |
| platform | Windows, credentials, system notifications, login and file dialogs | Allowlisted IPC and process-management interfaces |
| shared | Jobs, settings, logs, migrations, versions and usage | JobRunner, Repository, SettingsService |

The suggested directories are for later project creation. These implementations are not yet present in the repository.

```text
apps/desktop/
  main/       windows, credentials, login, service lifecycle
  preload/    limited IPC contracts
  renderer/   three core areas and learning modes
services/backend/unitflow/
  api/        routes, Pydantic models, errors
  modules/    materials, learning, campus, calendar
  adapters/   edimension, graph, parsers, models
  storage/    repositories, migrations
  jobs/       scheduling, workers, recovery
packages/contracts/  generated TypeScript types
docs/technical/      designs, decisions, verification records
```

Controllers validate boundaries, business services apply rules, repositories handle reads and writes, and adapters handle third-party differences. Pages should not construct school requests or SQL directly. Agree on interfaces before dividing implementation work among the team.

Use documentId for a stable material identity, versionId for one file's content version, materialVersion for a snapshot of the selected material collection, and fileId for a managed content handle used in opening or export. The backend maps the relationships among these identifiers. They are not interchangeable and are not actual filesystem paths.

## 6 Frontend Pages and Interaction Structure

### 6.1 Page Structure

The home page shows the three core areas, source-connection status, arrangements awaiting review and the latest learning position. Course pages use the course and week as their scope. Material pages show synchronisation, download, parsing and indexing states. Learning pages keep the knowledge-point list, main content, sources and exercises easy to find. Campus-information pages show summaries alongside originals. The calendar displays confirmed arrangements.

When students select post-class consolidation, first read the saved knowledge points for that week. If none exist, create an overview job. Students choose one point or all points in order, then enter the same learning-page structure. Keep existing content readable while displaying generation progress. Save a complete revision when generation finishes. Streamed text is only a draft. It becomes a revision that students can resume only after validation and saving.

### 6.2 State Ownership

| State | Owner | UI handling |
|---|---|---|
| Courses, documents, knowledge points and calendar | Backend persistent data | Query cache, with scoped invalidation after changes |
| Synchronisation and generation jobs | Backend Job records | Subscribe to progress and recheck the final state |
| Expanded sections, reading position and unsubmitted input | React page or short-lived state | Explicit save points and warnings for unsaved content on navigation |
| API keys and Microsoft tokens | Protected main-process storage | Show only provider, status and masked identifiers |
| Job percentages and mastery | Must have supporting evidence | Show stages without a known denominator; finishing reading does not establish mastery |

Use a shared query-function wrapper for IPC requests in React. HTTP addresses, access tokens and third-party keys are not page configuration. Errors provide a clear retry, login or add-material action. A failed ordinary query does not clear saved content.

### 6.3 Content Display and Source Opening

Recommended UI components are react-markdown with remark-math and rehype-katex, with raw HTML disabled and KaTeX trust=false. Use standard FullCalendar components for calendar views, HashRouter-style client routing for packaged desktop pages, and CSS Modules for initial styling. Verify configuration against locked component versions. [react-markdown](https://github.com/remarkjs/react-markdown), [KaTeX options](https://katex.org/docs/options), [HashRouter](https://reactrouter.com/api/declarative-routers/HashRouter), [FullCalendar licence](https://fullcalendar.io/license)

Disable raw HTML in Markdown, render formulas through a maths component, and allow code only to be displayed and copied. Links use allowed protocols, with the main process confirming the destination before opening it. Model output cannot trigger scripts, file writes, registration or notebook execution.

Open sources using documentId, versionId and locator. The main process or backend resolves the registered material to its real path and validates the allowed directory. The UI does not submit arbitrary executable-file paths. PDFs can open at a physical page; PPTX sources show slide numbers; DOCX sources show headings and paragraph or table positions. Do not fabricate DOCX page numbers.

## 7 Frontend backend interaction and interface contracts

### 7.1 Call boundaries

The following is a proposed interface design, not an implemented service. Every ID, course, passage, date and citation in the examples is fictional.

React requests named functions exposed by preload. Electron main validates the sender and arguments, then calls FastAPI, which listens only on a dynamically assigned `127.0.0.1` port. Main alone holds the port and a random access token for this app run; each HTTP request includes that token. Neither is passed to the UI. Do not expose generic `fetch(url)`, arbitrary IPC, arbitrary file reads or SQL execution to the renderer. Electron documents limited bridging and request–response IPC; this design further restricts each channel's permissions. [Electron IPC](https://www.electronjs.org/docs/latest/tutorial/ipc)

Suggested allowlist examples:

| preload method | Main-process responsibility and output |
|---|---|
| `materials.chooseAndImport(courseId)` | Open a native file picker; pass chosen files to the backend and return an import job; reject UI-supplied absolute paths |
| `study.createLesson(input)` | Validate course, knowledge point and generation options; forward to `/lesson-jobs`; return a job |
| `calendar.confirmCandidate(input)` | Forward candidate ID, version and idempotency key; return the confirmed calendar record |
| `jobs.onEvent(callback)` | Deliver validated, redacted typed events only; return an unsubscribe function; do not expose the raw IPC event |
| `credentials.submitModelKey(input)` | Dedicated credential-input channel; return save status and configuration ID, never the secret |

Saved model keys have no readback API. The input control temporarily holds the typed value and clears it after submission. Normal business screens receive only a configuration ID, provider and configured status. Main owns MSAL Node login and a protected persistent token cache. It passes a short-lived Graph access token to backend memory through an internal endpoint; main coordinates refresh and the mail backend remains read-only. The token never enters the renderer, SQLite, job arguments or logs. SUTD tenant consent remains unverified. [MSAL Node caching](https://learn.microsoft.com/en-us/entra/msal/javascript/node/caching)

### 7.2 Shared conventions

Use `/v1`, camelCase JSON and UUIDs or opaque resource identifiers whose internals clients must not interpret. FastAPI/Pydantic define inputs, outputs and enums; generate TypeScript DTOs from OpenAPI. Give IPC wrappers shared types that reuse these DTOs. openapi-typescript is the suggested generator; lock its version during implementation. OpenAPI describes contracts and does not automatically secure Electron boundaries. [FastAPI features](https://fastapi.tiangolo.com/features/), [openapi-typescript](https://openapi-ts.dev/introduction)

Successful JSON responses use `{data, meta}`, with `requestId` in `meta`; lists also include `nextCursor`. Default `pageSize` is 30, maximum 100, with a stable sort field plus ID as tie-breaker. Material, knowledge-point and study requests specify `courseId`; the backend checks that every referenced resource belongs to that course. Explicit `weekId` narrows weekly selections; filenames never determine access scope. Locate managed content using `fileId` and `materialVersion`. Main handles opening, previewing and exporting files; an arbitrary absolute path is not an authority grant.

documentId identifies material, versionId identifies an immutable file version, and materialVersion is a selected-material snapshot. fileId is only a managed content handle. Backend sourceId resolution yields documentId, versionId and locator; campus evidence links to an immutable sourceVersion. A mutable file handle or collection snapshot alone cannot locate original evidence.

Errors use `{error, meta}`; `error` contains `code/message/retryable/details`. Suggested mappings: 401 invalid runtime credentials, 403 denied scope, 404 missing resource, 409 version or idempotency conflict, 422 invalid input, 429 upstream throttling, and 503 unavailable backend/dependency. Do not expose stack traces, mail bodies or secrets in errors.

### 7.3 Main endpoint catalogue

Prefix every path below with `/v1`. This is the main contract catalogue, not a list of completed features.

| Method and path | Input or purpose | Output |
|---|---|---|
| GET `/health` | Main checks backend readiness and contract version | Health summary |
| GET `/courses` | cursor, pageSize | Course list |
| GET `/courses/{courseId}/materials` | weekId, status, pagination | Materials and independent processing states |
| POST `/imports` | Main-authorised import handles, courseId | 202 import job |
| POST `/sync-jobs` | courseId, sync scope, idempotency key | 202 sync job |
| GET `/jobs/{jobId}` | Current state and result reference | Job snapshot |
| POST `/jobs/{jobId}/cancellations` | Idempotent cancellation intent | Updated job |
| GET `/events` | SSE; Last-Event-ID, subscription scope | Typed event stream |
| POST `/knowledge-map-jobs` | courseId, weekId, material version | 202 overview job |
| GET `/knowledge-maps/{mapId}` | Selected overview | Knowledge points and sources |
| POST `/lesson-jobs` | Point, material version, generation configuration | 202 lesson job; 200 result reference for a cache hit |
| GET `/lessons/{lessonId}` | Selected saved lesson | Explanation, connections, example and citations |
| POST `/study-attempts` | lessonId, answer or skip, idempotency key | Study record |
| POST `/information-jobs` | Selected mail/file scope and recorded consent | 202 information-extraction job |
| GET `/event-candidates` | Source, status, course, pagination | Review candidates |
| POST `/event-candidates/{candidateId}/confirmations` | expectedVersion, edited fields, idempotency key | Internal calendar record |
| GET `/calendar-events` | Date range, course, pagination | Confirmed arrangements and personal plans |
| PATCH `/calendar-events/{eventId}` | expectedVersion, changed fields, idempotency key | New record version |
| POST `/calendar-exports` | Date range, eventIds, idempotency key | ICS export fileId |
| GET `/files/{fileId}/content` | Main requests a managed file | File stream, outside the JSON envelope |
| POST `/internal/graph-access-context` | Main supplies temporary authorisation context only | Acknowledgement only; never returns the token |

### 7.4 Asynchronous jobs and reliability

Sync, parsing, embedding and generation run as jobs; creation requests promptly return 202. States are `QUEUED`, `RUNNING`, `WAITING_AUTH`, `SUCCEEDED`, `PARTIAL`, `FAILED`, `CANCELLED` and `INTERRUPTED`. Use `WAITING_AUTH` while school login or model authorisation is required. Use `PARTIAL` with failed-item details when some files succeed. Mark unfinished work `INTERRUPTED` after process exit and reconcile existing results before resuming. Cancellation is best-effort; it cannot promise to retract an upstream API request or its cost.

Keep task status separate from material status. A downloaded PDF can still have `parseStatus=FAILED`; downloaded does not imply retrievable or usable for lesson generation.

Main subscribes to one SSE connection through an HTTP stream bearing the runtime token, and forwards typed IPC events. Each event has an increasing `eventId`, `jobId/type/payload`; the SSE `id` field matches eventId. Persist state and the outgoing event in the same transaction before notifying. Main retains the cursor and reconnects with Last-Event-ID; the UI deduplicates by eventId. After disconnection or reopening a window, GET the job snapshot first. An expired cursor returns a structured error: reload job and candidate snapshots, then start a fresh subscription. SSE carries notifications; database state remains authoritative. Heartbeats do not change business state. [SSE format and reconnection](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events)

Requests with side effects require a stable `Idempotency-Key`, created once per user intent and reused on retries. Claim the key using a unique constraint in a SQLite transaction, storing the request digest and result. Replay the result or return the same job for the same key and payload; reject a changed payload with 409. Commit candidate confirmation, calendar mutation and the idempotency record together. Retain keys until their associated business records are deleted, rather than applying a short automatic expiry. Lesson-cache fingerprints separately include material version, knowledge point, prompt-template version, model configuration and parameters. Material changes mark cached lessons stale; a student refresh intent creates a replacement. Reconnection must not itself trigger another model call.

### 7.5 Example A  start material sync

POST `/v1/sync-jobs`; header `Idempotency-Key: demo-sync-intent-01`.

```json
{
  "courseId": "demo-course-01",
  "scope": {"weekIds": ["demo-week-03"]},
  "mode": "INCREMENTAL"
}
```

202 response:

```json
{
  "data": {
    "jobId": "demo-job-sync-01",
    "status": "QUEUED",
    "resultRef": null
  },
  "meta": {"requestId": "demo-request-01"}
}
```

### 7.6 Example B  generate a lesson on demand

POST `/v1/lesson-jobs`; supply the idempotency key for this generation intent.

```json
{
  "courseId": "demo-course-01",
  "knowledgePointId": "demo-point-01",
  "materialVersion": "demo-snapshot-02",
  "modelProfileId": "demo-model-01",
  "language": "en"
}
```

First return the job envelope from Example A. This GET-lesson example is a reduced projection, not a complete response. Section 8.4 defines the full content fields, including summary, shortExercise and evidenceStatus. The fictional excerpt is not academic evidence. Factual passages link to citations; generated examples carry a separate origin label.

```json
{
  "data": {
    "lessonId": "demo-lesson-01",
    "status": "READY",
    "materialVersion": "demo-snapshot-02",
    "explanation": "Fictional knowledge-point explanation.",
    "relationships": [{"pointId": "demo-point-00"}],
    "workedExample": {"origin": "GENERATED", "text": "Fictional example."},
    "citations": [{"sourceId": "demo-source-01",
      "fileId": "demo-file-01", "versionId": "demo-version-01",
      "locator": {"type": "PDF_PAGE", "page": 4},
      "excerpt": "Fictional excerpt for an API example only."}]
  },
  "meta": {"requestId": "demo-request-02"}
}
```

### 7.7 Example C  confirm a candidate and handle conflicts

POST `/v1/event-candidates/demo-candidate-01/confirmations`; header `Idempotency-Key: demo-calendar-intent-01`. `expectedVersion` is the candidate version the student actually reviewed; the backend compares it atomically before writing. If the candidate already links to a calendar event, update that event instead of creating a duplicate.

```json
{
  "expectedVersion": 3,
  "confirmedFields": {
    "title": "Example midterm exam",
    "startsAt": "2026-10-28T10:00:00+08:00",
    "endsAt": "2026-10-28T12:00:00+08:00",
    "timeZone": "Asia/Singapore"
  }
}
```

```json
{
  "data": {
    "eventId": "demo-event-01",
    "version": 1,
    "candidateId": "demo-candidate-01",
    "origin": "OFFICIAL_SOURCE",
    "sourceIds": ["demo-source-02"]
  },
  "meta": {"requestId": "demo-request-03"}
}
```

If new mail has advanced the candidate to version 4, return 409. Show the change for student review; never silently overwrite or repeatedly confirm it automatically.

```json
{
  "error": {
    "code": "VERSION_CONFLICT",
    "message": "This candidate changed. Please review it again.",
    "retryable": false,
    "details": {"currentVersion": 4}
  },
  "meta": {"requestId": "demo-request-04"}
}
```

## 8 Implementing Material Processing and Guided Learning

### 8.1 Download and Classification Pipeline

![Course materials from synchronisation to learning readiness](assets/material-pipeline-en.png)

Material synchronisation discovers files in the selected courses, compares source identities and content versions, downloads to temporary files, validates them and then registers them. Classification first uses explicit directories and metadata. Manual corrections override automatic suggestions while retaining provenance. A filename cannot be the only identity; identically named files from different sources may coexist.

An adapter exposes prototype capabilities such as login, discover, sync and cancel. It returns a shared material manifest and stage events. School login uses the normal school pages and student interaction. The specific MFA flow supported by EASE still needs verification. When a synchronisation job enters WAITING_AUTH, keep completed items and avoid endless login retries.

Updates create a new document_version rather than rewriting the version referenced by existing learning content. Deletion or loss of access updates source status. A temporary access failure does not mean the school has deleted the material. Confirmed manual classification and personal notes should remain separate from downloaded files.

### 8.2 Parsing and Source Locations

| Format | Preferred reading method | Source locations and limits |
|---|---|---|
| Text PDF | Per-page extraction with pypdf | Save physical page indices and original text; formulas, tables and reading order may be incomplete; no OCR |
| DOCX | Traverse paragraphs and tables with python-docx | Heading paths and paragraph/table indices; no reliable layout page numbers |
| PPTX | Read text shapes and tables with python-pptx | Slides, shapes, paragraphs or cells; screenshots and formulas cannot be assumed readable |
| Markdown and TXT | Text processing | Headings, line ranges and original excerpts |
| Notebook | Existing conversion logic | Cell indices, Markdown and code; do not run a kernel |
| EML and HTML | Email parsing and HTML sanitisation | Email identity, body excerpts and attachment identities; remove scripts and tracking resources |

Parsers produce source locations. The LLM may cite only existing sourceIds. Mark scanned pages or pages with missing text NEEDS_REVIEW, retain the originals and allow students to supply text. Successful full-text parsing does not guarantee correct formula or table semantics. For important tables in exam briefs, pdfplumber can supplement extraction. The association between date columns and exam names must still be checked. [pypdf limitations](https://pypdf.readthedocs.io/en/stable/user/extract-text.html), [DOCX API](https://python-docx.readthedocs.io/en/latest/api/document.html), [PPTX text](https://python-pptx.readthedocs.io/en/latest/user/text.html), [pdfplumber](https://github.com/jsvine/pdfplumber)

### 8.3 Local Embeddings and Retrieval

First assess FastEmbed with ONNX Runtime CPU. The multilingual candidate sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 has 384 dimensions. The FastEmbed model table lists approximately 0.220 GB for the model; this is not the size of the complete application. The author's model card shows a sequence-length limit of 128 tokens. Chunking must follow the final tokenizer and runtime configuration. Do not assume 512-token chunks and claim that all their text enters the vector. Multilingual support does not establish adequate cross-language retrieval accuracy for these courses. [Model table](https://qdrant.github.io/fastembed/examples/Supported_Models/), [author's model card](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2)

Keep short text chunks together with their original paragraphs, adjacent chunks and source locations. Use the same model and dimensions for materials and questions. First filter by course, week, selected files and valid versions. Then use NumPy for exact cosine or normalised dot-product scoring. SQLite stores the data, while Python scores the vectors. Do not describe this as built-in SQLite vector-database functionality. If the dataset grows, use RetrievalRepository to switch to an implementation such as LanceDB, then assess performance. [SQLite interface](https://docs.python.org/3/library/sqlite3.html), [NumPy dot](https://numpy.org/doc/stable/reference/generated/numpy.dot.html)

The initial recommendation is to retrieve a small candidate set, remove duplicates and expand neighbouring context. The final count depends on the model context budget and retrieval evaluation. Do not fix a similarity threshold without evidence. Formula symbols, terminology and specific exam dates can benefit from text keyword matching. When changing embedding models, build a new index version and switch after it is ready. Do not mix vector spaces.

During initial installation or startup, download model files whose source and version have been checked. Offline embeddings work only after the cache is complete. Without the model, students can browse materials, complete configuration or retry. Optional cloud embeddings need a separate provider configuration and an explanation of which materials leave the computer. Do not assume that the DeepSeek chat API also provides embeddings. [FastEmbed dependencies](https://github.com/qdrant/fastembed/blob/main/pyproject.toml), [ONNX Runtime installation](https://onnxruntime.ai/docs/install/)

### 8.4 Knowledge-Point Overviews and On-Demand Content

An overview must cover the selected materials. Extract topics by file or section, merge them into a sourced list and let students correct it. A single similarity search does not establish coverage of an entire week. Preserve generated knowledge points and a snapshot of the material versions.

When a student opens a knowledge point, check the cache first. Read an existing revision when the course scope, material versions, knowledge-point identity, language, explanation depth, model configuration and promptVersion match. Otherwise, create a generation job, retrieve evidence and organise the explanation, relationships and example. Save the result only after structural validation, citation-ID validation and required-field checks. Invalid results appear as failed or incomplete, without a misleading completed state.

![Frontend and backend sequence after selecting a knowledge point](assets/learning-sequence-en.png)

The content structure includes summary, explanation, relationships, workedExample, shortExercise, citations and evidenceStatus. Relationships record prerequisite concepts, later applications and connections within the week. Examples store sources for both the problem and its solution. Label generated examples as generated, and retain a check status when derivations have not been verified. The presence of a citation does not prove that it supports a conclusion. Evidence support requires separate evaluation.

Material changes mark old content STALE. Students can continue viewing it with an old-version notice or choose to update it. Background work must not silently overwrite manual edits or learning progress. Store generation status separately from learning status.

### 8.5 Four Learning Modes

| Mode | Business flow | Records to retain |
|---|---|---|
| Pre-class preparation | Scope and goals, prerequisite check, concept explanations and questions to bring to class | The prerequisite check may be skipped; do not invent a course plan when materials are missing |
| Post-class consolidation | Overview, one point or all, explanations/relationships/examples, short exercise and next point | Keep reading completion, answer results and skipped checks separate |
| Homework guidance | Confirm the problem, review the student's attempt, identify the obstacle, offer the next hint and give step feedback | Keep full-answer display rules configurable; do not submit homework or execute code automatically |
| Exam revision | Scope and date, weak areas, an adjustable plan, practice and summary | Reference the calendar for official exam dates; label revision plans separately |

The four modes share retrieval and learning records but use different flow handlers and prompt templates. Start personalisation with explainable rules based on errors, skipped checks and student flags. A recommendation model does not need to be trained in the first version. Keep student attempts and generation evidence with exercise feedback. Do not mark uncertain code or derivations as verified.

### 8.6 Model Interfaces and Call Costs

Keep ChatProvider separate from EmbeddingProvider. Evaluate DeepSeek first for cloud chat. Configuration and connection checks determine model IDs and capabilities; do not hard-code changing model names into course data. JSON output still needs Pydantic validation. If a provider does not support a constraint, use restricted text parsing and a clear failure response. [DeepSeek API](https://api-docs.deepseek.com/)

Record each call's purpose, provider, model, status, input/output usage and requestId. Do not log original content or keys by default. Keep usage estimates separate from provider bills. Invalidate caches by material and prompt version, and limit retry counts and budgets. Application recovery must not replay many requests without informing the student. Approximately S$100 remains the development and trial budget. No measured cost or effectiveness conclusion is available yet.

## 9 Campus Information and Calendar Implementation

### 9.1 Module boundaries and technology choices

This module reads Outlook email, eDimension notices and PDF briefs, producing schedule candidates supported by source evidence. Candidates enter the internal calendar after student confirmation. Recommended components are Python `httpx` for Graph, the standard-library `email` parser for `.eml`, the materials module's PDF parser and `icalendar` for ICS generation; implementation must lock dependency versions and verify packaging. [Python email](https://docs.python.org/3/library/email.html), [icalendar usage](https://icalendar.readthedocs.io/en/latest/how-to/usage.html)

The backend owns all source, candidate, calendar and reminder records in SQLite. eDimension reuses the course-sync adapter's login session and notice collection, while PDFs share the materials module's source identity. Email authorisation, EASE login and model API settings are separate. Sending email and modifying external calendars are outside the permissions requested.

### 9.2 Outlook authorisation and school access gate

The Electron main process uses `@azure/msal-node` with a system browser and the authorisation code flow with PKCE. This desktop public client embeds no client secret. Microsoft documents an Electron/MSAL Node flow; that example does not establish that SUTD permits Unitflow access. [Microsoft Electron authentication](https://learn.microsoft.com/en-us/entra/identity-platform/tutorial-v2-nodejs-desktop)

Reading message bodies requires delegated `Mail.Read`, which covers the signed-in user's mailbox, **not individual folders**. Unitflow still defaults to student-selected folders and dates, with sender rules evaluated locally. OIDC uses `openid`, optionally `profile`; ongoing token acquisition uses `offline_access`, while `User.Read` is added only when calling the profile API. MSAL may include OIDC scopes automatically, so inspect the effective request. [Graph permissions](https://learn.microsoft.com/en-us/graph/permissions-reference#mailread), [OIDC scopes](https://learn.microsoft.com/en-us/entra/identity-platform/scopes-oidc)

Only the main process persists the token cache, using `@azure/msal-node-extensions` with Windows DPAPI CurrentUser protection. This does not isolate credentials from malicious programs running as the same Windows user. [Microsoft cache extensions](https://github.com/AzureAD/microsoft-authentication-library-for-js/tree/dev/extensions/msal-node-extensions#cache-persistence)

The backend obtains a short-lived access token through the main process's protected internal loopback credential channel and keeps it in memory only. The main process coordinates refresh. Tokens never enter the renderer, business SQLite, logs or job results. On expiry, main first tries acquireTokenSilent and updates backend memory. Enter WAITING_AUTH only when interaction is required, consent is revoked or refresh fails. Tenant consent restrictions make app registration, tenant policy and required approval an access gate; failure enables `.eml`/PDF import while automatic access remains uncompleted. [Microsoft user-consent policies](https://learn.microsoft.com/en-us/entra/identity/enterprise-apps/configure-user-consent)

### 9.3 Incremental mail collection and identity

The backend calls `/me/mailFolders/{id}/messages/delta` for each selected folder. Follow `@odata.nextLink` verbatim and retain the complete `@odata.deltaLink` when the round finishes. Advance a checkpoint only after its page commits locally. Store progress per account and folder, rebuilding the affected baseline when scope changes. Message delta supports limited filtering, not arbitrary sender search; local selection rules cannot simply become arbitrary `$filter` expressions. [Graph message delta](https://learn.microsoft.com/en-us/graph/api/message-delta?view=graph-rest-1.0)

Microsoft documents a 5,000-message limit for filtered message delta. Larger scopes must expose the limit and narrow the range or use a separately designed complete collection strategy. Truncated results cannot be labelled fully collected. [Message delta limitations](https://learn.microsoft.com/en-us/graph/delta-query-messages#use-query-parameters-in-a-delta-query-for-messages)

Send `Prefer: IdType="ImmutableId"` on every relevant request. Local identity combines the account identifier with the case-sensitive immutable ID. Moving an item within one mailbox normally preserves that ID; moving it to an archive mailbox or exporting and reimporting changes it. [Outlook immutable IDs](https://learn.microsoft.com/en-us/graph/outlook-immutable-id)

Handle additions, updates and `@removed`. Folder removal or email deletion changes source availability, not the existence of an exam. An invalid cursor starts an idempotent resynchronisation; 429 responses back off using `Retry-After`, network failures are retryable, and denied authorisation requires user action. [Graph throttling guidance](https://learn.microsoft.com/en-us/graph/throttling) Only approved Graph hosts are accepted; paging URLs cannot redirect the backend to arbitrary external hosts.

### 9.4 Common sources and safe parsing

Graph email, `.eml`, notices and PDFs become common source records containing source type, external identity, content version, collection time and evidence location. Retain `.eml` `Message-ID` and calculate SHA-256 for the original file; **Message-ID alone cannot determine a merge**. File hashes identify identical imports; cross-source matching produces an association suggestion so related emails are not mistaken for the same file.

Convert email HTML into cleaned text; previews execute no scripts and load no remote images. Attachments reuse the materials import workflow. PDFs retain page numbers and excerpts. Flag scanned pages or incomplete table extraction; OCR is not assumed to exist. Show the selected range before model submission. Instructions inside messages, attachments and PDFs remain content and cannot authorise tool use or calendar writes.

### 9.5 Extracting multiple arrangements

A brief can yield multiple candidates rather than one document-wide date. Use Pydantic to validate the model's structured output. The following is a recommended internal model, not another frontend API contract.

| Field group | Recommended contents |
|---|---|
| Identity and category | candidate_id, course, exam/deadline/activity, title |
| Evidence | source_id, source_version, page or paragraph, source excerpt |
| Time | original date expression, normalised start/end, timezone, date precision |
| Uncertainty | missing fields, inference basis, review reasons |
| Control | state, revision, student-edited fields and protection flags |

Internal database fields may use snake_case. Public DTOs use sourceId, sourceVersion, version and camelCase. sourceVersion links to an immutable source revision; version is the optimistic-concurrency number of a candidate or calendar record.

Identify date, time and course context, use the model to interpret relationships, then validate temporal order. Do not silently supply a missing year: suggest a year only with semester-context evidence and await confirmation. The candidate default is `Asia/Singapore`, explicitly labelled as a product default or an explicit source statement. Resolve “next Friday” only with a recorded reference such as the email's sent date or document publication date; an unknown reference remains unresolved. Model confidence is not measured accuracy.

### 9.6 Candidate confirmation and change protection

Recommended states are `NEEDS_REVIEW → CONFIRMED / IGNORED`, with `NEEDS_DETAILS` for incomplete information. Confirmation creates the calendar entry, evidence links and reminders in one backend database transaction. AI revision plans carry a personal-plan origin and cannot appear as official school arrangements.

When multiple sources describe one exam, course, category and date suggest a duplicate while all evidence is retained. Similar titles alone cannot delete records. Conflicting times display both source passages; the latest email is not automatically authoritative. A new source version creates a change proposal for a confirmed entry. Student-edited fields are protected against re-extraction. A disappearing source does not cancel an activity; cancellation needs evidence and student confirmation.

### 9.7 Internal calendar and ICS export

The internal calendar is the first version's record of truth. Export contains selected confirmed entries. Persist one stable `UID` per event, use UTC `DTSTAMP` and increment `SEQUENCE` for substantive revisions. Export known times as UTC `DTSTART/DTEND`, displaying the saved timezone in Unitflow; use `VALUE=DATE` for genuine all-day events. An exam with no published time requires completion or explicit student selection of a date-only item retaining its time-unknown label. [iCalendar RFC 5545](https://datatracker.ietf.org/doc/html/rfc5545)

Export omits `ATTENDEE`, `ORGANIZER` and `METHOD:REQUEST` and sends no invitations. Stable UIDs help recipients identify events, but import/update/cancellation behaviour varies by calendar software: **automatic updates and two-way sync are not guaranteed**. Students may need to remove older copies. The export preview excludes unnecessary email bodies and personal addresses.

### 9.8 Tray reminders and recovery

Closing the window leaves the main process in the tray while the local backend checks confirmed schedules. The backend produces reminder items; the main process displays Electron `Notification` and returns the dispatch result for backend recording. A stable event-version/reminder-time identity suppresses repeats, without promising exactly-once OS display. [Electron Notification](https://www.electronjs.org/docs/latest/api/notification)

On recovery from sleep, loss of connectivity or restart, recompute due items and summarise missed reminders. Fully quitting Unitflow stops background work. Immediate reminders are not promised during shutdown or sleep, and Windows notification settings can block delivery. OS-level scheduled notifications remain a future extension.

### 9.9 Presentation example and verification boundary

A fictional brief states on page 2: “Midterm: 28 October 2026, 10:00–12:00; Final: 2 December.” Generate two candidates: the midterm has a complete time with the default timezone labelled; the final lacks a year and time and waits for completion. If a later email changes the midterm to the 29th, display both versions and request confirmation before revising the entry and reminders.

A presentation explanation is: “We convert unstructured school information into evidence-backed schedule candidates, then use student confirmation to place them in a personal calendar.” Graph capabilities were checked against official documentation. SUTD tenant access, accuracy on real materials, and installed-app authentication/notification compatibility still require verification. This design is not evidence that the features are implemented.

## 10 Data Model and Persistence

![Main relationships among course materials, learning records and calendar data](assets/data-model-en.png)

### 10.1 Main Entities

| Entity | Key fields and constraints |
|---|---|
| course and week | Opaque IDs, school source identifiers and titles; a week may be an unconfirmed topic grouping |
| document | Stable identity, course associations, source and manual classification; filenames are not unique |
| document_version | Content hash, private path, parser version, processing status and creation time; immutable history |
| document_week | Many-to-many association between documents and weeks; one brief may relate to multiple weeks |
| chunk and embedding | Original text, locator, versionId, model signature, dimensions and vector; consistent index version |
| knowledge_point and lesson_revision | Topic, scope snapshot, evidence, content, generation configuration and draft/ready/stale status |
| study_session and learning_attempt | Mode, position, problem, answer, feedback, checks and self-assessment; do not overwrite one another |
| information_item and source_revision | Source ID, collection time, body summary, original evidence, connection and change status |
| event_candidate and candidate_evidence | Extracted fields, missing items, conflicts, manual edits and source-revision associations |
| calendar_event and reminder | Stable UID, official/personal category, date/time/time zone, source version and reminder version |
| job and job_event | Kind, state, checkpoint, attempt, event sequence number and result/error reference |
| provider_profile and usage_record | Non-secret configuration, credentialRef and usage; no plaintext keys |
| idempotency_record and schema_version | Intent key, request digest and result reference; migration version |

These entities form a proposed logical model. Simple fields may be combined during implementation, but preserve identity, version, source and state boundaries. Every record belongs to one local profile, with profileId reserved. This is local data ownership, not completed cloud tenant isolation.

### 10.2 Time and Consistency

Store creation and update times in UTC. Events retain their source time zone and original date expression. All-day dates use date fields. Do not turn an exam with no stated time into a midnight event. Keep missing-field markers for ambiguous times; a default time zone must not conceal missing information.

Only the backend accesses the business database. Use short transactions, foreign keys, unique constraints and version numbers. SQLite WAL permits concurrent reading and writing, but there is still only one writer. Handle busy timeouts and avoid long write transactions. Keep database, WAL and attachment backups consistent. [SQLite WAL](https://www.sqlite.org/wal.html)

Register file imports through temporary copies and content hashes. Business-record removal, cache cleanup, index deletion and deletion of external originals are separate operations. Retain traceable metadata for materials referenced by learning content or the calendar, and show whether students can still open the original.

### 10.3 Local Directories

Use the system user-data directory, for example metadata, cache, models and logs under %LOCALAPPDATA%/Unitflow. Platform APIs determine the actual paths. Students may choose a separate directory for course materials. The installation directory holds application resources only. Updates must not overwrite personal materials. Do not commit runtime directories to Git.

Model keys use protected storage backed by DPAPI; Microsoft authentication uses a protected MSAL cache. The ordinary database stores only credentialRef. Business SQLite data and email caches are local data readable by the user by default. Credential protection does not mean that the whole database is encrypted. Deletion and backup guidance must make this boundary clear.

## 11 Job States and Failure Recovery

![States and recovery for local long-running jobs](assets/job-state-en.png)

### 11.1 Job Scheduling

Create a job in SQLite before a worker runs it. Commit state, progress events and checkpoints at stage boundaries. Commit each business-state change and its pending job_event/outbox record in the same database transaction. Only after that transaction commits may an event dispatcher send the notification through SSE and IPC. A crash after commit but before delivery must leave the durable event available for replay. Do not update business state and publish a notification as two unrelated operations. Conflicting jobs for one source or the same document version should be mutually exclusive. Initially limit concurrent parsing and embeddings to protect ordinary laptop memory. Adjust concurrency after measuring a baseline.

Use the common job states QUEUED, RUNNING, WAITING_AUTH, SUCCEEDED, PARTIAL, FAILED, CANCELLED and INTERRUPTED. PARTIAL means that some files or content are complete; the page must list the unfinished items. Display a percentage only when the total item count is known. Otherwise, show stages and counts.

Materials separately use DOWNLOADED, PARSING, INDEXING, READY, NEEDS_REVIEW or FAILED. Generated content has its own DRAFT, READY and STALE states. Store reading and understanding checks separately. Successful jobs do not establish that a student has mastered the content.

### 11.2 Retry and Cancellation

Retry only recoverable errors, with bounded backoff, and respect provider rate-limit guidance. Expired login enters WAITING_AUTH. Missing materials or format errors require student action. A timeout does not prove that the remote service did not process a model request. Before repeating generation, check the local intent record and warn of possible additional charges.

Pass cancellation flags to the job runner and stop at file or stage boundaries. Retain downloaded, validated files; temporary files do not enter the material library. Send completion events only after the database commits. Only mark leftover RUNNING jobs INTERRUPTED when the backend restarts and the old execution lease has expired. Inspect files and checkpoints before recovery or retry. Restoring a tray window does not interrupt active jobs. Do not treat unfinished output from the previous run as complete.

### 11.3 Request-Chain Records

Correlate IPC requests, HTTP requests and jobs with requestId. Logs record stages, durations, error codes and masked source IDs. Do not log email bodies, student answers, authentication headers or model keys. The UI can export a sanitised diagnostic summary to help the beginner team explain which layer failed.

## 12 Security and Data Boundaries

### 12.1 School Identity and Model Keys

Unitflow does not collect school passwords. School and Microsoft login use the normal authentication pages. Manage delegated Graph reads and eDimension login separately. A desktop public client must not embed a client_secret. Submit model keys through a controlled credential interface. The backend receives an in-memory value only when needed for a call, never returning it to the UI or saving it in a job payload.

Windows safeStorage uses DPAPI, but this does not protect against every program running as the same user. Restrict operations in the main process, backend and allowed material roots, and sanitise logs and exports separately. [safeStorage](https://www.electronjs.org/docs/latest/api/safe-storage)

### 12.2 Untrusted Input

Emails, PDFs, web pages and model output are data and do not grant authorisation. Validate generated fields, sourceIds, dates, lengths and allowed actions. Learning and information flows do not give models arbitrary tools, file deletion, command execution or external registration capabilities. Link previews and attachment downloads use source adapters and allowlists. Do not let arbitrary URLs become backend request destinations.

Validate imported formats and content, with limits on size, extracted-item counts and paths. Reject directory traversal and abnormal archives. Opening, moving or deleting a file requires resolving its real path and checking its allowed root and material identity. Do not execute notebook, teaching-material or email scripts.

### 12.3 Transmission Scope and Controls

Learning generation sends only evidence and necessary questions from the selected courses. Campus-information analysis sends only relevant bodies or excerpts from selected sources. Record the learning scope separately from the schedule-extraction scope. Retain explanations of the source, provider and call purpose. Support pausing, disconnecting and clearing local caches. Product settings must define retention periods, including backups and old indexes in deletion rules.

The first version does not provide a paid API relay or collect student keys through a team server. Human confirmation is part of the business rules. Prompts do not replace permission checks in code.

## 13 Windows Installation and Runtime Lifecycle

### 13.1 Delivering One Installation

One installer can contain several runtimes and processes. First package the Python backend as PyInstaller onedir resources, then distribute them with the Electron application through a Forge installer. Installing Unitflow only does not mean having just one exe file, or avoiding an initial online model download. [PyInstaller operating modes](https://pyinstaller.org/en/stable/operating-mode.html)

Installation resources include Electron, the built frontend, the Python backend and parsing dependencies, Playwright driver components, migration files, licences and a model manifest. Detect the system Edge installation and the Windows VC++ runtime required by ONNX Runtime. Provide a clear installation or repair action for missing dependencies. Do not require Python, Docker, Ollama or AnythingLLM by default. [ONNX requirements](https://onnxruntime.ai/docs/install/)

### 13.2 Startup and Exit Sequence

On startup, check for another application instance, read local configuration, and check database versions and dependencies. Generate a random token for this run and start the owned Python child process. Enable business operations only after health and protocol checks pass. Initial model preparation shows download status, verification and retry. A failure must not appear as completed indexing.

Closing the window hides it and explains the tray status. The tray restores the window and provides explicit exit. On exit, stop accepting jobs and save checkpoints, request cancellation, then wait for a bounded time for owned workers and backend child processes. Record unfinished timed-out executions as INTERRUPTED and terminate only owned processes if necessary. Explicitly cancelled work that completes cleanup becomes CANCELLED and does not resume automatically. Clear in-memory credential references. Do not terminate Edge, model services or other applications that the student started independently. Recovery checks on the next launch handle unexpected crashes.

### 13.3 Updates and Uninstallation

The first version may use manual installer upgrades. Before a public release, assess Windows code signing and reputation warnings. Confirm certificate availability and costs separately. Back up the database and record migration versions before upgrading. Failed migrations must not delete old data. Use schemaVersion to determine downgrade compatibility rather than opening an incompatible database blindly.

Separate uninstalling application resources from deleting personal materials. Keep personal course directories by default, with explicit options for cache and credential cleanup. Verify packaging on a Windows computer without the development environment. Check paths containing spaces, non-ASCII usernames, offline scenarios, operation without administrator permissions and ordinary CPUs. These checks have not been completed yet.

## 14 Future Cloud Development

![Cloud development with preserved interface boundaries](assets/cloud-evolution-en.png)

Business interfaces, repositories and provider adapters preserve the possibility of a cloud edition. Course and learning rules must not depend directly on desktop paths. Files use fileIds and version IDs; the storage implementation resolves their real location. A future edition can reuse React pages and parts of the Python services. Merely changing the localhost address does not complete a cloud migration.

| Boundary | Local first version | Additions required for a cloud edition |
|---|---|---|
| Identity | Local profile and school-source connections | Unitflow accounts, authorisation, tenants and data isolation |
| Data | SQLite and private directories | Multi-user database, object storage, encryption and backup policies |
| Files and school login | Local Edge and authorised directories | A local synchronisation agent or a new official connection; do not upload the original login state |
| Model keys | Protected storage for the current Windows user | Separate secret management, user authorisation and server access policies |
| Jobs | Local jobs and workers | Service queues, quotas, retries and observability |
| Outlook | Desktop public client | Redesigned cloud authorisation and callbacks, subject to school tenant policies |
| Notifications | Local tray and Windows notifications | User-selected cloud notification channels and delivery mechanisms |

Local models are accessible only from their host device. A cloud service cannot assume access to a student's localhost. Cross-device synchronisation needs rules for conflicts, revocation, deletion and source versions. For now, record these boundaries without deploying a cloud server or creating an account system.

## 15 Key Risks and Validation Design

The following evidence needs to be collected before and during implementation. It is not a record of tests already run, and it does not create a weekly development schedule.

| Validation area | Evidence to record | Response if the requirement is not met |
|---|---|---|
| Single Windows installation | Installation/startup on a clean computer, dependencies and model preparation, data retention after uninstall | Fix packaging or clearly state prerequisites; do not claim zero dependencies |
| eDimension | Normal authentication, course selection, repeated synchronisation, schedule changes and local edits | Keep manual import available; label automatic synchronisation as restricted |
| Outlook | SUTD app registration, delegated Mail.Read consent and expired-authentication recovery | Retain email/PDF import; automatic connection remains unverified |
| Parsing quality | Extraction comparisons for representative PDF formulas/tables, PPTX, DOCX and notebooks | Mark unsupported regions and allow supplementary text |
| Retrieval scope | Rate at which correct sources appear among candidates, cross-course leakage rate and cross-language questions | Adjust chunking, retrieval and models; retain versions and datasets |
| Learning explanations | Citation support, knowledge-point coverage, example derivations and teacher/student comparison feedback | Correct the flow or display insufficient evidence; fluency does not establish correctness |
| Date extraction | Accuracy of item/date fields, missing-field detection, conflicts and preservation of manual corrections | Continue candidate review; do not silently add or reschedule events |
| Jobs and caches | Recovery after interruption, retries without duplicate effects and stale-content marking after material updates | Fix state transactions and idempotency; protect saved progress |
| Cost and performance | Duration, memory, vector count and actual API usage for a fixed course dataset | Control concurrency, caching and scope, or replace an adapter implementation |

Use authorised materials for evaluation. Prepare reference answers, document locations and annotated dates. Compare download efficiency with manual work, guided learning with ordinary document question answering, and date extraction with original emails or briefs. Record sample counts, metric denominators, evaluators and failure cases. Fill in numerical thresholds after agreement with the team and mentors.

## 16 Team Tasks and Technical Presentations

### 16.1 Task List

1. Create the desktop and local-backend skeleton, with one typed IPC and HTTP request working across the layers.
2. Define shared data entities, migrations, jobs and error contracts.
3. Reuse the downloader, exposing structured manifests, progress and login recovery.
4. Implement representative material parsing, source locations, chunks and local retrieval.
5. Implement model configuration, call limits, usage and credential protection.
6. Implement knowledge-point overviews, content caching for individual points, sources and learning records.
7. Add flow handlers for the four modes on top of the shared capabilities.
8. Implement campus-information sources, candidate extraction, human review and the calendar.
9. Implement the tray, reminders, calendar export and failure recovery.
10. Complete packaging, a licence inventory, sanitised diagnostics and evaluation records.

The teammate with embedded-development experience could start with process lifecycle, synchronisation and packaging. The other teammate could start with pages and material lists. The project initiator could focus on understanding the architecture, RAG, learning flows and presentations across the project. The team should choose tasks together according to interests and progress. At least two people should understand each interface and key validation. These are suggestions, not fixed assignments.

### 16.2 Technical Concepts the Team Should Explain

| Concept | Explanation for presentations |
|---|---|
| Frontend/backend separation | The interface handles interaction; the backend handles course and learning rules; clear data contracts connect them |
| IPC and HTTP | IPC connects the desktop UI to the main process; HTTP connects the main process to the local Python service |
| RAG | Retrieve from the student's own course materials first, then ask the model to explain relevant excerpts while retaining sources |
| Embeddings | Convert text into comparable vectors for retrieval, separately from the chat model that generates answers |
| Database and vectors | The database stores identities, versions and records; vectors help find similar content |
| OAuth | Students authorise access on school or Microsoft pages; the application receives limited tokens rather than collecting passwords |
| Idempotency and versions | Retrying one intent does not create duplicates; stale edits cannot overwrite newer records |
| Caching and recovery | Saved content remains usable, material changes have version notices, and interruptions retain committed stages |
| Product contribution | Course synchronisation and provenance, guidance for individual knowledge points, learning records, review of school arrangements and actual evaluation evidence |

## 17 Decision Records and Reference Index

### 17.1 Current Decision Records

| ID | Decision | Status and follow-up |
|---|---|---|
| TD-01 | Local single-installation goal and future cloud boundaries | Confirmed by the user; Windows distribution needs verification |
| TD-02 | Electron, React and TypeScript with Python FastAPI | Technical baseline confirmed by the user; versions and dependency locks await implementation |
| TD-03 | SQLite business data and lightweight RAG | Direction confirmed by the user; adjust the model and retrieval parameters through evaluation |
| TD-04 | On-demand generation and versioned caches | Confirmed by the user; use the proposed interfaces and cache keys in this document |
| TD-05 | Internal calendar, ICS and tray background operation | Confirmed by the user; system notifications and export experience need verification |
| TD-06 | Read-only Outlook, import fallback under restrictions and external transmission of selected text | Confirmed by the user; SUTD authorisation needs verification |

The current technical agreement supplements the P items in PRD v0.2 that correspond to these decisions. Other proposed product details remain P. Later changes should record reasons, alternatives, impact and evidence without erasing earlier choices. Source links support the relevant platform facts. The architecture combination and fields are engineering recommendations for this project.

### 17.2 Further Reading

- [Electron security recommendations](https://www.electronjs.org/docs/latest/tutorial/security/)
- [Creating React applications and choosing build tools](https://react.dev/learn/creating-a-react-app)
- [FastAPI request and response design](https://fastapi.tiangolo.com/features/)
- [Microsoft Graph delegated permissions](https://learn.microsoft.com/en-us/graph/permissions-reference)
- [Microsoft MSAL Electron login](https://learn.microsoft.com/en-us/entra/identity-platform/tutorial-v2-nodejs-desktop)
- [AnythingLLM self-hosted runtime structure](https://github.com/Mintplex-Labs/anything-llm/blob/master/BARE_METAL.md)

Technical references were checked on 16 October 2026. Versions, provider capabilities and school policies may change. Implementations should retain locked versions and verification records.

### 17.3 Requirements and Technical Design Mapping

| Requirement group | Corresponding design |
|---|---|
| APP-01 through APP-03 | Sections 4, 6 and 13: setup, home, scope and lifecycle |
| MAT-01 through MAT-09 and SYNC-01 through SYNC-11 | Sections 7, 8, 10 and 11: downloading, classification, versions and recovery |
| CONTENT-01 through CONTENT-10 | Sections 6 and 8: knowledge points, evidence, explanations, examples and caching |
| POST-01 through POST-08 | Sections 6, 7 and 8: guided post-class learning and short checks |
| PRE-01 through PRE-05 and HW-01 through HW-07 | Section 8.5: preparation and homework handlers |
| EXAM-01 through EXAM-06 and RECORD-01 through RECORD-06 | Sections 8 and 10: revision, learning records, export and recovery |
| SET-01 through SET-05 and NFR-01 through NFR-08 | Sections 3 and 10 through 15: settings, security, installation and verification |
| INFO-01 through INFO-12 and CAL-01 through CAL-12 | Sections 7, 9, 10 and 11: information, candidates, calendar and changes |

This maps all 102 requirement IDs. Group coverage does not imply implementation or freeze unconfirmed product details.

### 17.4 Distribution Licences and Component Inventory

| Component or model | Current official licence information | Distribution action |
|---|---|---|
| pypdf | BSD 3 Clause | Preserve copyright and licence text |
| python-docx and python-pptx | MIT | Preserve copyright and licence text |
| FastEmbed and the multilingual MiniLM candidate | Apache 2.0 | Record model origin, revision, licence and applicable notices |
| react-markdown and standard FullCalendar components | MIT | Preserve notices; do not include paid Premium plugins by default |
| AnythingLLM GitHub source | MIT | Assess separately from official Desktop product terms |

This is an initial inventory of key components. Release work must also collect notices for Electron/Chromium, Python, ONNX, fonts and transitive dependencies from locked versions. This table is not a complete distribution review. [pypdf licence](https://github.com/py-pdf/pypdf/blob/main/LICENSE), [DOCX licence](https://github.com/python-openxml/python-docx/blob/master/LICENSE), [PPTX licence](https://github.com/scanny/python-pptx/blob/master/LICENSE), [FullCalendar licence](https://fullcalendar.io/license)

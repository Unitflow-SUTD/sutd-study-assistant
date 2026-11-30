# Part One Course Downloading and Organisation

This part acquires, classifies and maintains eDimension course files and personal documents. Notification summaries and calendar arrangements belong to Part Three. Existing MAT and SYNC IDs are retained.

## 1 Objectives and Scope

Students select courses, complete school authentication, download and classify files, correct assignments, identify updates and find materials ready for learning. Proposed login, trigger and storage rules retain P labels.

## 2 Student Workflow

![Course downloading and organisation workflow](../assets/course-flow-en.png)

Students select courses and storage, complete normal school authentication and start synchronisation. Files are downloaded, classified and prepared with visible status. Uncertain classification is held for correction; personal notes can join the same library. Download completion and learning readiness remain distinct.

## 3 Courses and Personal Materials

**MAT-01 Course and Week Navigation C**

Users can choose a course and week to view its materials and learning modes. Acceptance points: The current course and week are always visible. Changing the scope must not silently mix materials from other courses into the current learning content.

**MAT-02 Material Directory P**

Each material displays its title, source, course, week, type, last updated time, and processing status. Acceptance points: Users can distinguish school materials, personal notes, and external supplementary materials. Unknown fields are explicitly marked as unconfirmed.

**MAT-03 Automatic Classification C**

Downloaded materials are automatically placed into browsable categories. Suggested classification dimensions are course, week, and material type. Acceptance points: Classification results can be inspected. Files whose week or type cannot be determined reliably go into an area awaiting organisation; missing classification information must not be invented.

**MAT-04 Manual Classification Corrections P**

Users can change a material's week, type, display name, and tags. Acceptance points: Changes affect the relevant retrieval and learning scope. The rule for retaining manual classification during subsequent synchronisation is visible, and user corrections are not silently overwritten.

**MAT-05 Personal Document Import C**

Users can add their own study documents and assign a course and week. Acceptance points: Import results are visible. Users receive a handling prompt when the same material is added again. Unsupported files have a clear explanation of why they are unsupported.

**MAT-06 File Formats and Capability Matrix P**

Proposed formats are text-based PDF, DOCX, PPTX, Markdown, plain text, and Notebook files. Acceptance points: Each format separately states its level of support for text, formulas, tables, images, and source locations. Scanned documents or incompletely parsed materials are clearly marked. The final format list is an open decision.

**MAT-07 Browsing and Search P**

Users can find or filter materials by name, course, week, type, source, and processing status. Acceptance points: No search results can be distinguished from processing that has not yet finished. Users can open the original file or an available preview from a material record.

**MAT-08 Learning Material Scope P**

For a learning session, users can select all materials for the current week or specific files and exclude irrelevant materials. Acceptance points: The selected scope is visible before learning begins. After the scope changes, the product prompts users about whether the knowledge content needs updating.

**MAT-09 Removal and Original File Protection P**

Users can remove materials from the learning library. Acceptance points: Removing a material record and deleting its original file are separate operations. Original files are retained by default. When original file deletion is involved, the product explains the effect and requires confirmation.

## 4 Automatic Downloading and Synchronisation

**SYNC-01 Select Courses to Synchronise C**

Users can select eDimension courses they are authorised to access and automatically obtain their materials. Acceptance points: The selected scope is visible. Unselected courses are not downloaded automatically. Access failures provide actionable guidance.

**SYNC-02 School Login and Reauthentication P**

When needed, users are directed through the school's normal login and authentication process. EASE is the school's login system. The instructor has suggested that it may help address the TOTP issue; the specific procedure remains to be verified. Acceptance points: Synchronisation pauses and asks the user to log in again when authentication expires. The product does not claim that it can already complete MFA automatically.

**SYNC-03 Automatic Download Triggers P**

The suggested baseline is that, once a user starts a synchronisation, downloading and classification complete automatically. Checking at startup and periodic background synchronisation are configurable behaviours. Acceptance points: The trigger method, scope, and last check time are visible. Scheduled synchronisation can be disabled. The user will confirm the exact combination of triggers.

**SYNC-04 Download Progress and Results P**

Synchronisation shows states such as checking, queued for download, downloading, completed, skipped, and failed. Acceptance points: Users can inspect the counts and files that are new, updated, unchanged, or failed in the current run. Discovered links must not be counted directly as successful downloads.

**SYNC-05 Duplicate File Detection P**

Repeated synchronisation of the same attachment should avoid unnecessary copies. Acceptance points: Repeated runs produce stable results. Different files with the same name in different weeks retain their separate identities. A shared filename must not be the only basis for duplicate detection.

**SYNC-06 Material Updates and History P**

Changes to the content of school materials are detected and explained. Acceptance points: Updates do not silently overwrite user notes. Older learning content can indicate that the source material version has changed. The user will confirm whether versions are retained or replaced.

**SYNC-07 Incomplete Classification and Nested Locations P**

Synchronisation retains materials' course-page locations and available week information. Acceptance points: Original location information is retained when folders are nested or names are inconsistent. Materials that cannot be mapped can be organised manually. Reasons for skipping items can be inspected.

**SYNC-08 Interruption and Retry P**

Users can stop a task and retry after a failure. Acceptance points: Completed files are retained after stopping. Failed files can be retried individually. A subsequent synchronisation must not treat partially downloaded files as complete materials.

**SYNC-09 Materials Removed by the School P**

The product indicates a status change when materials are removed at the school source or the user loses access. Acceptance points: Existing local files are retained by default and their source status is labelled. A single network failure must not be treated as evidence that the school has deleted a material.

**SYNC-10 Resynchronisation and Local Edits P**

Resynchronisation needs explicit handling rules when users manually modify or move downloaded files. Acceptance points: User edits are not silently overwritten. Missing or moved local files can be identified. Conflict handling offers clear choices such as retaining a file, saving another copy, or linking the material to its file again.

**SYNC-11 Downloaded and Ready-to-Learn States P**

The product separately shows whether a file has been downloaded and whether its material is ready for learning. Acceptance points: A material whose parsing or preparation failed cannot be shown as ready. When preparation is partially complete, the product makes clear which materials will participate in the current learning session.

## 5 Exceptions and Acceptance

These are proposed acceptance scenarios, not executed results or claims about an implemented application.

| Scenario ID | Action | Expected Observation |
|---|---|---|
| AC-01 | Select a course and synchronise twice | Downloading and classification results can be inspected; unchanged attachments have no unnecessary copies |
| AC-02 | Two weeks contain different attachments with the same name | Both materials retain their identities and assignments |
| AC-03 | Login expires during synchronisation | The user is asked to log in again; local materials and completed downloads are retained |
| AC-04 | Import personal notes and correct their week | The material scope and learning content use the correct assignment |

On expired login, interrupted downloads, uncertain classification or unreadable materials, preserve completed work, show the reason and offer recovery. Model failure should not prevent browsing saved materials.

## 6 Open Decisions

These rules remain open for review; confirmed sources and core capabilities are not being reopened.

| ID | Decision Required | Current Proposal |
|---|---|---|
| DQ-01 | Whether automatic downloading is triggered by a click, startup, or schedule | At minimum, complete it automatically after the user starts it; make other triggers configurable |
| DQ-02 | Classification directories and handling of unrecognised weeks | Course, week, and type; put unrecognised items into an area awaiting organisation |
| DQ-03 | Priority of manual classification versus later synchronisation | Retain user corrections and flag conflicts |
| DQ-04 | Supported formats and the scope for scanned documents and charts | Publish capabilities by format without promising that all content can be read |
| DQ-11 | Whether material updates retain historical versions and older learning content | Retain traceable information and let users decide whether to regenerate |
| DQ-15 | EASE's specific TOTP support and login procedure | Verify the school's normal procedure without assuming automatic authentication |

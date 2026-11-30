# Unitflow Product Requirements

English v0.2  15 October 2026

## 1 Purpose and Confirmation Status

The team defines three core capabilities for Unitflow: course downloading and organisation, a learning assistant, and campus information with a calendar. This document organises the complete requirements into three parts for separate review. Shared settings, data boundaries and connections are defined consistently across them.

Confirmed campus sources are Outlook email, automatically collected eDimension information, and arrangements in PDFs, including midterm and final dates stated in course briefs. Access scope, date interpretation, reminders and external calendar behaviour remain open details.

C marks functional intent confirmed by the user or team; P marks proposed details. C does not finalise every acceptance interaction. All scenarios define requirements, not implemented or measured results. Requirements are organised by function without development-week allocation or fixed assignments. Technical documentation follows confirmation.

All 78 requirements from v0.1 retain their IDs, with new INFO and CAL items. Word and this combined document provide the complete review version; parts contains synchronised extracts. Cite IDs when editing and keep both languages and extracts aligned. The v0.1 documents remain historical versions.

## 2 Product Positioning and Three Core Capabilities

The primary users are SUTD students, initially validating requirements with one ML course in the MTD programme. The product direction remains a standalone Windows application, with an Edge extension as a future entry point.

| Core | Student Goal | Main Inputs and Outputs |
|---|---|---|
| Part One Course Downloading and Organisation | Reduce downloading and filing effort and find complete versioned materials | eDimension files and personal documents become an organised course library |
| Part Two Learning Assistant | Use personal materials for preparation, consolidation, homework and revision | Selected materials and records produce explanations, relationships, examples, checks and learning records |
| Part Three Campus Information and Calendar | Find notices and exam arrangements and organise verifiable dates | Outlook, eDimension and PDF briefs produce summaries, candidate arrangements and confirmed calendar entries |

The parts can be used separately. Learning uses selected available materials; information and calendar use does not require completing a learning workflow. Official exams, activities and deadlines are labelled separately from personal study plans. Confirming a local record does not reply to mail, register, accept an invitation or submit work.

Paid subscriptions, API resale or paid gateways, instructor administration, expansion to other institutions and automatic homework submission remain outside scope. Advanced OCR, audio and video processing, cross-device synchronisation and extensions remain separate candidates.

## 3 Capability Map and Entry Points

| Module ID | Part and Responsibility | Dependencies or Connections |
|---|---|---|
| course-materials | Part One Course files and personal documents | No internal prerequisite |
| study-content | Part Two Knowledge explanations relationships and examples | course-materials |
| learning-records | Part Two Position exercises and review needs | study-content |
| post-class-review | Part Two Guided post-class review | study-content and learning-records |
| pre-class-prep | Part Two Preparation | study-content and learning-records |
| homework-guidance | Part Two Homework support | study-content and learning-records |
| exam-review | Part Two Exam revision | study-content and learning-records |
| campus-information | Part Three Outlook eDimension and PDF information | May link existing course-materials PDFs; collection can be used independently |
| calendar-planning | Part Three Candidate arrangements and calendar | campus-information; may link confirmed personal study plans |

These are product capability names, not predetermined code modules, APIs or database tables. Home provides three core entry points with shared settings, source status and original evidence links.

![Relationships between the three core capabilities](assets/three-core-flow-en.png)


## 4 Part One Course Downloading and Organisation

This part acquires, classifies and maintains eDimension course files and personal documents. Notification summaries and calendar arrangements belong to Part Three. Existing MAT and SYNC IDs are retained.

### 4.1 Objectives and Scope

Students select courses, complete school authentication, download and classify files, correct assignments, identify updates and find materials ready for learning. Proposed login, trigger and storage rules retain P labels.

### 4.2 Student Workflow

![Course downloading and organisation workflow](assets/course-flow-en.png)

Students select courses and storage, complete normal school authentication and start synchronisation. Files are downloaded, classified and prepared with visible status. Uncertain classification is held for correction; personal notes can join the same library. Download completion and learning readiness remain distinct.

### 4.3 Courses and Personal Materials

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

### 4.4 Automatic Downloading and Synchronisation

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

### 4.5 Exceptions and Acceptance

These are proposed acceptance scenarios, not executed results or claims about an implemented application.

| Scenario ID | Action | Expected Observation |
|---|---|---|
| AC-01 | Select a course and synchronise twice | Downloading and classification results can be inspected; unchanged attachments have no unnecessary copies |
| AC-02 | Two weeks contain different attachments with the same name | Both materials retain their identities and assignments |
| AC-03 | Login expires during synchronisation | The user is asked to log in again; local materials and completed downloads are retained |
| AC-04 | Import personal notes and correct their week | The material scope and learning content use the correct assignment |

On expired login, interrupted downloads, uncertain classification or unreadable materials, preserve completed work, show the reason and offer recovery. Model failure should not prevent browsing saved materials.

### 4.6 Open Decisions

These rules remain open for review; confirmed sources and core capabilities are not being reopened.

| ID | Decision Required | Current Proposal |
|---|---|---|
| DQ-01 | Whether automatic downloading is triggered by a click, startup, or schedule | At minimum, complete it automatically after the user starts it; make other triggers configurable |
| DQ-02 | Classification directories and handling of unrecognised weeks | Course, week, and type; put unrecognised items into an area awaiting organisation |
| DQ-03 | Priority of manual classification versus later synchronisation | Retain user corrections and flag conflicts |
| DQ-04 | Supported formats and the scope for scanned documents and charts | Publish capabilities by format without promising that all content can be read |
| DQ-11 | Whether material updates retain historical versions and older learning content | Retain traceable information and let users decide whether to regenerate |
| DQ-15 | EASE's specific TOTP support and login procedure | Verify the school's normal procedure without assuming automatic authentication |

## 5 Part Two Learning Assistant

This part supports preparation, post-class review, homework guidance and exam revision using course and personal materials. The four modes and confirmed post-class workflow are retained. Record, question-source and other interaction details remain labelled C or P.

### 5.1 Objectives and Student Workflow

Students choose a course and learning scope, enter the mode they need, inspect explanations, sources and examples, complete or skip permitted checks, and save their learning records. The detailed post-class flow appears below.

### 5.2 Shared Learning Content

**CONTENT-01 Derive Knowledge Points from Materials C**

The product organises a list of knowledge points from the selected course, week, and personal study documents. Acceptance points: Each knowledge point has a name, brief summary, and supporting materials. Missing materials or unfinished processing are clearly explained.

**CONTENT-02 Confirm and Edit the List P**

Users can confirm, add, remove, rename, or reorder knowledge points. Acceptance points: User adjustments are retained. Before generating a new list, the product explains whether it will replace the existing list. Manually added entries identify their source or state that no source is linked.

**CONTENT-03 Detailed Knowledge Explanations C**

Each knowledge point includes an explanation, with formula symbols, conditions of use, and common misconceptions explained where needed. Acceptance points: The depth matches the current materials. Users can ask follow-up questions. Definitions absent from the materials must not be presented as the instructor's original wording.

**CONTENT-04 Relationships to Earlier and Later Knowledge C**

The product shows relationships between a knowledge point and surrounding content. The suggested interpretation is prerequisite concepts, later applications, and related concepts in the same week. Acceptance points: Each relationship has a brief explanation. Concepts from other weeks identify their week. Users can revisit related knowledge points that already exist. The user will confirm the final meaning of these relationships.

**CONTENT-05 One Representative Worked Example C**

Each knowledge point provides at least one representative worked example, including the question, approach, step-by-step working, and a check of the result. Acceptance points: The example states which knowledge point it illustrates. Formulas, steps, and conclusions can be viewed progressively. The example's source and generation method can be distinguished.

**CONTENT-06 Sources of Examples and Exercises P**

Usable course examples are preferred. When no example is available, the product may suggest a newly generated question. Acceptance points: The question source, solution source, and method of generating feedback are labelled separately. An original course question paired with a generated solution must not be labelled in its entirety as a course-provided solution. Newly generated questions are labelled as AI-generated, and solutions that cannot be verified are marked as requiring a check. Users can report problems and request regeneration. Whether newly generated questions are permitted remains to be confirmed. If no usable example is available and newly generated questions have not been permitted, the example is marked as awaiting supplementation and users can continue reading the explanation.

**CONTENT-07 Traceable Sources C**

Users should be able to inspect the supporting evidence for summaries, explanations, and content that cites course conclusions. Acceptance points: The file and any reliably identifiable location are displayed. Document-level sources are used when page numbers cannot be determined. The original can be opened, or the product explains why it cannot be opened.

**CONTENT-08 Insufficient Evidence and Conflicting Materials P**

The product explains specific uncertainties when materials are insufficient, notes disagree with slides, or versions conflict. Acceptance points: Quoted or cited materials are distinguished from supplementary explanation. Conflicts show the respective sources. Personal notes must not silently be treated as official course answers.

**CONTENT-09 Explanation Depth and Language P**

Users can choose concise or detailed explanations and ask for a different way of explaining something. Acceptance points: Adjusting the explanation does not change its factual basis. Interface and explanation languages are set separately. Chinese and English terminology may be shown together; the supported language scope remains to be confirmed.

**CONTENT-10 Content Updates and Consistency P**

After materials change, the product indicates which knowledge points, explanations, or questions may need updating. Acceptance points: Older content retains a source-material version label. Updating the list does not directly erase existing learning records. Any suggestion to repeat exercises includes a reason.

### 5.3 Post Class Review

The main user flow in this section is confirmed: open the software, select a week, enter post-class consolidation, and first view the knowledge summary. Choose a single knowledge point or study everything from the beginning. Each knowledge point includes a detailed explanation, relationships, and one representative worked example, followed by an optional short exercise.

![Post-class consolidation learning workflow](assets/post-class-flow-en.png)

**POST-01 Weekly Knowledge Overview C**

The post-class consolidation entry first presents the current week's knowledge summary. Acceptance points: Users can browse all entries. Each entry has a name and summary. When no material is available, the product provides a clear next action.

**POST-02 Two Learning Entry Points C**

Users can select a single knowledge point or study all points in order. Acceptance points: Both entry points lead to the same knowledge-point content. Studying from the beginning shows the current position and total number of points. Students can return to the overview and select another entry.

**POST-03 Knowledge-Point Learning Page C**

The learning page contains detailed explanation, relationships to surrounding knowledge, and a representative worked example. Acceptance points: These three parts are directly accessible. Supporting materials can be inspected. Long formulas, code, and extended derivations remain readable.

**POST-04 Short Exercise after the Example C**

A short exercise follows the representative worked example to check understanding. Acceptance points: The question and expectations are clear before submission. Feedback and explanation are provided after submission. The check corresponds to the knowledge point just studied.

**POST-05 Allow and Record Skipping C**

Users can skip the short exercise and continue learning. Acceptance points: Skipping is recorded as understanding not yet checked. It is not recorded as a correct answer or mastery. Users can return later to complete the exercise.

**POST-06 Additional Guidance after Errors P**

When an answer has a problem, the product identifies a possible specific difficulty and provides a targeted explanation. Acceptance points: Feedback refers to the student's answer. Users can view a hint or try again. The product states when it cannot make a reliable judgement.

**POST-07 Independent Navigation, Pause, and Resume P**

Users can move backwards and forwards, pause, and resume. Acceptance points: The last position and exercise attempts are saved. On reopening, users can continue or start again. After revisiting a prerequisite, they can return to their original learning position.

**POST-08 Weekly Learning Summary P**

At the end, the product summarises knowledge points that have been studied, not studied, had their checks skipped, or need revisiting. Acceptance points: Each item links back to its content. Learning completion and check results are shown separately. Browsing all pages is not treated as mastering all knowledge.

### 5.4 Pre Class Preparation

The existence of preparation mode is confirmed; the interaction details below are proposals. When materials are insufficient, the product uses an available course outline or user-specified materials and clearly states the scope covered by the preparation.

**PRE-01 Preparation Scope P**

Users select the upcoming week or materials and enter preparation mode. Acceptance points: The materials used are shown. The product does not invent a course schedule when slides have not yet been released. Students can adjust the preparation scope.

**PRE-02 Learning Objectives and Content Overview P**

The product provides objectives and main concepts for the preparation session. Acceptance points: Objectives correspond to the materials. Course objectives stated in the materials are distinguished from learning objectives suggested by the software.

**PRE-03 Prerequisite Knowledge Check P**

A small number of questions or a self-assessment checks prerequisite concepts. Acceptance points: Users can skip the check. Results affect only the suggested path. Insufficient checks do not prevent users from continuing preparation.

**PRE-04 Adjust Explanations to the Student's Foundation P**

Based on check results and user choices, the product suggests reviewing foundations or proceeding directly to new content. Acceptance points: Recommendations include a reason. Users can choose a different path. Unchecked prerequisites are not assumed to have been mastered.

**PRE-05 Questions to Take into Class P**

At the end, the product collects key concepts, unresolved questions, and content to pay attention to during class. Acceptance points: The list can be edited and saved. Items can be linked to sources. These unresolved questions can be viewed during post-class consolidation.

### 5.5 Homework Guidance

Homework guidance mode is confirmed. The complete product supports students as they progressively understand questions, work through derivations, or write code. Specific question types and the depth of hints remain to be confirmed.

**HW-01 Questions and Existing Attempts P**

Students can select or supply a homework question and add their existing attempt. Acceptance points: The question scope is clear. The product asks for additional information when formulas or code cannot be read reliably. Students can select the current question in an assignment containing multiple questions.

**HW-02 Confirm the Question and Goal P**

The product first organises the given information, what must be solved, and the knowledge points that may be involved. Acceptance points: Users can correct the interpretation. Inferred conditions are not presented as information explicitly given in the question.

**HW-03 Identify the Difficulty P**

The product asks or uses the existing attempt to identify whether the difficulty concerns a concept, method, calculation, reasoning, or code. Acceptance points: It clarifies first when information is insufficient. Students can directly specify the step where they need help.

**HW-04 Layered Hints and Step-by-Step Guidance P**

The product provides the next idea, hint, or explanation of a step according to the student's current progress. Acceptance points: Students can ask for more detailed hints. Hints link to relevant knowledge points and materials. The rule for displaying a complete answer will be selected from the open decisions.

**HW-05 Check Student Steps P**

After students submit an intermediate step, the product identifies parts it can confirm as correct and specific problems. Acceptance points: Reasoning errors are distinguished from unclear expression. Feedback provides a direction for correction. Code or calculation results that cannot be confirmed are explicitly identified.

**HW-06 Code and Mathematics Presentation P**

The product supports readable code blocks, mathematical expressions, and step-by-step derivations. Acceptance points: Students can copy the content they need. Code that has not actually been executed must not be claimed to have been verified by running it. Automatic execution of user code requires separate technical and product boundaries.

**HW-07 Knowledge Review after Homework P**

At the end, the product collects the knowledge points used, reasons for errors, and optional supplementary exercises. Acceptance points: Records are linked to the current question. Students can return to knowledge-point learning. Students can correct the software's judgement about their difficulty.

### 5.6 Exam Review

Exam revision mode is confirmed; the following workflow is proposed. Students confirm the revision scope. The frequency with which content appears in materials must not be presented as an exam priority explicitly stated by the instructor.

**EXAM-01 Confirm Exam Scope P**

Users select a course, weeks, materials, or knowledge points as the revision scope. Acceptance points: The scope list is shown before starting. The scope can be adjusted. Content outside the selected scope is clearly visible.

**EXAM-02 Revision Knowledge List P**

The product organises knowledge points, key relationships, and necessary formulas or methods within the scope. Acceptance points: Sources can be inspected. Uncertainty about exam coverage is clearly stated. Users can add content emphasised by the instructor and label the source of that information.

**EXAM-03 Use Personal Learning Records P**

The product prioritises suggestions for content with more errors, unchecked understanding, or student-marked difficulty. Acceptance points: Recommendations explain their basis. A general revision path is available when there are no learning records. Users can adjust the order.

**EXAM-04 Revision Time and Pace P**

Users can supply an exam date and available study time to obtain an adjustable revision schedule. Acceptance points: The schedule covers the selected scope. Trade-offs are explained when time is insufficient. The product does not promise that a plan guarantees grades.

**EXAM-05 Revision Exercises and Short Quizzes P**

The product offers exercises by knowledge point or combined topic, with feedback and further attempts. Acceptance points: Sources of questions and answers can be distinguished. Results lead back to the relevant knowledge points. Skipped items and incorrect items are recorded separately.

**EXAM-06 End-of-Revision Summary P**

The product shows revision coverage, unchecked content, and suggested items to revisit. Acceptance points: Coverage percentages have a clear denominator. Completion is not a grade prediction. Users can continue an unfinished topic.

### 5.7 Learning Records and Personalisation

**RECORD-01 Save Learning Position P**

Learning positions are saved by course, week, mode, and knowledge point. Acceptance points: Students can resume after a normal shutdown. Save failures produce a notification. Users can choose to start again without having to delete old records.

**RECORD-02 Separate Completion from Understanding Checks P**

Content learning status and exercise check status are recorded separately. Acceptance points: Reading can be completed while understanding remains unchecked. Skipped, incorrect, and correct outcomes are not conflated. One correct answer is recorded as the result of that check and is not automatically equated to lasting mastery. The user will confirm the status names and the rules for deciding revision recommendations.

**RECORD-03 Save Attempts and Feedback P**

The product saves questions, student attempts, times, hints used, and feedback summaries. Acceptance points: Earlier attempts can be viewed. Repeating an exercise does not directly erase its history. Scores that have not been reliably verified retain an explanatory note.

**RECORD-04 Student-Initiated Labels P**

Students can mark content as needing revision, understood, or subject to disagreement with the feedback. Acceptance points: Self-assessment and exercise results remain separate. The product explains the basis when labels affect later recommendations. Users can undo labels.

**RECORD-05 Explain and Control Recommendations P**

Personalised recommendations explain which learning records inform them and allow students to make adjustments. Acceptance points: Students can ignore recommendations. Insufficient materials or records must not lead to overly certain judgements about an individual's ability.

**RECORD-06 Reset and Export P**

Users can reset records for a learning session and export a readable learning summary. Acceptance points: The scope and effect are explained before resetting. Exports contain no keys or login information. The scope of backups and cross-device restoration will be confirmed separately.

### 5.8 Connections to the Other Parts

Learning uses selected, available materials from Part One. Exam dates may reference reviewed school arrangements from Part Three, while revision plans remain personal suggestions. Calendar additions follow Part Three confirmation rules. Completion, exercise results and student self-assessment are recorded separately.

### 5.9 Exceptions and Acceptance

These are proposed acceptance scenarios, not executed results or claims about an implemented application.

| Scenario ID | Action | Expected Observation |
|---|---|---|
| AC-05 | Choose one knowledge point from the weekly overview, then study from the beginning | Both entry points work, content is consistent, and navigation and progress are clear |
| AC-06 | Study a knowledge point and open its representative worked example | Detailed explanation, relationships, one example, and sources can all be found |
| AC-07 | Submit a short exercise, retry after an incorrect answer, and skip another exercise | Attempts, feedback, skipping, and completion are recorded separately |
| AC-08 | Prepare when next week's slides are unavailable | The product states the material scope and gaps and does not invent a course schedule |
| AC-09 | Supply a homework question and an incorrect intermediate step | The question is confirmed first, guidance targets the difficulty, and uncertain judgements are labelled |
| AC-10 | Select an exam scope and view revision suggestions | The scope and recommendation basis can be inspected, and the order can be adjusted |

When evidence, models, examples, feedback certainty or source access are insufficient, explain the limit, preserve progress, and allow additional materials, review or another attempt.

### 5.10 Open Decisions

These rules remain open for review; confirmed sources and core capabilities are not being reopened.

| ID | Decision Required | Current Proposal |
|---|---|---|
| DQ-05 | Whether knowledge points may be added, removed, or reordered | Allow these changes and retain them |
| DQ-06 | What relationships to surrounding knowledge specifically mean | Prerequisites, later applications, and related concepts in the same week |
| DQ-07 | Whether clearly labelled AI-generated examples are acceptable | Let users choose and retain verification status |
| DQ-08 | Short exercise types, feedback depth, and judgement rules | A small number of short questions, allow skipping, and explain the basis for judgements |
| DQ-09 | Whether complete homework answers may be shown and when | Default to layered hints and progressively expand on request |
| DQ-10 | Status names for learning completion, exercise results, and self-assessment | Record separately without automatically equating them to mastery |

## 6 Part Three Campus Information and Calendar

This part covers the confirmed third core capability. C marks confirmed functional intent; P marks proposed details for review. The confirmed sources are Outlook email, information collected automatically from eDimension, and PDF documents such as course briefs containing midterm and final exam dates. Connection methods, collection scope, confirmation rules and external calendar behaviour remain to be agreed.

### 6.1 Objectives and Boundaries

Help students collect school information within a scope they authorise, identify important notices and arrangements, and turn relevant events and deadlines into calendar records whose evidence can be checked. This part can be used independently of guided learning.

| Capability | Student outcome | Boundary with the other parts |
|---|---|---|
| Information collection | A searchable list of Outlook messages, eDimension information and relevant PDF content | Course attachments and existing PDFs are linked to Part One rather than unnecessarily imported again |
| Arrangement extraction | Exams, activities and deadlines with dates, locations and source passages | Extracted fields remain drafts until the applicable confirmation rules are satisfied |
| Calendar | Confirmed events and deadline records | AI study plans from Part Two are labelled separately from school-issued arrangements |

Reading information, using selected content with a model, recording an internal calendar entry, and writing to an external calendar are separate permissions. This part does not specify an email API, an authentication mechanism or automatic MFA. Email replies, registration, accepting invitations, submitting work and making attendance commitments are outside the defined workflow.

### 6.2 Information Collection and Reading

**INFO-01 Three Confirmed Information Sources C**

Students can collect and inspect Outlook email, automatically collected eDimension information, and arrangements stated in PDF documents. Acceptance points: Each item identifies its source and collection status. Original evidence can be opened or located. Access is limited to the student's connected and selected sources.

**INFO-02 Source and Collection Scope P**

Students select accounts, mailbox folders, history ranges, eDimension courses or pages, and PDFs to analyse. Acceptance points: Scope is visible before collection. Unselected sources are not connected automatically. Expanding scope requires an explicit user action; reading all historical or unrelated personal email is not the default.

**INFO-03 Connection Status and Expired Login P**

Each source shows connected, login required, paused or failed status, with the student completing the source's authentication. Acceptance points: An expired connection pauses only that source and offers a recovery action. Previously saved information remains readable. The last successful collection time is visible. School login does not imply Outlook or calendar access.

**INFO-04 Update Checks and Results P**

Manual refresh is proposed, with optional periodic checks selected by the student. Acceptance points: Results distinguish collected, changed, unchanged and failed information. No update, a network failure and missing authorisation are separate states. Refresh failure must not be presented as no new information.

**INFO-05 Information List and Filters P**

Show titles, sources, senders or publishers, publication or receipt times, courses or topics, and pending arrangements. Acceptance points: Students can search and filter by source, time, course and category. Uncertain course assignment is marked. Viewed status inside Unitflow does not silently change Outlook read status.

**INFO-06 Relevance and Importance P**

Proposed categories include course notices, assessments and deadlines, campus events and administrative arrangements. Acceptance points: Students can correct categories, hide or save items. Information not ranked important remains accessible. Suggested importance is explained and is not represented as an official school requirement.

**INFO-07 Summaries and Action Items P**

Provide concise summaries and possible actions, such as required materials or submission instructions. Acceptance points: Summaries link to original evidence. Missing conditions or destinations remain missing. The software must not invent registration requirements, submission methods or a student's completion status.

**INFO-08 Exam Dates and Other Arrangements C**

Extract explicitly stated exam, activity and deadline information from messages, eDimension pages and PDF briefs, including midterm and final arrangements. Acceptance points: Each date is associated with the relevant exam or event. Source passages and reliable PDF page or table locations are shown. Missing years, times, locations or ambiguous table structure are flagged rather than invented; document revision dates must not be mistaken for exam dates.

**INFO-09 Original Content and Document Links P**

Open original messages, pages and PDFs from summaries and candidate arrangements. Acceptance points: Preserve publisher and source-location information. Existing course PDFs and duplicated attachments are linked to their material identity rather than unnecessarily copied. Selecting a document for learning follows Part One's scope and processing rules; a notification summary is not automatically a learning source.

**INFO-10 Duplicate Information and Threads P**

Avoid duplicate records when the same information is collected again. Related replies, forwarded mail, notices and PDF references may be linked while retaining their sources. Acceptance points: Titles or dates alone are insufficient to merge records. Changes remain visible. Students can correct proposed associations and conflicting evidence.

**INFO-11 Corrections and Source Changes P**

When accessible email, eDimension information or a revised PDF explicitly changes or cancels an arrangement, associate the update and show its evidence. Acceptance points: Preserve the source and change time. A temporary access failure does not mean cancellation. Related calendar records enter a review process rather than changing silently.

**INFO-12 Pause Removal and Processing Boundaries P**

Students can pause collection and remove local information, separately choosing how to handle linked confirmed events. Acceptance points: Explain the affected records. Removing local information does not delete Outlook messages or school files. Source text, attachments and links are analysis inputs and cannot authorise replies, registration, RSVP, submission, external uploads or other commitments.

### 6.3 Candidate Arrangements and Calendar

**CAL-01 School Arrangements in a Calendar C**

Students can organise arrangements from Outlook, eDimension and PDFs into a calendar, including midterm and final exam dates. The proposed workflow creates candidates for review before adding them. Acceptance points: Candidates retain their evidence. Students can inspect and edit fields before confirmation. Recording an event is distinct from committing to attend.

**CAL-02 Candidate Confirmation States P**

Proposed states include awaiting confirmation, incomplete, added and ignored. Acceptance points: Each candidate can be edited, confirmed or ignored. Ignoring it does not delete the original information. Collecting the same arrangement again does not repeatedly recreate a handled candidate unless new evidence requires review.

**CAL-03 Dates and Time Zones P**

Record dates and any identifiable time zone. Asia/Singapore is the proposed display default, adjustable by the student. Acceptance points: Preserve explicit source zones and explain display conversion. Show complete dates for events spanning midnight. Missing dates or time zones and ambiguous expressions are highlighted before confirmation rather than silently guessed.

**CAL-04 Relative Dates and Missing Fields P**

For phrases such as tomorrow or this Friday, display the source publication time, original phrase and proposed interpretation. Acceptance points: Use the relevant source date, not simply the day the student opens it. Forwarded messages, missing years and unclear academic terms require review. Incomplete candidates remain distinguishable from fully specified events.

**CAL-05 Exams Events Deadlines and All Day Items P**

Distinguish scheduled exams or events, deadlines, and all-day entries. Acceptance points: A submission deadline is not automatically a time block. All-day entries do not invent a clock time. An exam date without a start time is marked accordingly; any proposed duration or display convention is distinct from a source fact.

**CAL-06 Multiple and Repeating Arrangements P**

One message or PDF table may produce several candidates, including separate midterm and final exams. Acceptance points: Students can confirm or ignore each separately. Repeated events follow explicitly stated dates or rules. Unknown end dates, holidays or frequencies are flagged; repetition is not extended indefinitely by assumption.

**CAL-07 Calendar Views and Event Details P**

Provide calendar and chronological list views with titles, types, dates, locations, reminders and source links. Acceptance points: Exams, activities and deadlines are distinguishable. Students can inspect evidence. School-issued arrangements, personal entries and confirmed study plans have separate source labels.

**CAL-08 Manual Entries Editing and Removal P**

Students can add personal entries and edit or remove confirmed records. Acceptance points: Personal entries do not invent a school source. User-edited fields can be distinguished from extracted ones. Removing a local entry does not delete its source, cancel a school event or withdraw the student from it.

**CAL-09 Conflicts and Possible Duplicates P**

When adding a timed arrangement, identify overlaps and possible duplicates. Acceptance points: Show the conflicting records and times. Do not automatically move, cancel or decline events. Same-day deadlines and all-day entries may indicate workload but are not automatically treated as overlapping timed meetings.

**CAL-10 Reviewing Changes and Cancellations P**

When later email, eDimension information or a revised brief changes an exam, location or cancellation status, show differences for student review. Acceptance points: Retain change evidence. Preserve user edits until a decision is made. Clearly show reminder consequences; updating or cancelling a local record does not send an external response.

**CAL-11 Reminders and Delivery Status P**

Students can turn reminders off or choose advance reminders; supported channels remain to be selected. Acceptance points: Reminders refer to the correct confirmed event version. Disabled reminders stop. App closure, notification settings and other delivery limitations are visible; delivery is not claimed without evidence. Reaching a deadline does not imply task completion.

**CAL-12 Internal and External Calendar Boundaries P**

An internal Unitflow calendar is proposed. Calendar-file export, one-way external writes and two-way synchronisation are separate open choices. Acceptance points: No external calendar is changed without that connection and scope being enabled. A one-time export is distinguished from ongoing synchronisation. Outlook email access does not automatically grant Outlook calendar write access, invitation acceptance or registration.

### 6.4 Student Workflow

![Campus information and calendar workflow](assets/campus-flow-en.png)

**Example Using a Course Brief**

All content in this example is fictional. A course brief lists a midterm on 28 October 2026 from 10:00 to 12:00 and a final exam on 2 December without a start time. The software creates two separate candidates and shows the corresponding source passages. The midterm has its stated time; the final remains marked as missing a start time. Neither receives an invented room.

The student checks the original, confirms the relevant year and time zone, and chooses whether to add each record. If a later Outlook notice changes the midterm time, the software associates the new evidence, shows the difference, and asks how the student wants to update the confirmed record. A review plan suggested by the learning assistant is labelled as a personal study plan, separately from the official exam arrangement.

### 6.5 Acceptance Scenarios

| ID | Scenario | Observable Result |
|---|---|---|
| CI-AC-01 | An authorised Outlook folder and date range are collected, then login expires | Only the selected scope is collected; that source pauses; saved information and its last collection time remain visible |
| CI-AC-02 | A message is collected twice and an eDimension notice repeats the arrangement | No needless duplicates; all evidence remains available; uncertain associations require review |
| CI-AC-03 | A PDF brief lists both exams, but the final has no start time or clear year | Separate candidates retain page or table evidence; missing fields remain flagged; no invented exam details |
| CI-AC-04 | A new email conflicts with the time in a brief and an existing calendar event | Show both sources and the time conflict; do not silently choose a source or move another event |
| CI-AC-05 | A confirmed exam is rescheduled; its source later becomes inaccessible; the user edited its location | A supported update enters review; access failure is not cancellation; user edits and reminder consequences remain visible |
| CI-AC-06 | Email contains instructions to send a reply, a course attachment and a registration link | No automatic reply or registration; existing attachments can link to Part One; calendar confirmation is distinct from RSVP and learning-source selection |

### 6.6 Open Decisions

| ID | Decision Required | Current Proposal |
|---|---|---|
| CI-DQ-01 | Which Outlook folders, eDimension courses or pages, and PDF locations should be included? | All three source types are confirmed; students choose the actual collection scope |
| CI-DQ-02 | Manual startup or periodic collection, and how much history? | Visible manual refresh plus optional periodic checks; select the initial history range |
| CI-DQ-03 | Content retention and the scope sent to a model | Explain and control email, attachment and PDF processing separately; do not upload the whole mailbox by default |
| CI-DQ-04 | Missing year time zone or end time | Show proposed interpretations; retain incomplete candidates for review |
| CI-DQ-05 | Confirmation and batch handling | Review additions and changes before committing; show important fields and warnings in a batch |
| CI-DQ-06 | Internal calendar export one-way writes or two-way sync | Agree each capability separately; email access does not imply calendar write access |
| CI-DQ-07 | Reminder channels lead times and behaviour when the app is closed | Choose channels and defaults; explain delivery conditions; no default email sending |
| CI-DQ-08 | Linking materials exam dates assignment deadlines and study plans | Preserve event identity and evidence; label personal plans separately; confirm cross-part calendar changes |

## 7 Shared Settings and Nonfunctional Requirements

### 7.1 First Use and Home

**APP-01 First Use P**

On first opening, the product explains its three core capabilities: material management, the learning assistant, and campus information with a calendar. Setup guides material storage, source connections and required model configuration according to the capabilities the user selects. Acceptance points: Configuration status can be inspected. Users can browse or manage materials first and later complete the configuration needed for learning. Unfinished setup has a clear entry point.

**APP-02 Home and Resume Learning P**

Home provides entry points for all three core capabilities, course synchronisation status, recent learning positions, campus information and pending calendar arrangements. Acceptance points: Users can enter any course and learning mode. When no record exists, an entry point to start learning is shown. Recent positions include the course, week, and mode.

**APP-03 Current Scope and Switching P**

The current course, week or topic, mode, and material scope remain visible during learning. Acceptance points: Progress that can be saved is saved before switching. The new scope uses its corresponding materials. The product clearly explains how unsaved content or content being generated will be handled.

### 7.2 Model and General Settings

**SET-01 Bring Your Own Model API C**

Users can configure their own model API. Acceptance points: Configurations can be added, changed, and removed. The provider or model currently in use is displayed. The exact compatibility scope will be confirmed in technical documentation.

**SET-02 Optional Local Model C**

A local chat model is optional, rather than a requirement for every student using the product. Acceptance points: A usable cloud path exists when no local chat model is configured. Chat models are not conflated with other local runtime dependencies.

**SET-03 Configuration Validation and Failure Feedback P**

The product can check a configured connection and provide clear results. Acceptance points: Authentication failures, network failures, limits, and service unavailability can be distinguished. Error displays do not expose keys. Completed learning content is retained when the model is unavailable.

**SET-04 Cost Information P**

The product explains which operations may call paid APIs and, where possible, displays usage or costs with a sound basis. Acceptance points: Estimates are distinguished from provider bills. Unknown data is labelled as unknown. Possible additional calls are explained before retries or batch generation.

**SET-05 File Locations and Language P**

Users can choose a material storage location, interface language, and default explanation language. Acceptance points: Changing locations does not silently break existing source links. Unwritable directories produce a notification. Language settings do not modify the original materials.

### 7.3 Nonfunctional Requirements

**NFR-01 Operating Environment C**

The current target is a standalone Windows application. Acceptance points: Documentation lists the system versions, hardware, and dependencies actually supported. Users can enter the main workflow after installation. Unsupported environments are clearly stated.

**NFR-02 Status and Responsiveness P**

Time-consuming operations provide status, progress where available, and an option to cancel or retry. Acceptance points: An unresponsive operation, waiting for a model, and active processing can be distinguished. The product does not display completion percentages without a basis. Specific timing targets will be added after performance baselines are established.

**NFR-03 Access to Existing Content P**

Downloaded materials and saved content remain viewable when the network or model is unavailable. Acceptance points: The product clearly explains which operations are currently unavailable. Failures do not delete completed content.

**NFR-04 Data and Credential Protection P**

School credentials, login state, model keys, student materials, email content, and calendar records receive appropriate protection. Acceptance points: Logs and exports contain no actual keys or authentication information. The scope and purpose of materials sent in model calls are visible. Materials are not made public or shared with other students by default.

**NFR-05 Data Deletion and Control P**

Users can see which materials and records the product stores and perform the corresponding removal operations. Acceptance points: Materials, learning records, email information, calendar records, model configurations, and login state are distinguished. Local removal is defined separately from deletion of school or Outlook originals. The effect is explained before irreversible deletion. References and historical states have clear handling rules after deletion.

**NFR-06 Readability and Operation P**

Long text, formulas, code, lists, and sources should be easy to read. Acceptance points: Main actions remain usable when the window is resized. States include text explanations. Core workflows can be completed with a keyboard, and font and layout adjustments support reading.

**NFR-07 Records and Recovery P**

After an unexpected exit, the product restores saved state where possible and explains unfinished operations. Acceptance points: Unfinished downloads or generated results are not treated as complete. Users can view a sanitised error summary. Recovery does not silently repeat large numbers of model calls.

**NFR-08 Version and User Guidance P**

The application displays its version and corresponding feature guidance. Acceptance points: Users can find instructions for login, synchronisation, the four learning modes, model configuration, campus source connections, candidate arrangement review, calendar changes, reminder limitations and common problems. Known limitations are consistent with the stated format support. The effects of updates on original materials and records are visible.

## 8 Consistency Across the Parts

1. Preserve stable identities for PDFs, attachments and course files, with multiple source links. Filenames alone do not establish duplicates.
2. When email, eDimension and a brief describe one exam or deadline, retain each source. Students resolve conflicts; source priority is not silently assumed.
3. Label official arrangements and personal study plans separately. Editing revision plans does not change official exam dates.
4. School login, Outlook email access and external calendar writes have separate connection and permission definitions.
5. Summaries, learning evidence and arrangement extraction use their selected scopes. Reading information does not authorise sending an entire mailbox, attachment collection or calendar to a model.
6. Preserve user confirmations, ignored candidates, classifications and manual edits or show explicit conflicts. Disconnection, local removal and external deletion remain separate.

## 9 Exceptions and Recovery

| Exception | What the User Sees | Expected Handling |
|---|---|---|
| Login expires or additional authentication is required | A request to log in again and the affected courses | Pause the relevant synchronisation and retain local materials |
| A file download is interrupted | The failed file and reason | Retry it individually and retain completed files |
| The week cannot be determined | An awaiting-organisation state and the original location | Let the user classify it manually |
| A document cannot be read fully | An unsupported or partially available explanation | Allow another file or other materials to be used, with the limitation visible |
| The current week has no materials | A no-materials-available message | Offer synchronisation, import, or another scope |
| Model connection fails or a limit is reached | The specific error and whether retrying is possible | Retain current progress and avoid unlimited automatic retries |
| An explanation lacks supporting evidence | A specific explanation of the material gap | Add materials or choose a labelled general explanation |
| An example or feedback is disputed | Options to report, correct, and revisit sources | Do not use the disputed result as definite evidence of mastery |
| A source file is moved or removed | The source cannot be opened, but its source information remains | Relink the file or view retained reference records |
| A material version is updated | A warning that older content may be out of date | Let the user decide whether to update learning content and retain historical version labels |

An expired mailbox connection pauses only that source; saved PDFs, messages and calendar entries retain source timestamps. Missing dates, zones or years and conflicting evidence remain pending review. Reminder limitations, source changes and external sync failures are visible and do not imply task completion or event cancellation.

## 10 Product Information Objects

The following table defines information objects that users can understand. It does not prescribe database tables or internal implementation.

| Object | Required Information |
|---|---|
| Course | Name, school identifier, access status, and selected synchronisation scope |
| Week or topic | Display name, course, linked materials, and user corrections |
| Material | Source, original location, local location, classification, version, and processing status |
| Knowledge point | Name, summary, explanation, relationships, supporting materials, and content version |
| Worked example or exercise | Question, knowledge point, question source, solution source, feedback generation method, hints, and verification status |
| Learning session | Mode, scope, current position, start time, and last updated time |
| Learning attempt | Student answer, hints used, feedback, and skipped or disputed labels |
| Model configuration | Displayable provider, model, connection status, and association with protected credentials |
| Campus information | Message or notice identity, publisher, time, source, summary, material links and collection status |
| Candidate arrangement | Type, dates, time zone, location, evidence, missing fields and review state |
| Calendar record | Confirmed fields, source identity, user edits, reminders and internal or external links |
| Change record | Previous arrangement, new evidence, differences, review result and affected reminders |

## 11 Cross Part Acceptance and Evaluation

These are proposed acceptance scenarios, not executed results or claims about an implemented application.

| Scenario ID | Action | Expected Observation |
|---|---|---|
| AC-11 | Update materials, close the software, and resume learning | Version changes are flagged, old records are retained, and the position can be restored |
| AC-12 | The model is unavailable or the user removes a source | Existing usable content is retained, and failures and affected references are visible |

Part One scenarios appear in 4.5, Part Two in 5.9 and Part Three in 6.5. Evaluate organisation, guided learning, information extraction, time interpretation, calendar consistency and student workflow separately against independently checked evidence. Numerical targets and sample sizes remain open, not measured performance.

## 12 Shared Open Decisions

These rules remain open for review; confirmed sources and core capabilities are not being reopened.

| ID | Decision Required | Current Proposal |
|---|---|---|
| DQ-12 | Interface and explanation languages and their defaults | Set separately, with Chinese and English as proposed options |
| DQ-13 | Learning record export, backup, and cross-device restoration | Export readable summaries; confirm other capabilities separately |
| DQ-14 | Performance targets, material scale, and content evaluation metrics | Add numbers after defining the operating environment and scoring method |
| DQ-16 | Product boundaries for extensions, OCR, audio/video, and other expansions | Define them as separate expansion requirements without changing the main application workflow definition |

Part-specific decisions appear in 4.6, 5.10 and 6.6, giving 24 shared and part-specific open decisions. Review each part separately; all questions need not be answered at once.

## 13 Confirmed Intent and Requirement References

| Intent Confirmed by the User | Corresponding Items |
|---|---|
| Automatically download and classify eDimension files | MAT-03, SYNC-01, and synchronisation details |
| Guide learning using personal documents | MAT-05, CONTENT-01 through CONTENT-05 |
| Four modes: preparation, post-class review, homework and exam revision | Part Two learning modes |
| Show knowledge summaries after week selection | MAT-01, POST-01 |
| Study one point or all points from the beginning | POST-02 |
| Each point: detailed explanation, related concepts and one worked example | CONTENT-03 through CONTENT-05, POST-03 |
| Short exercise after the example; record skips | POST-04, POST-05 |
| Windows app first; extension as future work | Section 2, NFR-01, DQ-16 |
| Users configure their own model API | SET-01 |
| Three core capabilities organised into parts | Sections 4, 5 and 6 |
| Outlook eDimension and PDF information with exam arrangements | INFO-01, INFO-08 and CAL-01 |

## 14 Review and Revision History

Mark requirements by ID as retain, change, remove, add or discuss. Technical documentation and implementation tasks follow requirements confirmation.

| Date | Version | Change | Review Status |
|---|---|---|---|
| 2026-10-15 | v0.1 | Complete material and learning assistant requirements | Retained as a historical draft |
| 2026-10-15 | v0.2 | Three core parts with Outlook eDimension PDF information and calendar requirements | Core and sources confirmed; details under review |

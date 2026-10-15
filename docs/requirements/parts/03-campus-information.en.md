# Part Three Campus Information and Calendar

This part covers the confirmed third core capability. C marks confirmed functional intent; P marks proposed details for review. The confirmed sources are Outlook email, information collected automatically from eDimension, and PDF documents such as course briefs containing midterm and final exam dates. Connection methods, collection scope, confirmation rules and external calendar behaviour remain to be agreed.

## 1 Objectives and Boundaries

Help students collect school information within a scope they authorise, identify important notices and arrangements, and turn relevant events and deadlines into calendar records whose evidence can be checked. This part can be used independently of guided learning.

| Capability | Student outcome | Boundary with the other parts |
|---|---|---|
| Information collection | A searchable list of Outlook messages, eDimension information and relevant PDF content | Course attachments and existing PDFs are linked to Part One rather than unnecessarily imported again |
| Arrangement extraction | Exams, activities and deadlines with dates, locations and source passages | Extracted fields remain drafts until the applicable confirmation rules are satisfied |
| Calendar | Confirmed events and deadline records | AI study plans from Part Two are labelled separately from school-issued arrangements |

Reading information, using selected content with a model, recording an internal calendar entry, and writing to an external calendar are separate permissions. This part does not specify an email API, an authentication mechanism or automatic MFA. Email replies, registration, accepting invitations, submitting work and making attendance commitments are outside the defined workflow.

## 2 Information Collection and Reading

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

## 3 Candidate Arrangements and Calendar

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

## 4 Student Workflow

![Campus information and calendar workflow](../assets/campus-flow-en.png)

### Example Using a Course Brief

All content in this example is fictional. A course brief lists a midterm on 28 October 2026 from 10:00 to 12:00 and a final exam on 2 December without a start time. The software creates two separate candidates and shows the corresponding source passages. The midterm has its stated time; the final remains marked as missing a start time. Neither receives an invented room.

The student checks the original, confirms the relevant year and time zone, and chooses whether to add each record. If a later Outlook notice changes the midterm time, the software associates the new evidence, shows the difference, and asks how the student wants to update the confirmed record. A review plan suggested by the learning assistant is labelled as a personal study plan, separately from the official exam arrangement.

## 5 Acceptance Scenarios

| ID | Scenario | Observable Result |
|---|---|---|
| CI-AC-01 | An authorised Outlook folder and date range are collected, then login expires | Only the selected scope is collected; that source pauses; saved information and its last collection time remain visible |
| CI-AC-02 | A message is collected twice and an eDimension notice repeats the arrangement | No needless duplicates; all evidence remains available; uncertain associations require review |
| CI-AC-03 | A PDF brief lists both exams, but the final has no start time or clear year | Separate candidates retain page or table evidence; missing fields remain flagged; no invented exam details |
| CI-AC-04 | A new email conflicts with the time in a brief and an existing calendar event | Show both sources and the time conflict; do not silently choose a source or move another event |
| CI-AC-05 | A confirmed exam is rescheduled; its source later becomes inaccessible; the user edited its location | A supported update enters review; access failure is not cancellation; user edits and reminder consequences remain visible |
| CI-AC-06 | Email contains instructions to send a reply, a course attachment and a registration link | No automatic reply or registration; existing attachments can link to Part One; calendar confirmation is distinct from RSVP and learning-source selection |

## 6 Open Decisions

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

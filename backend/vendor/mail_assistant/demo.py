"""Entirely synthetic messages and deterministic extractions. No network requests."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .extractor import validate_evidence
from .models import Extraction
from .providers import MailBatch


def documents():
    today = datetime.now(ZoneInfo("Asia/Singapore")).replace(hour=9, minute=0, second=0, microsecond=0)
    start = (today + timedelta(days=7)).replace(hour=14).isoformat()
    revised = (today + timedelta(days=8)).replace(hour=15).isoformat()
    deadline = (today + timedelta(days=5)).date().isoformat()

    def time(value, text, precision="datetime"):
        return {"status": "confirmed", "value": value, "precision": precision,
                "timezone": "Asia/Singapore", "evidence": text}

    def tag(label):
        return {"label": label, "basis": "explicit", "evidence": label}

    workshop = f"Robotics Workshop starts at {start}. Register by {deadline}."
    contact = "For questions, contact Dr Demo at lecturer@example.invalid."
    rows = []

    def add(id, subject, body, items, summary, thread=None, attachments=False):
        raw = {"id": id, "subject": subject, "body": {"contentType": "text", "content": body},
               "_source_type": "demo",
               "receivedDateTime": (today - timedelta(days=4) + timedelta(hours=len(rows))).isoformat(),
               "sentDateTime": (today - timedelta(days=4) + timedelta(hours=len(rows))).isoformat(),
               "from": {"emailAddress": {"name": "Synthetic School Office", "address": "office@example.invalid"}},
               "conversationId": thread or id, "hasAttachments": attachments,
               "webLink": "https://outlook.office.com/mail/id/" + id,
               "toRecipients": [{"emailAddress": {"address": "student@example.invalid"}}]}
        result = {"summary": summary, "majors": [], "topics": [], "items": items}
        rows.append((raw, result))

    robotics = {"title": "Robotics Workshop", "kind": "activity", "summary": "A hands-on robotics workshop.",
                "evidence": workshop, "event_start": time(start, workshop),
                "registration_deadline": time(deadline, workshop, "date"),
                "majors": [{"label": "Engineering", "basis": "inferred", "evidence": "Robotics Workshop"}],
                "topics": [tag("Robotics")], "contacts": [{"name": "Dr Demo", "email": "lecturer@example.invalid",
                    "role": "organizer", "evidence": contact, "contactable": True}]}
    due = f"Capstone report due on {deadline}."
    add("demo-announcement", "Workshop and capstone reminder", workshop + "\n" + contact + "\n" + due,
        [robotics, {"title": "Capstone report", "kind": "deadline", "summary": "Submit the capstone report.",
                    "evidence": due, "due_at": time(deadline, due, "date")}],
        "A robotics workshop invitation and a capstone report deadline.", "robotics-thread", True)
    updated = f"Robotics Workshop has been rescheduled to {revised}."
    add("demo-update", "Updated: Robotics Workshop", updated,
        [{"title": "Robotics Workshop", "kind": "activity", "summary": "The workshop has a new start time.",
          "evidence": updated, "event_start": time(revised, updated),
          "change": "update", "change_evidence": updated}],
        "The robotics workshop has been rescheduled.", "robotics-thread")
    cancelled = "Robotics Workshop is cancelled."
    add("demo-cancel", "Cancelled: Robotics Workshop", cancelled,
        [{"title": "Robotics Workshop", "kind": "activity", "summary": "The workshop is cancelled.",
          "evidence": cancelled, "change": "cancellation", "change_evidence": cancelled}],
        "The robotics workshop has been cancelled.", "robotics-thread")
    unknown = "Design seminar next Friday; exact date and room to be confirmed."
    add("demo-uncertain", "Design seminar", unknown,
        [{"title": "Design seminar", "kind": "activity", "summary": "A design seminar with timing pending.",
          "evidence": unknown, "event_start": {"status": "needs_confirmation", "evidence": unknown},
          "topics": [tag("Design")]}], "A design seminar is planned; its date needs confirmation.")
    add("demo-general", "Library service notice", "The library has launched a new search guide.", [],
        "The library has launched a new search guide.")
    invite = f"Private study session starts at {start}."
    add("demo-private", "Private study invitation", invite,
        [{"title": "Private study session", "kind": "invitation", "summary": "An invitation to a private study session.",
          "evidence": invite, "event_start": time(start, invite)}], "A private study session invitation.")
    course = f"Course briefing starts at {revised}."
    add("demo-course", "Course briefing", course,
        [{"title": "Course briefing", "kind": "course_notice", "summary": "A course briefing for enrolled students.",
          "evidence": course, "event_start": time(revised, course)}], "A course briefing announcement.")
    return rows


class DemoProvider:
    def __init__(self, rows=None):
        self.rows = rows if rows is not None else documents()

    async def account(self):
        return "demo:synthetic"

    async def fetch(self, cursor=None, baseline=None):
        # Replaying lets the ordinary content-hash path demonstrate idempotency.
        return MailBatch([raw for raw, _ in self.rows], [], "demo-cursor")


class DemoExtractor:
    def __init__(self, provider):
        self.values = {raw["id"]: result for raw, result in provider.rows}

    async def extract(self, mail):
        return validate_evidence(Extraction.model_validate(self.values[mail.id]), mail)

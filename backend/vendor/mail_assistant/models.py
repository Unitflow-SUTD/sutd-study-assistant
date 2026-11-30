from datetime import date, datetime
from typing import Generic, Literal, TypeVar
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Temporal(StrictModel):
    status: Literal["confirmed", "needs_confirmation", "not_applicable"] = "not_applicable"
    value: str | None = None
    precision: Literal["date", "datetime"] | None = None
    timezone: str | None = None
    evidence: str = Field(default="", max_length=1500)

    @model_validator(mode="after")
    def consistent(self):
        if self.timezone:
            try:
                ZoneInfo(self.timezone)
            except (ZoneInfoNotFoundError, ValueError):
                raise ValueError("unknown timezone") from None
        if self.status == "not_applicable" and (self.value is not None or self.evidence):
            raise ValueError("not_applicable must have no value or evidence")
        if self.status == "confirmed" and (self.value is None or not self.evidence):
            raise ValueError("confirmed time requires value and evidence")
        if self.value is not None:
            if self.precision == "date":
                self.value = date.fromisoformat(self.value).isoformat()
            elif self.precision == "datetime":
                parsed = datetime.fromisoformat(self.value.replace("Z", "+00:00"))
                if parsed.utcoffset() is None:
                    raise ValueError("datetime requires UTC offset")
                if self.timezone and parsed.astimezone(ZoneInfo(self.timezone)).utcoffset() != parsed.utcoffset():
                    raise ValueError("datetime offset conflicts with named timezone")
                self.value = parsed.isoformat()
            else:
                raise ValueError("time value requires precision")
        elif self.precision is not None:
            raise ValueError("precision requires value")
        return self


class Tag(StrictModel):
    label: str = Field(min_length=1, max_length=120)
    basis: Literal["explicit", "inferred"]
    evidence: str = Field(default="", max_length=1500)


class Contact(StrictModel):
    name: str | None = Field(default=None, max_length=200)
    email: str = Field(min_length=3, max_length=320)
    role: str = Field(default="unspecified", max_length=120)
    evidence: str = Field(min_length=1, max_length=1500)
    contactable: bool = False


class ExtractedItem(StrictModel):
    title: str = Field(min_length=1, max_length=300)
    kind: Literal["activity", "course_notice", "invitation", "deadline", "other"]
    summary: str = Field(min_length=1, max_length=3000)
    evidence: str = Field(min_length=1, max_length=2000)
    event_start: Temporal = Field(default_factory=Temporal)
    event_end: Temporal = Field(default_factory=Temporal)
    registration_deadline: Temporal = Field(default_factory=Temporal)
    due_at: Temporal = Field(default_factory=Temporal)
    location: str | None = Field(default=None, max_length=500)
    eligibility: str | None = Field(default=None, max_length=1000)
    change: Literal["new", "reminder", "update", "cancellation"] = "new"
    change_evidence: str = Field(default="", max_length=1500)
    majors: list[Tag] = Field(default_factory=list, max_length=15)
    topics: list[Tag] = Field(default_factory=list, max_length=20)
    contacts: list[Contact] = Field(default_factory=list, max_length=30)


class Extraction(StrictModel):
    summary: str = Field(min_length=1, max_length=4000)
    majors: list[Tag] = Field(default_factory=list, max_length=15)
    topics: list[Tag] = Field(default_factory=list, max_length=20)
    items: list[ExtractedItem] = Field(default_factory=list, max_length=60)


class SyncJob(StrictModel):
    id: str
    status: Literal["queued", "running", "succeeded", "partial", "failed"]
    created_at: str
    finished_at: str | None = None
    fetched: int = 0
    processed: int = 0
    skipped: int = 0
    failed: int = 0
    error_code: str | None = None
    warnings: list[str] = Field(default_factory=list)


class ContactView(Contact):
    source_email_ids: list[str]
    source_urls: list[str]


class Health(StrictModel):
    status: Literal["ok"]
    mode: Literal["demo", "browser", "graph"]
    version: str


class ServiceCounts(StrictModel):
    emails: int
    extracted: int
    failed: int
    items: int
    needs_confirmation: int
    reviewed: int


class ServiceStatus(StrictModel):
    api_version: str
    contract_version: Literal["1"]
    capture_required: bool
    mode: Literal["demo", "browser", "graph"]
    timezone: str
    lookback_days: int
    deepseek_configured: bool
    last_browser_job: SyncJob | None
    last_job: SyncJob | None
    counts: ServiceCounts
    last_successful_sync: str | None


class Source(StrictModel):
    email_id: str
    subject: str
    source_url: str | None
    sent_at: str
    in_inbox: bool
    evidence: str
    extraction_stale: bool


class History(StrictModel):
    email_id: str
    sent_at: str
    change: str
    change_evidence: str
    event_start: Temporal
    event_end: Temporal
    registration_deadline: Temporal
    due_at: Temporal


class ReviewRequest(StrictModel):
    expected_revision: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    action: Literal["confirm", "reset"] = "confirm"
    corrections: dict[Literal["event_start", "event_end", "registration_deadline", "due_at"], Temporal] = Field(default_factory=dict)
    note: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def reset_has_no_corrections(self):
        if self.action == "reset" and self.corrections:
            raise ValueError("reset cannot contain corrections")
        return self


class ReviewView(StrictModel):
    status: Literal["unreviewed", "confirmed", "needs_review", "stale"] = "unreviewed"
    reviewed_at: str | None = None
    note: str = ""
    corrections: dict[str, Temporal] = Field(default_factory=dict)
    original_times: dict[str, Temporal] = Field(default_factory=dict)


class ItemView(ExtractedItem):
    id: str
    status: Literal["active", "updated", "cancelled"]
    needs_confirmation: bool
    possible_related_item_ids: list[str]
    source_url: str | None
    sources: list[Source]
    history: list[History]
    contacts: list[ContactView]
    revision: str = ""
    review_reasons: list[str] = Field(default_factory=list)
    review: ReviewView = Field(default_factory=ReviewView)


class Unprocessed(StrictModel):
    attachments: bool
    inline_images: bool
    external_links: list[str]
    body_truncated: bool


class EmailView(StrictModel):
    id: str
    subject: str
    received_at: str
    sent_at: str
    source_url: str | None
    unprocessed: Unprocessed
    extraction_status: Literal["succeeded", "failed"]
    error_code: str | None
    in_inbox: bool
    updated_at: str
    summary: str | None
    majors: list[Tag]
    topics: list[Tag]
    items: list[ItemView]
    source_type: Literal["graph", "browser", "demo"] = "graph"
    capture_warnings: list[str] = Field(default_factory=list)


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    data: list[T]
    total: int
    limit: int
    offset: int

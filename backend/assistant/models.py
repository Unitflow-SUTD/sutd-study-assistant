from datetime import date
import re
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator


ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Action(StrictModel):
    title: ShortText
    date: str | None
    evidence: ShortText

    @field_validator("date")
    @classmethod
    def valid_date(cls, value):
        if value is not None:
            return date.fromisoformat(value).isoformat()
        return value


class Concept(StrictModel):
    title: ShortText
    explanation: ShortText
    evidence: ShortText


class AnalysisResult(StrictModel):
    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)]
    keyPoints: list[ShortText] = Field(max_length=30)
    actions: list[Action] = Field(max_length=30)
    concepts: list[Concept] = Field(max_length=30)
    questions: list[ShortText] = Field(max_length=20)


class SettingsInput(StrictModel):
    apiKey: str | None = Field(default=None, min_length=1, max_length=512, repr=False)
    model: str | None = Field(default=None, pattern=r"^[A-Za-z0-9._-]{1,80}$")
    enabled: bool | None = None
    autoAnalyzeMail: bool | None = None
    forgetKey: bool = False


class MailInput(StrictModel):
    account: str = Field(min_length=3, max_length=320)
    subject: str = Field(min_length=1, max_length=1000)
    sender: str = Field(max_length=500)
    bodyText: str = Field(min_length=1, max_length=2000000)
    sourceUrl: str | None = Field(default=None, max_length=5000)
    sentAt: str | None = Field(default=None, max_length=200)

    @field_validator("account")
    @classmethod
    def account_email(cls, value):
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("需要完整邮箱地址。")
        return value.casefold()

    @field_validator("subject", "bodyText")
    @classmethod
    def not_blank(cls, value):
        if not value.strip():
            raise ValueError("内容不能为空。")
        return value


def validate_references(result: AnalysisResult, text: str) -> AnalysisResult:
    normalized = " ".join(text.split())
    for item in [*result.actions, *result.concepts]:
        if " ".join(item.evidence.split()) not in normalized:
            raise ValueError("结果引用未出现在分析文本中。")
    for action in result.actions:
        if action.date:
            year, month, day = map(int, action.date.split("-"))
            name = ("January", "February", "March", "April", "May", "June", "July", "August",
                    "September", "October", "November", "December")[month - 1]
            month_pattern = rf"(?:{name}|{name[:3]}\.?)"
            explicit = any(re.search(pattern, action.evidence, re.I) for pattern in (
                rf"(?<!\d){year}[-/.年]0?{month}[-/.月]0?{day}(?!\d)",
                rf"\b{month_pattern}\s+0?{day}(?:st|nd|rd|th)?(?:,\s*|\s+){year}\b",
                rf"\b0?{day}(?:st|nd|rd|th)?\s+{month_pattern}(?:,\s*|\s+){year}\b",
            ))
            # An ambiguous or relative date stays unknown rather than inheriting today's year.
            if not explicit:
                action.date = None
    return result

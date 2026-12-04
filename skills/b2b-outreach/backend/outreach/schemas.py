"""Request and response shapes of the workbench API (the frontend types are generated from these)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from . import rules
from .models import Draft, Lead, LogEntry
from .services import Outreach


class ErrorOut(BaseModel):
    error: str


class StatusOption(BaseModel):
    value: str
    label: str


class Limits(BaseModel):
    linkedin_chars: int = rules.LINKEDIN_NOTE_MAX
    dm_words: int = rules.DM_WORDS
    email_words: int = rules.EMAIL_WORDS


class Meta(BaseModel):
    version: str
    statuses: list[StatusOption]
    closed: list[str]
    channels: list[str]
    limits: Limits


class CampaignInfo(BaseModel):
    name: str
    pending: int
    leads: int


class CampaignList(BaseModel):
    campaigns: list[CampaignInfo]
    root: str


class LeadOut(BaseModel):
    id: str
    business: str
    category: str
    city: str
    region: str
    country: str
    website: str
    email: str
    phone: str
    instagram: str
    facebook: str
    linkedin: str
    youtube: str
    alibaba: str = Field(description="Alibaba.com inquiry numbers (询价单号), space separated")
    contact_name: str
    source: str
    product_fit: str
    hook: str
    status: str
    channel: str
    first_contact: str
    last_contact: str
    touches: int
    notes: str
    added: str

    @classmethod
    def of(cls, lead: Lead) -> LeadOut:
        data = {f: getattr(lead, f) or "" for f in rules.LEAD_FIELDS if f not in ("touches", "first_contact",
                                                                                 "last_contact")}
        return cls(id=lead.code, touches=lead.touches or 0, added=lead.added.isoformat(),
                   first_contact=lead.first_contact.isoformat() if lead.first_contact else "",
                   last_contact=lead.last_contact.isoformat() if lead.last_contact else "", **data)


class ThreadMsg(BaseModel):
    at: str
    kind: str = Field(description="reply = they wrote; first | answer | followup1 | followup2 = we did")
    text: str


class DraftOut(BaseModel):
    id: str
    lead_id: str
    channel: str
    kind: str
    recipient: str
    subject: str
    text: str
    status: str
    created_at: str
    approved_at: str | None
    sent_at: str | None
    note: str
    hash: str = Field(description="Fingerprint of channel+recipient+subject+text; send it back as base_hash")
    blockers: list[str]
    state: str = Field(description="pending | skipped | sent | ok | expired | changed | blocked")
    business: str
    city: str
    hook: str
    lead_status: str
    thread: list[ThreadMsg] = Field(description="Last messages with this lead, oldest first (waiting drafts only)")

    @classmethod
    def of(cls, svc: Outreach, d: Draft) -> DraftOut:
        return cls(id=d.code, lead_id=d.lead.code, channel=d.channel, kind=d.kind, recipient=d.recipient,
                   subject=d.subject, text=d.text, status=d.status, created_at=d.created_at.isoformat(),
                   approved_at=d.approved_at.isoformat() if d.approved_at else None,
                   sent_at=d.sent_at.isoformat() if d.sent_at else None, note=d.note,
                   hash=svc.hash_of(d), blockers=svc.blockers_of(d), state=svc.state_of(d),
                   business=d.lead.business, city=d.lead.city, hook=d.lead.hook, lead_status=d.lead.status,
                   thread=[ThreadMsg(at=e.at.isoformat(), kind=e.kind, text=e.text) for e in svc.thread(d)])


class LogOut(BaseModel):
    at: str
    lead_id: str
    business: str
    channel: str
    kind: str
    text: str
    draft_id: str | None

    @classmethod
    def of(cls, e: LogEntry, draft_code: str | None = None) -> LogOut:
        return cls(at=e.at.isoformat(), lead_id=e.lead.code, business=e.lead.business, channel=e.channel,
                   kind=e.kind, text=e.text, draft_id=draft_code)


class LeadDetail(BaseModel):
    lead: LeadOut
    log: list[LogOut]
    drafts: list[DraftOut]


class TodoItem(BaseModel):
    doc: str
    section: str
    blocks: str
    lines: list[str]


class Summary(BaseModel):
    date: str
    sent: dict[str, int]
    total: int
    caps: dict[str, int]
    left: dict[str, int]


class DueItem(BaseModel):
    id: str
    business: str
    city: str
    channel: str
    last_contact: str
    touches: int
    next: str
    has_draft: bool


class Counts(BaseModel):
    pending: int = Field(description="Waiting for approval, including ones that cannot be approved yet")
    blocked: int = Field(description="Pending drafts that cannot be approved until something is filled in")
    ready: int = Field(description="Approved today and unchanged: the agent may send these")
    stale: int = Field(description="Approved earlier or changed since: need approving again")
    sent_today: int
    leads: int


class Overview(BaseModel):
    campaign: str
    path: str
    today: str
    summary: Summary
    counts: Counts
    due: list[DueItem]
    todos: list[TodoItem]
    playbook_status: str
    recent: list[LogOut] = Field(description="Latest messages, sent and received, newest first")


class DocOut(BaseModel):
    name: str
    text: str
    version: str


# ---- requests ------------------------------------------------------------------------------------

class DraftChange(BaseModel):
    base_hash: str = Field(description="The `hash` of the draft as the page showed it")
    text: str | None = None
    subject: str | None = None


class SkipBody(BaseModel):
    reason: str = ""


class Empty(BaseModel):
    pass


class LeadPatch(BaseModel):
    status: str | None = None
    notes: str | None = None


class DocSave(BaseModel):
    text: str
    version: str = Field(description="The `version` the page loaded; saving fails if the file changed since")


# ---- 报价单 (quote runs from the 1688-sourcing skill) ----------------------------------------------

class QuoteTier(BaseModel):
    min_qty: int
    cny: str = Field(description="Supplier price per unit in yuan, two decimals")
    sell: str | None = Field(description="Quoted price per unit in the last build, two decimals; null if not in it")


class QuoteItem(BaseModel):
    offer_id: str
    no: int | None = Field(description="Row number in the last build; null when the item was not in it")
    excluded: bool = Field(description="Marked out of the quote (items.json \"exclude\": true)")
    title: str
    name_en: str
    url: str
    photo: bool
    unit: str
    moq: int
    tiers: list[QuoteTier]
    shop: str
    sales: str
    shipping: str
    tags: list[str]
    ratings: dict[str, str]
    material: str
    material_en: str
    size_cm: str
    colors: str
    colors_en: str
    weight_g: int | None
    notes: str


class QuoteBuildInfo(BaseModel):
    built_at: str
    markup: str
    rate: str
    currency: str
    symbol: str
    customer: str
    terms: list[str]
    images: bool
    internal_file: str
    customer_file: str
    internal_exists: bool
    customer_exists: bool


class QuoteSummary(BaseModel):
    name: str = Field(description="The run's folder name under the quotes folder")
    query: str
    price_min: str | None
    price_max: str | None
    searched_at: str
    count: int = Field(description="Items that go into the quote")
    excluded: int
    moq_min: str | None = Field(description="Lowest MOQ price in yuan among the items in the quote")
    moq_max: str | None
    sell_min: str | None = Field(description="Lowest quoted MOQ price in the last build")
    sell_max: str | None
    built: QuoteBuildInfo | None
    stale: bool = Field(description="items.json changed since the last build")
    problem: str = Field(description="Why items.json could not be read; empty when fine")


class QuoteList(BaseModel):
    root: str
    tool: bool = Field(description="The quote command and uv were found, so the page can rebuild")
    runs: list[QuoteSummary]


class QuoteDetail(QuoteSummary):
    path: str
    tool: bool
    items: list[QuoteItem]


class QuoteBuild(BaseModel):
    markup: str = Field(max_length=12, description="Percent added to the supplier price, e.g. 30")
    rate: str = Field(max_length=12, description="Yuan per unit of the currency, e.g. 7.2")
    currency: str = Field(default="USD", max_length=3)
    customer: str = Field(default="", max_length=80)
    images: bool = True


class QuoteItemPatch(BaseModel):
    excluded: bool


class QuoteOpen(BaseModel):
    target: Literal["customer", "internal", "folder"]


class QuoteOpened(BaseModel):
    path: str

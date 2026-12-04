"""The outreach rules as pure functions: dedupe keys, draft fingerprints and blockers,
follow-up timing. No database or file access here, so they are easy to test and reuse."""
from __future__ import annotations

import datetime as dt
import hashlib
import re
from urllib.parse import urlparse

TODO = "待补充"

LEAD_FIELDS = (
    "business", "category", "city", "region", "country",
    "website", "email", "phone", "instagram", "facebook", "linkedin", "youtube", "alibaba",
    "contact_name", "source", "product_fit", "hook", "status", "channel",
    "first_contact", "last_contact", "touches", "notes",
)
STATUSES = (
    "new", "qualified", "skipped", "drafted", "approved", "contacted",
    "replied", "interested", "not_interested", "do_not_contact", "won",
)
STATUS_LABELS = {
    "new": "新发现", "qualified": "合格", "skipped": "不合适", "drafted": "已写稿", "approved": "已批准",
    "contacted": "已联系", "replied": "已回复", "interested": "有意向", "not_interested": "不感兴趣",
    "do_not_contact": "勿再联系", "won": "成交",
}
# Lead statuses that must never get another message.
CLOSED = ("not_interested", "do_not_contact")

DRAFT_STATUSES = ("pending", "approved", "skipped", "sent")
OPEN_DRAFT = ("pending", "approved")
CHANNELS = ("instagram", "email", "facebook", "linkedin", "alibaba")
# first: the opening message; answer: a reply to something they wrote (an Alibaba.com inquiry);
# followup1/2: after they went quiet.
KINDS = ("first", "answer", "followup1", "followup2")
LOG_KINDS = (*KINDS, "reply")
LINKEDIN_NOTE_MAX = 200
# The Alibaba.com reply box refuses fewer characters than this.
ALIBABA_MIN_CHARS = 10
# Soft length guides shown in the workbench (words).
DM_WORDS, EMAIL_WORDS = 60, 120
PLACEHOLDER = re.compile(r"\{[^{}\n]+\}")
# Days to wait after the n-th touch before the next follow-up.
FOLLOWUP_WAIT = {1: 4, 2: 7}

# Hosts many unrelated businesses share; the path, not the host, identifies the business.
SHARED_HOSTS = (
    "vagaro.com", "booksy.com", "square.site", "squareup.com", "linktr.ee", "glossgenius.com",
    "fresha.com", "schedulicity.com", "styleseat.com", "mindbodyonline.com", "business.site",
    "wixsite.com", "yelp.com", "google.com", "facebook.com", "instagram.com", "beacons.ai",
)


# ---- dedupe keys -----------------------------------------------------------------------------

def _url(u: str | None):
    u = (u or "").strip().lower()
    if not u:
        return None
    return urlparse(u if "://" in u else "http://" + u)


def web_key(u: str | None) -> str:
    p = _url(u)
    if not p:
        return ""
    host = p.netloc[4:] if p.netloc.startswith("www.") else p.netloc
    if any(host == s or host.endswith("." + s) for s in SHARED_HOSTS):
        return host + p.path.rstrip("/")
    return host


def ig_key(v: str | None) -> str:
    v = (v or "").strip().lower().lstrip("@")
    if "instagram.com" in v:
        p = _url(v)
        v = p.path.strip("/").split("/")[0] if p else ""
    return v.strip("/")


def social_key(v: str | None) -> str:
    p = _url(v)
    if not p:
        return ""
    host = p.netloc
    for prefix in ("www.", "m.", "web."):
        if host.startswith(prefix):
            host = host[len(prefix):]
    q = f"?{p.query}" if "profile.php" in p.path else ""
    return host + p.path.rstrip("/") + q


def alibaba_ids(v: str | None) -> list[str]:
    """Inquiry numbers (询价单号) in a value: a number, several separated by spaces, or a detail URL.

    One buyer can have several inquiry numbers; they all open the same conversation."""
    return re.findall(r"\d{6,}", str(v or ""))


def slug(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def lead_keys(row: dict) -> set[str]:
    """Identity keys of a lead; two leads sharing any key are the same business."""
    k: set[str] = set()
    if row.get("website"):
        k.add("web:" + web_key(row["website"]))
    if row.get("instagram"):
        k.add("ig:" + ig_key(row["instagram"]))
    for f in ("facebook", "linkedin", "youtube"):
        if row.get(f):
            k.add(f + ":" + social_key(row[f]))
    for n in alibaba_ids(row.get("alibaba")):
        k.add("ali:" + n)
    email = str(row.get("email") or "").strip().lower()
    if "@" in email:  # a page's "-" or "N/A" is not an address and must not match every lead without one
        k.add("email:" + email)
    digits = re.sub(r"\D", "", str(row.get("phone") or ""))
    if len(digits) >= 10:
        k.add("phone:" + digits[-10:])
    if slug(row.get("business")) and slug(row.get("city")):
        k.add("name:" + slug(row["business"]) + "@" + slug(row["city"]))
    return {x for x in k if not x.endswith(":")}


# ---- drafts ----------------------------------------------------------------------------------

def normalize_text(text: str) -> str:
    return (text or "").replace("\r\n", "\n")


def normalize_subject(subject: str) -> str:
    return " ".join((subject or "").split())


def draft_hash(channel: str, recipient: str, subject: str, text: str) -> str:
    """Fingerprint of what the user approves: channel, recipient, subject and text."""
    s = "\x1f".join((channel, recipient, subject, text))
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def draft_blockers(channel: str, recipient: str, subject: str, text: str) -> list[str]:
    """Reasons a draft cannot be approved or sent (shown to the user, in Chinese)."""
    out = []
    if not text.strip():
        out.append("正文是空的")
    if not recipient.strip():
        out.append("没有收件人")
    ph = sorted(set(PLACEHOLDER.findall(subject + "\n" + text)))
    if ph:
        out.append("还有占位符没替换：" + " ".join(ph))
    if TODO in subject or TODO in text:
        out.append("含有「待补充」")
    if channel == "email" and not subject.strip():
        out.append("邮件没有主题")
    if channel == "linkedin" and len(text) > LINKEDIN_NOTE_MAX:
        out.append(f"LinkedIn 附言 {len(text)} 字符，超过 {LINKEDIN_NOTE_MAX}")
    if channel == "alibaba" and text.strip() and len(text.strip()) < ALIBABA_MIN_CHARS:
        out.append(f"国际站回复至少 {ALIBABA_MIN_CHARS} 个字符")
    return out


def approval_state(status: str, approved_at: dt.datetime | None, approved_hash: str, current_hash: str,
                   blockers: list[str], today: dt.date) -> str:
    """'ok' when an approved draft may be sent now; otherwise why not (or the plain status).

    Approval lasts for the calendar day it was given and covers the exact text approved."""
    if status != "approved":
        return status
    if approved_at is None or approved_at.date() != today:
        return "expired"
    if approved_hash != current_hash:
        return "changed"
    if blockers:
        return "blocked"
    return "ok"


# ---- follow-ups ------------------------------------------------------------------------------

def next_followup(status: str, last_contact: dt.date | None, touches: int, today: dt.date,
                  days: int | None = None) -> str | None:
    """'followup1' / 'followup2' when a contacted lead is due its next follow-up, else None."""
    if status != "contacted" or last_contact is None:
        return None
    wait = FOLLOWUP_WAIT.get(touches) if days is None else (days if touches < 3 else None)
    if wait is None:
        return None
    if last_contact <= today - dt.timedelta(days=wait):
        return "followup1" if touches <= 1 else "followup2"
    return None


def conversation_next(entries: list[tuple[dt.datetime, str]], today: dt.date,
                      days: int | None = None) -> str | None:
    """What a conversation needs from us next, from its log as (at, kind), oldest first.

    'answer' when they wrote last. When we wrote last: 'followup1' / 'followup2' once they have been
    quiet long enough since our last message (4 days, then 7), at most two follow-ups after their last
    message. None otherwise."""
    if not entries:
        return None
    if entries[-1][1] == "reply":
        return "answer"
    ours = 0
    for _, kind in reversed(entries):
        if kind == "reply":
            break
        ours += 1
    wait = FOLLOWUP_WAIT.get(ours) if days is None else (days if ours < 3 else None)
    if wait is None:
        return None
    if entries[-1][0].date() <= today - dt.timedelta(days=wait):
        return "followup1" if ours <= 1 else "followup2"
    return None


def same_message(a: str, b: str) -> bool:
    """Two copies of one message, ignoring how whitespace and line breaks were rendered."""
    return " ".join((a or "").split()) == " ".join((b or "").split())

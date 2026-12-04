"""The two campaign documents (campaign.md, playbook.md). They stay plain Markdown files in
the campaign folder so they can be read, diffed and committed; everything else is in SQLite."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from .config import TEMPLATES_DIR
from .errors import Conflict, Invalid, NotFound
from .rules import TODO

DOCS = ("campaign.md", "playbook.md")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")

# Which step of a run each section is needed for. Sections not listed are needed for drafting.
BLOCKS = {
    "campaign.md": {
        "产品": "sourcing", "目标地区": "sourcing", "搜索词": "sourcing", "合格客户": "qualifying",
        "卖点和价格": "replies only (first messages can go out without it)",
        "发件人": "email (sender name, company and postal address are required)",
        # Alibaba.com inquiry campaigns: answers can be drafted with a {placeholder} until these are filled.
        "店铺产品": "replies only", "报价规则": "replies only", "署名": "replies only",
    },
    "playbook.md": {
        "产品介绍（对方回复以后才用）": "replies only", "常见问题和回答": "replies only",
        "邮件模板": "email", "LinkedIn 加好友附言（200 字符以内，免费账号）": "LinkedIn",
    },
}
# Words in the 每日上限 table of campaign.md, mapped to log channels.
CAP_WORDS = (("instagram", "instagram"), ("邮件", "email"), ("email", "email"), ("gmail", "email"),
             ("facebook", "facebook"), ("linkedin", "linkedin"), ("合计", "total"), ("total", "total"))


def check_name(name: str) -> str:
    if not NAME_RE.match(name or ""):
        raise Invalid(f"campaign name must be lowercase letters, digits and dashes: {name!r}")
    return name


def campaign_dir(root: Path, name: str) -> Path:
    return root / check_name(name)


def list_campaigns(root: Path) -> list[str]:
    if not root.is_dir():
        return []
    return sorted(p.name for p in root.iterdir() if (p / "campaign.md").is_file() and NAME_RE.match(p.name))


def doc_path(cdir: Path, doc: str) -> Path:
    if doc not in DOCS:
        raise NotFound(f"unknown document {doc!r}")
    return cdir / doc


def version(path: Path) -> str:
    return str(path.stat().st_mtime_ns) if path.exists() else ""


@dataclass
class Doc:
    name: str
    text: str
    version: str


def read_doc(cdir: Path, doc: str) -> Doc:
    p = doc_path(cdir, doc)
    return Doc(doc, p.read_text(encoding="utf-8") if p.exists() else "", version(p))


def write_doc(cdir: Path, doc: str, text: str, base_version: str) -> Doc:
    """Save only if nobody changed the file since base_version was read."""
    p = doc_path(cdir, doc)
    if base_version != version(p):
        raise Conflict(f"{doc} 在你打开之后被改过了，已刷新，请把修改再做一遍")
    text = text.replace("\r\n", "\n")
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, p)
    return Doc(doc, text, version(p))


def _section(text: str, heading: str) -> tuple[int, int] | None:
    """(start, end) of a '## heading' section, up to the next '## ' heading or the end."""
    lines = text.splitlines(keepends=True)
    pos, start = 0, None
    for line in lines:
        if start is None and line.strip() == f"## {heading}":
            start = pos
        elif start is not None and line.startswith("## "):
            return start, pos
        pos += len(line)
    return (start, pos) if start is not None else None


def personalize(text: str, template: str) -> str:
    """A copy of another campaign.md for a new person: the sender block is reset to the template's."""
    mine, blank = _section(text, "发件人"), _section(template, "发件人")
    if mine and blank:
        text = text[:mine[0]] + template[blank[0]:blank[1]].rstrip("\n") + "\n" + \
            ("\n" + text[mine[1]:] if mine[1] < len(text) else "")
    return text


def scaffold(cdir: Path, name: str, source: Path | None = None) -> list[tuple[str, Path]]:
    """Create the campaign folder and docs; never overwrites.

    From the templates by default, or copied from another campaign folder (`source`), keeping its
    products, regions and playbook but not its sender details."""
    cdir.mkdir(parents=True, exist_ok=True)
    out = []
    for doc in DOCS:
        dst = cdir / doc
        if dst.exists():
            out.append(("kept", dst))
            continue
        template = (TEMPLATES_DIR / doc).read_text(encoding="utf-8").replace("{name}", name)
        if source is None:
            text = template
        else:
            text = (source / doc).read_text(encoding="utf-8")
            if doc == "campaign.md":
                text = personalize(text, template)
        dst.write_text(text, encoding="utf-8")
        out.append(("created" if source is None else f"copied from {source.name}:", dst))
    return out


def todo_sections(text: str) -> list[tuple[str, str, str]]:
    """[(h2, h3, line)] for every line containing TODO, with the headings it sits under."""
    h2 = h3 = ""
    hits = []
    for line in text.splitlines():
        if line.startswith("## "):
            h2, h3 = line[3:].strip(), ""
        elif line.startswith("### "):
            h3 = line[4:].strip()
        elif TODO in line and not line.startswith((">", "状态：")):
            hits.append((h2, h3, line.strip()))
    return hits


def check_items(cdir: Path) -> list[dict]:
    """Sections still marked TODO, and missing docs: [{doc, section, blocks, lines}]."""
    items: list[dict] = []
    for doc in DOCS:
        p = cdir / doc
        if not p.exists():
            items.append({"doc": doc, "section": "", "blocks": "everything", "lines": ["missing"]})
            continue
        seen: dict[str, dict] = {}
        for h2, h3, line in todo_sections(p.read_text(encoding="utf-8")):
            key = h2 + (f" / {h3}" if h3 else "")
            if key not in seen:
                seen[key] = {"doc": doc, "section": key, "blocks": BLOCKS.get(doc, {}).get(h2, "drafting"),
                             "lines": []}
                items.append(seen[key])
            seen[key]["lines"].append(line)
    return items


def playbook_status(cdir: Path) -> str:
    p = cdir / "playbook.md"
    if not p.exists():
        return ""
    return next((ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.startswith("状态：")),
                "状态：(no status line)")


def caps(cdir: Path) -> dict[str, int]:
    """Daily caps from the 每日上限 table in campaign.md: {channel or 'total': n}."""
    p = cdir / "campaign.md"
    out: dict[str, int] = {}
    if not p.exists():
        return out
    in_section = False
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            in_section = "上限" in line
        elif in_section and line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 2 and cells[1].isdigit():
                label = cells[0].lower()
                key = next((k for word, k in CAP_WORDS if word in label), None)
                if key and key not in out:
                    out[key] = int(cells[1])
    return out

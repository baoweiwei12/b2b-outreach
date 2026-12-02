"""报价单: the quote runs that the 1688-sourcing skill writes under OUTREACH_HOME/quotes.

Each run is a folder holding items.json (the shortlist), images/, and once built, quote.json (what the
last build used and produced) next to the two workbooks. This module reads those files, marks items
in or out of the quote (items.json "exclude": true), and rebuilds by running that skill's own quote
command, so the prices on the page are always the ones in the files. The 1688-sourcing skill does not
depend on any of this.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from pathlib import Path
from typing import Any, Callable

from .config import Settings
from .errors import Invalid, NotFound, Unavailable
from .schemas import QuoteBuild, QuoteBuildInfo, QuoteDetail, QuoteItem, QuoteList, QuoteSummary, QuoteTier

ITEMS = "items.json"
RECORD = "quote.json"
OFFER_ID = re.compile(r"^\d{6,16}$")
CURRENCY = re.compile(r"^[A-Z]{3}$")
CJK = re.compile(r"[　-〿㐀-鿿豈-﫿＀-￯]")
CONTROL = re.compile(r"[\x00-\x1f\x7f]")
BUILD_TIMEOUT = 300  # the first build may wait for uv to fetch the two Python packages
CENT = Decimal("0.01")

_guard = threading.Lock()
_locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)


def _lock(d: Path) -> threading.Lock:
    """One writer per run folder: the page cannot change items.json while a build reads it."""
    with _guard:
        return _locks[str(d)]


# ---- reading ---------------------------------------------------------------------------------


def _money(v: Any) -> str | None:
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None
    return f"{d.quantize(CENT)}" if d.is_finite() else None


def _num(v: Any) -> str | None:
    """A price bound as written ("20", "29.5")."""
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None
    return f"{d.normalize():f}" if d.is_finite() else None


def _text(raw: dict, key: str) -> str:
    v = raw.get(key)
    return "" if v is None else str(v).strip()


def _read(path: Path) -> tuple[dict | None, bytes, str]:
    """(parsed object, raw bytes, problem). A missing quote.json is not a problem."""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None, b"", ""
    except OSError as e:
        return None, b"", f"读不了 {path.name}：{e.strerror}"
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        return None, raw, f"{path.name} 不是有效的 JSON（{e}）"
    if not isinstance(data, dict):
        return None, raw, f"{path.name} 的格式不对"
    return data, raw, ""


def _raw_items(data: dict | None) -> list[dict]:
    items = (data or {}).get("items")
    return [x for x in items if isinstance(x, dict)] if isinstance(items, list) else []


def _tiers(raw: dict) -> list[tuple[int, str]]:
    out = []
    for t in raw.get("tiers") or []:
        if not isinstance(t, dict):
            continue
        try:
            qty = int(t.get("min_qty", 1))
        except (TypeError, ValueError):
            continue
        price = _money(t.get("price"))
        if price is not None and qty >= 1:
            out.append((qty, price))
    return out


def run_dir(settings: Settings, name: str) -> Path:
    """The folder of one run, which must sit directly in the quotes folder and hold items.json."""
    root = settings.quotes_dir.resolve()
    if not name or name.startswith(".") or any(c in name for c in "/\\\0"):
        raise NotFound(f"没有这份报价单：{name}")
    d = (root / name).resolve()
    if d.parent != root or not (d / ITEMS).is_file():
        raise NotFound(f"没有这份报价单：{name}")
    return d


def tool_ready(settings: Settings) -> bool:
    return settings.quote_script.is_file() and shutil.which("uv") is not None


def _build_info(d: Path, rec: dict | None) -> QuoteBuildInfo | None:
    if not rec or not isinstance(rec.get("items"), list):
        return None
    files = {k: _text(rec, f"{k}_file") for k in ("internal", "customer")}
    exists = {k: bool(v) and "/" not in v and "\\" not in v and (d / v).is_file() for k, v in files.items()}
    terms = rec.get("terms") if isinstance(rec.get("terms"), list) else []
    return QuoteBuildInfo(
        built_at=_text(rec, "built_at"), markup=_text(rec, "markup"), rate=_text(rec, "rate"),
        currency=_text(rec, "currency") or "USD", symbol=_text(rec, "symbol") or "$", customer=_text(rec, "customer"),
        terms=[str(t) for t in terms], images=rec.get("images") is True,
        internal_file=files["internal"], customer_file=files["customer"],
        internal_exists=exists["internal"], customer_exists=exists["customer"],
    )


def _summary(d: Path, data: dict | None, raw: bytes, problem: str, rec: dict | None) -> QuoteSummary:
    items = _raw_items(data)
    kept = [x for x in items if x.get("exclude") is not True]
    moq = [Decimal(t[0][1]) for t in (_tiers(x) for x in kept) if t]
    sells = []
    for x in (rec or {}).get("items") or []:
        if isinstance(x, dict) and isinstance(x.get("sell"), list) and x["sell"]:
            p = _money((x["sell"][0] or {}).get("price"))
            if p is not None:
                sells.append(Decimal(p))
    info = _build_info(d, rec)
    return QuoteSummary(
        name=d.name,
        query=_text(data or {}, "query") or d.name,
        price_min=_num((data or {}).get("price_min")) if (data or {}).get("price_min") is not None else None,
        price_max=_num((data or {}).get("price_max")) if (data or {}).get("price_max") is not None else None,
        searched_at=_text(data or {}, "searched_at"),
        count=len(kept),
        excluded=len(items) - len(kept),
        moq_min=f"{min(moq)}" if moq else None,
        moq_max=f"{max(moq)}" if moq else None,
        sell_min=f"{min(sells)}" if sells else None,
        sell_max=f"{max(sells)}" if sells else None,
        built=info,
        stale=info is not None and _text(rec or {}, "items_sha256") != sha256(raw).hexdigest(),
        problem=problem,
    )


def list_runs(settings: Settings) -> QuoteList:
    root = settings.quotes_dir
    runs = []
    if root.is_dir():
        for d in sorted((p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")),
                        key=lambda p: p.name, reverse=True):
            if not (d / ITEMS).is_file():
                continue
            data, raw, problem = _read(d / ITEMS)
            rec, _, _ = _read(d / RECORD)
            runs.append(_summary(d, data, raw, problem, rec))
    return QuoteList(root=str(root), tool=tool_ready(settings), runs=runs)


def detail(settings: Settings, name: str) -> QuoteDetail:
    d = run_dir(settings, name)
    data, raw, problem = _read(d / ITEMS)
    rec, _, _ = _read(d / RECORD)
    built = {x.get("offer_id"): x for x in (rec or {}).get("items") or [] if isinstance(x, dict)}
    items = []
    for x in _raw_items(data):
        oid = _text(x, "offer_id")
        b = built.get(oid) or {}
        sell = {s.get("min_qty"): _money(s.get("price")) for s in b.get("sell") or [] if isinstance(s, dict)}
        tiers = _tiers(x)
        ratings = x.get("ratings") if isinstance(x.get("ratings"), dict) else {}
        tags = x.get("tags") if isinstance(x.get("tags"), list) else []
        try:
            weight = int(x["weight_g"]) if x.get("weight_g") not in (None, "") else None
        except (TypeError, ValueError):
            weight = None
        items.append(QuoteItem(
            offer_id=oid,
            no=b.get("no") if isinstance(b.get("no"), int) else None,
            excluded=x.get("exclude") is True,
            title=_text(x, "title"),
            name_en=_text(x, "name_en"),
            url=f"https://detail.1688.com/offer/{oid}.html" if OFFER_ID.match(oid) else "",
            photo=OFFER_ID.match(oid) is not None and (d / "images" / f"{oid}.jpg").is_file(),
            unit=_text(x, "unit") or "件",
            moq=tiers[0][0] if tiers else 1,
            tiers=[QuoteTier(min_qty=q, cny=p, sell=sell.get(q)) for q, p in tiers],
            shop=_text(x, "shop"),
            sales=_text(x, "sales"),
            shipping=_text(x, "shipping"),
            tags=[str(t).strip() for t in tags if str(t).strip()],
            ratings={str(k): str(v) for k, v in ratings.items() if str(v).strip()},
            material=_text(x, "material"),
            material_en=_text(x, "material_en"),
            size_cm=_text(x, "size_cm"),
            colors=_text(x, "colors"),
            colors_en=_text(x, "colors_en"),
            weight_g=weight,
            notes=_text(x, "notes"),
        ))
    # In the quote first, in the order of the last build (then file order); excluded ones last.
    items.sort(key=lambda i: (i.excluded, i.no is None, i.no or 0))
    s = _summary(d, data, raw, problem, rec)
    return QuoteDetail(**s.model_dump(), path=str(d), tool=tool_ready(settings), items=items)


def photo_path(settings: Settings, name: str, offer_id: str) -> Path:
    d = run_dir(settings, name)
    p = d / "images" / f"{offer_id}.jpg"
    if not OFFER_ID.match(offer_id) or not p.is_file():
        raise NotFound("没有这张图")
    return p


# ---- changing -------------------------------------------------------------------------------


def _write_json(path: Path, data: dict) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)


def set_excluded(settings: Settings, name: str, offer_id: str, excluded: bool) -> QuoteDetail:
    d = run_dir(settings, name)
    with _lock(d):
        data, _, problem = _read(d / ITEMS)
        if data is None:
            raise Invalid(problem or "items.json 读不了")
        items = _raw_items(data)
        target = next((x for x in items if _text(x, "offer_id") == offer_id), None)
        if target is None:
            raise NotFound(f"这份报价单里没有 {offer_id}")
        if excluded and all(x is target or x.get("exclude") is True for x in items):
            raise Invalid("至少要留一款商品")
        if excluded:
            target["exclude"] = True
        else:
            target.pop("exclude", None)
        _write_json(d / ITEMS, data)
    return detail(settings, name)


def _decimal(value: str, label: str, minimum: Decimal, inclusive: bool) -> Decimal:
    try:
        v = Decimal(value.strip().rstrip("%").strip())
    except (InvalidOperation, ValueError):
        raise Invalid(f"{label}要填数字") from None
    if not v.is_finite() or v < minimum or (v == minimum and not inclusive) or v > 100000:
        raise Invalid(f"{label}要大于{'等于' if inclusive else ''} {minimum}")
    return v


def build_args(settings: Settings, d: Path, body: QuoteBuild, terms: list[str]) -> list[str]:
    """The quote command line for this rebuild. Values go in as --flag=value, so none reads as a flag."""
    markup = _decimal(body.markup, "加价", Decimal(0), inclusive=True)
    rate = _decimal(body.rate, "汇率", Decimal(0), inclusive=False)
    currency = body.currency.strip().upper()
    if not CURRENCY.match(currency):
        raise Invalid("币种要是三个英文字母，比如 USD")
    customer = body.customer.strip()
    if CONTROL.search(customer):
        raise Invalid("客户名称里有不能用的字符")
    if CJK.search(customer):
        raise Invalid("客户名称会写进英文报价单，请用英文")
    uv = shutil.which("uv")
    if not settings.quote_script.is_file() or uv is None:
        raise Unavailable("这台电脑上没找到 1688-sourcing skill 的 quote 命令（或 uv），没法在这里重新生成。"
                          "请更新 b2b-outreach 插件，或让助手生成。")
    args = [uv, "run", "--quiet", "--script", str(settings.quote_script), "build", str(d / ITEMS),
            f"--markup={markup.normalize():f}", f"--rate={rate.normalize():f}", f"--currency={currency}"]
    if body.images:
        args.append("--images")
    if customer:
        args.append(f"--customer={customer}")
    args += [f"--terms={t}" for t in terms]
    return args


def _run(args: list[str], cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True, timeout=BUILD_TIMEOUT, check=False)


def rebuild(settings: Settings, name: str, body: QuoteBuild,
            runner: Callable[[list[str], Path, dict[str, str]], subprocess.CompletedProcess[str]] | None = None
            ) -> QuoteDetail:
    d = run_dir(settings, name)
    rec, _, _ = _read(d / RECORD)
    terms = [str(t) for t in (rec or {}).get("terms") or [] if str(t).strip()] if rec else []
    args = build_args(settings, d, body, terms)
    env = {**os.environ, "OUTREACH_HOME": str(settings.home)}
    with _lock(d):
        try:
            done = (runner or _run)(args, d, env)
        except subprocess.TimeoutExpired:
            raise Invalid("生成超时了（5 分钟）。可能是在下载商品图，稍后再试，或让助手生成。") from None
    if done.returncode != 0:
        out = "\n".join(x for x in ((done.stdout or "").strip(), (done.stderr or "").strip()) if x)
        tail = "\n".join(out.splitlines()[-12:])
        raise Invalid(f"生成失败：\n{tail}" if tail else "生成失败")
    return detail(settings, name)


def _os_open(path: Path) -> None:
    if sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])  # noqa: S603, S607 - a fixed command on our own file
    elif os.name == "nt":
        os.startfile(str(path))  # type: ignore[attr-defined]  # noqa: S606
    else:
        subprocess.Popen(["xdg-open", str(path)])  # noqa: S603, S607


def open_target(settings: Settings, name: str, target: str, opener: Callable[[Path], None] | None = None) -> Path:
    """Open the run folder, or one of its workbooks in the computer's spreadsheet app."""
    d = run_dir(settings, name)
    if target == "folder":
        path = d
    else:
        info = _build_info(d, _read(d / RECORD)[0])
        fname = (info.customer_file if target == "customer" else info.internal_file) if info else ""
        if not fname or not (info.customer_exists if target == "customer" else info.internal_exists):
            raise NotFound("还没生成这个文件")
        path = d / fname
    (opener or _os_open)(path)
    return path

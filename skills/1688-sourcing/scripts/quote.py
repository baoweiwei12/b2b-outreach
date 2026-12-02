#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["openpyxl>=3.1,<4", "pillow>=10"]
# ///
"""Quote sheets from 1688 products.

  quote new <name>                     make a folder for one sourcing run and print its path
  quote check <items.json>             validate the items and summarise them
  quote build <items.json> --markup 30 --rate 7.2 [--currency USD] [--images]
                                       [--customer NAME] [--terms TEXT ...]

`build` writes three files next to items.json:

  采购价-内部.xlsx             supplier prices and tiers, shops, ratings, 1688 links. Never send it.
  Quotation-<date>.xlsx        marked-up prices for the customer: no supplier, link, cost or Chinese.
  quote.json                   what this build used and produced (the workbench's 报价单 page reads it).

An item with "exclude": true stays in items.json but is left out of both workbooks.

Customer price = supplier price x (1 + markup / 100) / rate, where rate is how many yuan buy one unit
of the customer's currency (7.2 means 1 USD = 7.2 CNY). Rounded half up to cents.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

INTERNAL_NAME = "采购价-内部.xlsx"
RECORD_NAME = "quote.json"
CJK = re.compile(r"[　-〿㐀-鿿豈-﫿＀-￯]")
IMAGE_URL = re.compile(r"^https://[a-z0-9.-]+\.alicdn\.com/", re.I)
OFFER_ID = re.compile(r"^\d{6,16}$")
SYMBOLS = {"USD": "$", "EUR": "€", "GBP": "£", "AUD": "A$", "CAD": "C$", "SGD": "S$", "HKD": "HK$"}
UNITS = {"个": "pc", "件": "pc", "只": "pc", "条": "pc", "套": "set", "对": "pair", "双": "pair"}
CENT = Decimal("0.01")


class QuoteError(Exception):
    pass


# --------------------------------------------------------------------------- items


@dataclass
class Tier:
    min_qty: int
    price: Decimal  # CNY per unit


@dataclass
class Item:
    no: int
    offer_id: str
    title: str
    tiers: list[Tier]
    shop: str
    name_en: str = ""
    image: str = ""
    unit: str = "件"
    sales: str = ""
    shipping: str = ""
    tags: list[str] = field(default_factory=list)
    ratings: dict[str, str] = field(default_factory=dict)
    material: str = ""
    material_en: str = ""
    size_cm: str = ""
    colors: str = ""
    colors_en: str = ""
    weight_g: int | None = None
    notes: str = ""

    @property
    def url(self) -> str:
        return f"https://detail.1688.com/offer/{self.offer_id}.html"

    @property
    def moq(self) -> int:
        return self.tiers[0].min_qty


@dataclass
class Run:
    query: str
    price_min: Decimal | None
    price_max: Decimal | None
    searched_at: str
    items: list[Item]  # the ones that go into the workbooks, numbered from 1
    excluded: list[str] = field(default_factory=list)  # offer ids marked "exclude": true
    sha256: str = ""  # of items.json as read, so a reader of quote.json can tell it changed since


def _dec(value, where: str, errors: list[str]) -> Decimal | None:
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError):
        errors.append(f"{where}: {value!r} is not a number")
        return None
    if not d.is_finite() or d <= 0:
        errors.append(f"{where}: must be more than 0")
        return None
    return d


def _text(raw: dict, key: str) -> str:
    value = raw.get(key)
    return "" if value is None else str(value).strip()


def load(path: Path) -> tuple[Run, list[str], list[str]]:
    """Read items.json. Returns the run, errors (must fix) and warnings (worth a look)."""
    try:
        raw_bytes = path.read_bytes()
        data = json.loads(raw_bytes.decode("utf-8"))
    except FileNotFoundError:
        raise QuoteError(f"no such file: {path}")
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise QuoteError(f"{path} is not valid JSON: {e}")
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise QuoteError('items.json must be an object with an "items" list')

    errors: list[str] = []
    warnings: list[str] = []
    query = _text(data, "query")
    if not query:
        errors.append('"query" (what was searched on 1688) is missing')
    pmin = _dec(data["price_min"], "price_min", errors) if data.get("price_min") is not None else None
    pmax = _dec(data["price_max"], "price_max", errors) if data.get("price_max") is not None else None

    items: list[Item] = []
    excluded: list[str] = []
    seen: dict[str, int] = {}
    all_errors, all_warnings = errors, warnings
    for n, raw in enumerate(data["items"], start=1):
        if not isinstance(raw, dict):
            all_errors.append(f"#{n}: not an object")
            continue
        # An excluded item goes nowhere, so its problems do not hold up the build.
        skip = raw.get("exclude") is True
        errors, warnings = ([], []) if skip else (all_errors, all_warnings)
        oid = _text(raw, "offer_id")
        where = f"#{n} ({oid or 'no offer_id'})"
        if not OFFER_ID.match(oid):
            errors.append(f"{where}: offer_id must be the number in detail.1688.com/offer/<id>.html")
        elif oid in seen:
            errors.append(f"{where}: same offer_id as #{seen[oid]}")
        else:
            seen[oid] = n
        title = _text(raw, "title")
        shop = _text(raw, "shop")
        if not title:
            errors.append(f"{where}: title is missing")
        if not shop:
            errors.append(f"{where}: shop is missing")

        tiers: list[Tier] = []
        raw_tiers = raw.get("tiers")
        if not isinstance(raw_tiers, list) or not raw_tiers:
            errors.append(f"{where}: tiers is missing (the 1688 price ladder, at least one step)")
        else:
            for k, t in enumerate(raw_tiers, start=1):
                if not isinstance(t, dict):
                    errors.append(f"{where} tier {k}: not an object")
                    continue
                price = _dec(t.get("price"), f"{where} tier {k} price", errors)
                try:
                    qty = int(t.get("min_qty", 1))
                except (TypeError, ValueError):
                    qty = 0
                if qty < 1:
                    errors.append(f"{where} tier {k}: min_qty must be a whole number from 1")
                if price is not None and qty >= 1:
                    tiers.append(Tier(qty, price))
            qtys = [t.min_qty for t in tiers]
            if qtys != sorted(set(qtys)):
                errors.append(f"{where}: tiers must go up in min_qty with no repeats")

        image = _text(raw, "image")
        if image and not IMAGE_URL.match(image):
            errors.append(f"{where}: image must be an https://….alicdn.com/ address from the 1688 page")

        weight = raw.get("weight_g")
        try:
            weight = int(weight) if weight not in (None, "") else None
        except (TypeError, ValueError):
            errors.append(f"{where}: weight_g must be a whole number of grams")
            weight = None

        ratings = raw.get("ratings") or {}
        if not isinstance(ratings, dict):
            errors.append(f"{where}: ratings must be an object like {{\"品质体验\": 4.0}}")
            ratings = {}
        tags = raw.get("tags") or []
        if not isinstance(tags, list):
            tags = [str(tags)]

        item = Item(
            no=len(items) + 1,
            offer_id=oid,
            title=title,
            tiers=tiers,
            shop=shop,
            name_en=_text(raw, "name_en"),
            image=image,
            unit=_text(raw, "unit") or "件",
            sales=_text(raw, "sales"),
            shipping=_text(raw, "shipping"),
            tags=[str(t).strip() for t in tags if str(t).strip()],
            ratings={str(k): str(v) for k, v in ratings.items() if str(v).strip()},
            material=_text(raw, "material"),
            material_en=_text(raw, "material_en"),
            size_cm=_text(raw, "size_cm"),
            colors=_text(raw, "colors"),
            colors_en=_text(raw, "colors_en"),
            weight_g=weight,
            notes=_text(raw, "notes"),
        )
        for key in ("name_en", "material_en", "size_cm", "colors_en"):
            if CJK.search(getattr(item, key)):
                errors.append(f"{where}: {key} goes on the customer sheet and must not contain Chinese")
        if not item.name_en:
            errors.append(f"{where}: name_en is missing (the English product name for the customer)")
        for zh, en in (("material", "material_en"), ("colors", "colors_en")):
            if getattr(item, zh) and not getattr(item, en):
                warnings.append(f"{where}: has {zh} but no {en}, so the customer sheet leaves it blank")
        if tiers and pmin is not None and pmax is not None and not (pmin <= tiers[0].price <= pmax):
            warnings.append(f"{where}: MOQ price ¥{tiers[0].price} is outside ¥{pmin}–{pmax}")
        if skip:
            excluded.append(oid)
        else:
            items.append(item)

    errors, warnings = all_errors, all_warnings
    if not items and not errors:
        errors.append("every item is excluded" if excluded else "items is empty")
    run = Run(query, pmin, pmax, _text(data, "searched_at") or date.today().isoformat(), items, excluded,
              hashlib.sha256(raw_bytes).hexdigest())
    return run, errors, warnings


# --------------------------------------------------------------------------- prices


def sell_price(cost: Decimal, markup: Decimal, rate: Decimal) -> Decimal:
    return (cost * (1 + markup / 100) / rate).quantize(CENT, rounding=ROUND_HALF_UP)


def _qty_ranges(tiers: list[Tier]) -> list[tuple[int, int | None]]:
    return [(t.min_qty, tiers[i + 1].min_qty - 1 if i + 1 < len(tiers) else None) for i, t in enumerate(tiers)]


def _range_label(lo: int, hi: int | None, unit: str) -> str:
    if hi is None:
        return f"≥{lo:,} {unit}"
    if hi == lo:
        return f"{lo:,} {unit}"
    return f"{lo:,}–{hi:,} {unit}"


def unit_en(unit: str, qty: int = 2) -> str:
    word = UNITS.get(unit, "pc")
    return word if qty == 1 else word + "s"


def tiers_cny(item: Item) -> str:
    return "\n".join(
        f"{_range_label(lo, hi, item.unit)}  ¥{t.price:.2f}"
        for t, (lo, hi) in zip(item.tiers, _qty_ranges(item.tiers))
    )


def tiers_sell(item: Item, markup: Decimal, rate: Decimal, symbol: str, skip_first: bool) -> str:
    rows = list(zip(item.tiers, _qty_ranges(item.tiers)))[1 if skip_first else 0:]
    return "\n".join(
        f"{_range_label(lo, hi, unit_en(item.unit))}: {symbol}{sell_price(t.price, markup, rate):.2f}"
        for t, (lo, hi) in rows
    )


# --------------------------------------------------------------------------- images


def _thumb_urls(url: str) -> list[str]:
    base = re.sub(r"(\.(?:jpe?g|png|webp))_.*$", r"\1", url, flags=re.I)
    urls = [base + "_220x220.jpg"] if re.search(r"\.(jpe?g|png)$", base, re.I) else []
    return urls + [base] + ([url] if url != base else [])


def _download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (quote sheet)"})
    with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310 (host checked by IMAGE_URL)
        return resp.read(5_000_000)


def fetch_images(items: list[Item], folder: Path, fetch=_download) -> dict[str, Path]:
    """Download one small thumbnail per item into folder/images. Reuses files already there."""
    from PIL import Image as PILImage

    folder.mkdir(parents=True, exist_ok=True)
    found: dict[str, Path] = {}
    for item in items:
        target = folder / f"{item.offer_id}.jpg"
        if target.exists():
            found[item.offer_id] = target
            continue
        if not item.image or not IMAGE_URL.match(item.image):
            continue
        for url in _thumb_urls(item.image):
            try:
                img = PILImage.open(io.BytesIO(fetch(url)))
                img = img.convert("RGB")
                img.thumbnail((240, 240))
                img.save(target, "JPEG", quality=85)
                found[item.offer_id] = target
                break
            except Exception:  # noqa: BLE001 - try the next size, then go without a photo
                continue
    return found


# --------------------------------------------------------------------------- workbooks


def _styles():
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    thin = Side(style="thin", color="D0D4DA")
    return {
        "title": Font(bold=True, size=15),
        "meta": Font(size=10, color="5F6670"),
        "head": Font(bold=True, color="1F2328"),
        "fill": PatternFill("solid", fgColor="EEF1F4"),
        "border": Border(left=thin, right=thin, top=thin, bottom=thin),
        "wrap": Alignment(wrap_text=True, vertical="center"),
        "center": Alignment(horizontal="center", vertical="center", wrap_text=True),
        "link": Font(color="0563C1", underline="single"),
    }


def _table(ws, header_row: int, columns: list[tuple[str, int]], rows: list[list], st, photo_col: int | None,
           photos: list[Path | None], center: set[int], formats: dict[int, str]) -> None:
    from openpyxl.drawing.image import Image as XLImage
    from openpyxl.utils import get_column_letter

    for c, (name, width) in enumerate(columns, start=1):
        cell = ws.cell(header_row, c, name)
        cell.font, cell.fill, cell.border, cell.alignment = st["head"], st["fill"], st["border"], st["center"]
        ws.column_dimensions[get_column_letter(c)].width = width
    for r, values in enumerate(rows, start=header_row + 1):
        for c, value in enumerate(values, start=1):
            cell = ws.cell(r, c, value)
            cell.border = st["border"]
            cell.alignment = st["center"] if c in center else st["wrap"]
            if c in formats:
                cell.number_format = formats[c]
        lines = max((str(v).count("\n") + 1 for v in values if isinstance(v, str)), default=1)
        ws.row_dimensions[r].height = max(66 if photo_col else 18, 15 * lines + 4)
        photo = photos[r - header_row - 1] if photo_col else None
        if photo:
            img = XLImage(str(photo))
            img.width = img.height = 80
            ws.add_image(img, f"{get_column_letter(photo_col)}{r}")
    ws.freeze_panes = ws.cell(header_row + 1, 1)


def build(run: Run, out_dir: Path, markup: Decimal, rate: Decimal, currency: str,
          photos: dict[str, Path], customer: str = "", terms: list[str] | None = None,
          today: date | None = None) -> tuple[Path, Path]:
    from openpyxl import Workbook

    today = today or date.today()
    currency = currency.upper()
    symbol = SYMBOLS.get(currency, currency + " ")
    money = f'"{symbol}"#,##0.00'
    st = _styles()
    with_photos = any(i.offer_id in photos for i in run.items)
    safe_customer = re.sub(r"[^\w.-]+", "-", customer).strip("-") if customer else ""
    customer_path = out_dir / f"Quotation-{safe_customer + '-' if safe_customer else ''}{today:%Y%m%d}.xlsx"
    internal_path = out_dir / INTERNAL_NAME

    # ---- internal: everything, for the user only
    wb = Workbook()
    ws = wb.active
    ws.title = "采购价"
    rng = f" · ¥{run.price_min}–{run.price_max}" if run.price_min and run.price_max else ""
    ws["A1"] = "采购价明细（内部，不要发给客户）"
    ws["A1"].font = st["title"]
    ws["A2"] = f"1688 搜索：{run.query}{rng} · 搜索日期 {run.searched_at} · 共 {len(run.items)} 款"
    ws["A3"] = (f"报价 = 采购价 × (1 + {markup}%) ÷ {rate}（{rate} 元人民币 = 1 {currency}），四舍五入到分"
                f" · 生成于 {today.isoformat()}")
    ws["A4"] = f"客户版：{customer_path.name}"
    for ref in ("A2", "A3", "A4"):
        ws[ref].font = st["meta"]
    cols = [("编号", 6)] + ([("图片", 13)] if with_photos else []) + [
        ("1688 标题", 34), ("英文名（客户版）", 26), ("起批量", 9), ("起批价 ¥", 10), ("价格阶梯 ¥", 22),
        (f"报价 {currency}（起批）", 13), (f"报价阶梯 {currency}", 24), ("运费 / 发货", 16), ("销量", 11),
        ("店铺", 22), ("店铺评分", 26), ("服务", 18), ("材质", 12), ("尺寸 cm", 12), ("颜色", 22),
        ("重量 g", 8), ("1688 链接", 11), ("备注", 24)]
    rows = []
    for i in run.items:
        rows.append([i.no] + ([None] if with_photos else []) + [
            i.title, i.name_en, f"{i.moq:,} {i.unit}", float(i.tiers[0].price), tiers_cny(i),
            float(sell_price(i.tiers[0].price, markup, rate)), tiers_sell(i, markup, rate, symbol, skip_first=False),
            i.shipping, i.sales, i.shop, " · ".join(f"{k} {v}" for k, v in i.ratings.items()), "、".join(i.tags),
            i.material, i.size_cm, i.colors, i.weight_g, "打开", i.notes])
    off = 1 if with_photos else 0  # every column after 编号 moves right by one when there are photos
    _table(ws, 6, cols, rows, st, 2 if with_photos else None, [photos.get(i.offer_id) for i in run.items],
           center={1, 4 + off, 5 + off, 7 + off, 17 + off, 18 + off},
           formats={5 + off: '"¥"#,##0.00', 7 + off: money})
    link_col = 18 + off
    for r, i in enumerate(run.items, start=7):
        cell = ws.cell(r, link_col)
        cell.hyperlink = i.url
        cell.font = st["link"]
    wb.save(internal_path)

    # ---- customer: marked-up prices, English only, nothing that points at the supplier
    wb = Workbook()
    ws = wb.active
    ws.title = "Quotation"
    ws["A1"] = "Quotation"
    ws["A1"].font = st["title"]
    ws["A2"] = f"Date: {today.isoformat()}" + (f"    Prepared for: {customer}" if customer else "")
    ws["A3"] = f"Prices in {currency} per unit, excluding shipping."
    for ref in ("A2", "A3"):
        ws[ref].font = st["meta"]
    cols = [("No.", 6)] + ([("Photo", 13)] if with_photos else []) + [
        ("Item", 34), ("Material", 14), ("Size (cm)", 13), ("Colors", 28), ("MOQ", 10),
        (f"Unit price ({currency})", 14), ("Volume pricing", 26)]
    rows = []
    for i in run.items:
        rows.append([i.no] + ([None] if with_photos else []) + [
            i.name_en, i.material_en, i.size_cm, i.colors_en, f"{i.moq:,} {unit_en(i.unit, i.moq)}",
            float(sell_price(i.tiers[0].price, markup, rate)), tiers_sell(i, markup, rate, symbol, skip_first=True)])
    _table(ws, 5, cols, rows, st, 2 if with_photos else None,
           [photos.get(i.offer_id) for i in run.items], center={1, 6 + off, 7 + off}, formats={7 + off: money})
    end = 5 + len(rows) + 2
    for k, line in enumerate(terms or []):
        ws.cell(end + k, 1, line).font = st["meta"]
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    for row in ws.iter_rows():
        for cell in row:
            if isinstance(cell.value, str) and CJK.search(cell.value):
                raise QuoteError(f"customer sheet cell {cell.coordinate} has Chinese text: {cell.value!r}")
    wb.save(customer_path)

    # ---- the record: what went into the two files, for the workbench and the next rebuild
    record = {
        "version": 1,
        "built_at": datetime.now().isoformat(timespec="seconds"),
        "items_sha256": run.sha256,
        "markup": str(markup),
        "rate": str(rate),
        "currency": currency,
        "symbol": symbol,
        "customer": customer,
        "terms": list(terms or []),
        "images": with_photos,
        "internal_file": internal_path.name,
        "customer_file": customer_path.name,
        "items": [{"offer_id": i.offer_id, "no": i.no, "photo": i.offer_id in photos,
                   "sell": [{"min_qty": t.min_qty, "price": f"{sell_price(t.price, markup, rate):.2f}"}
                            for t in i.tiers]}
                  for i in run.items],
    }
    tmp = out_dir / f".{RECORD_NAME}.tmp"
    tmp.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(out_dir / RECORD_NAME)
    return internal_path, customer_path


# --------------------------------------------------------------------------- command line


def workspace() -> Path:
    return Path(os.environ.get("OUTREACH_HOME") or Path.home() / "b2b-outreach").expanduser()


def cmd_new(args) -> int:
    name = re.sub(r"[\s/\\:]+", "-", args.name.strip()).strip("-.") or "quote"
    folder = workspace() / "quotes" / f"{date.today().isoformat()}-{name}"
    folder.mkdir(parents=True, exist_ok=True)
    print(folder)
    return 0


def _report(run: Run, errors: list[str], warnings: list[str]) -> None:
    prices = [i.tiers[0].price for i in run.items if i.tiers]
    print(f"{len(run.items)} items for {run.query!r}"
          + (f", MOQ price ¥{min(prices)}–{max(prices)}" if prices else "")
          + (f" ({len(run.excluded)} excluded)" if run.excluded else ""))
    for w in warnings:
        print(f"  note: {w}")
    for e in errors:
        print(f"  ERROR: {e}")


def cmd_check(args) -> int:
    run, errors, warnings = load(Path(args.items))
    _report(run, errors, warnings)
    print("ok" if not errors else f"{len(errors)} error(s): fix items.json and run check again")
    return 0 if not errors else 1


def cmd_build(args) -> int:
    path = Path(args.items).expanduser().resolve()
    run, errors, warnings = load(path)
    try:
        markup = Decimal(str(args.markup).rstrip("%"))
        if not markup.is_finite() or markup < 0:
            raise InvalidOperation
    except InvalidOperation:
        errors.append("--markup must be a percentage from 0, e.g. 30")
        markup = Decimal(0)
    rate = _dec(args.rate, "--rate", errors)
    if not re.fullmatch(r"[A-Za-z]{3}", args.currency):
        errors.append("--currency must be a three-letter code like USD")
    if errors:
        _report(run, errors, warnings)
        return 1
    out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    photos = fetch_images(run.items, out_dir / "images") if args.images else {}
    internal, customer = build(run, out_dir, markup, rate, args.currency, photos, args.customer or "", args.terms)
    _report(run, [], warnings)
    if args.images:
        missing = [str(i.no) for i in run.items if i.offer_id not in photos]
        print(f"photos: {len(photos)} of {len(run.items)}" + (f" (none for #{', #'.join(missing)})" if missing else ""))
    print(f"internal (keep):   {internal}")
    print(f"customer (send):   {customer}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="quote", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("new", help="make a folder for one sourcing run and print its path")
    s.add_argument("name", help="what is being sourced, e.g. 女士手提包-20-30")
    s.set_defaults(func=cmd_new)
    s = sub.add_parser("check", help="validate items.json")
    s.add_argument("items")
    s.set_defaults(func=cmd_check)
    s = sub.add_parser("build", help="write the internal and customer workbooks")
    s.add_argument("items")
    s.add_argument("--markup", required=True, help="percent added to the supplier price, e.g. 30")
    s.add_argument("--rate", required=True, help="yuan per unit of the customer currency, e.g. 7.2")
    s.add_argument("--currency", default="USD")
    s.add_argument("--images", action="store_true", help="download a thumbnail per item from alicdn.com and embed it")
    s.add_argument("--customer", help="customer name for the customer sheet and file name")
    s.add_argument("--terms", action="append", help="extra line under the customer table (repeatable)")
    s.add_argument("--out-dir", help="default: the folder of items.json")
    s.set_defaults(func=cmd_build)
    args = p.parse_args(argv)
    try:
        return args.func(args)
    except QuoteError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

"""Tests for scripts/quote.py.

Run from the repository root:
  uv run --with pytest --with 'openpyxl>=3.1,<4' --with pillow pytest skills/1688-sourcing/tests -q
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import re
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import load_workbook

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "quote.py"
spec = importlib.util.spec_from_file_location("quote", SCRIPT)
quote = importlib.util.module_from_spec(spec)
sys.modules["quote"] = quote  # dataclasses look the module up while the class is built
spec.loader.exec_module(quote)

CJK = re.compile(r"[㐀-鿿]")


def item(**over):
    base = {
        "offer_id": "954742898337",
        "title": "小众设计夹棉单肩斜挎包女亮面银色尼龙小方包",
        "name_en": "Quilted nylon mini crossbody bag",
        "image": "https://cbu01.alicdn.com/img/ibank/O1CN01abc_!!2220040107690-0-cib.jpg_460x460q100.jpg_.webp",
        "tiers": [{"min_qty": 1, "price": 24.5}, {"min_qty": 200, "price": 23.5}],
        "unit": "个",
        "shop": "高碑店市新辉箱包厂",
        "sales": "900+件",
        "shipping": "运费¥6起 · 承诺48小时发货",
        "tags": ["退货包运费", "先采后付"],
        "ratings": {"品质体验": 4.0, "物流时效": 2.9},
        "material": "尼龙",
        "material_en": "Nylon",
        "size_cm": "21 × 17 × 9",
        "colors": "黑色、银色",
        "colors_en": "Black, silver",
        "weight_g": 220,
    }
    base.update(over)
    return base


def write(tmp_path: Path, items: list[dict], **top) -> Path:
    data = {"query": "女士手提包", "price_min": 20, "price_max": 30, "searched_at": "2026-12-02", "items": items}
    data.update(top)
    path = tmp_path / "items.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def all_text(path: Path) -> list[str]:
    wb = load_workbook(path)
    return [str(c.value) for ws in wb for row in ws.iter_rows() for c in row if c.value is not None]


def test_sell_price_rounds_half_up_to_cents():
    assert quote.sell_price(Decimal("24.5"), Decimal(30), Decimal("7.2")) == Decimal("4.42")  # 4.4236
    assert quote.sell_price(Decimal("23.5"), Decimal(30), Decimal("7.2")) == Decimal("4.24")  # 4.2430
    assert quote.sell_price(Decimal("10"), Decimal(0), Decimal("8")) == Decimal("1.25")
    assert quote.sell_price(Decimal("1.3"), Decimal(0), Decimal("2")) == Decimal("0.65")


def test_tier_labels_cover_each_range(tmp_path):
    run, errors, _ = quote.load(write(tmp_path, [item(
        tiers=[{"min_qty": 1, "price": 24}, {"min_qty": 200, "price": 23}, {"min_qty": 2000, "price": 22}])]))
    assert not errors
    i = run.items[0]
    assert quote.tiers_cny(i) == "1–199 个  ¥24.00\n200–1,999 个  ¥23.00\n≥2,000 个  ¥22.00"
    assert quote.tiers_sell(i, Decimal(30), Decimal("7.2"), "$", skip_first=True) == \
        "200–1,999 pcs: $4.15\n≥2,000 pcs: $3.97"


def test_check_lists_what_to_fix(tmp_path):
    path = write(tmp_path, [
        item(),
        item(),  # same offer_id
        item(offer_id="abc", tiers=[]),
        item(offer_id="123456789", name_en="女包", image="https://example.com/x.jpg"),
        item(offer_id="223456789", tiers=[{"min_qty": 50, "price": 20}, {"min_qty": 10, "price": 19}]),
        item(offer_id="323456789", name_en="", material_en="", tiers=[{"min_qty": 1, "price": 35}]),
    ])
    _, errors, warnings = quote.load(path)
    text = "\n".join(errors)
    assert "#2 (954742898337): same offer_id as #1" in text
    assert "#3 (abc): offer_id must be" in text and "#3 (abc): tiers is missing" in text
    assert "#4 (123456789): image must be" in text
    assert "#4 (123456789): name_en goes on the customer sheet and must not contain Chinese" in text
    assert "#5 (223456789): tiers must go up" in text
    assert "#6 (323456789): name_en is missing" in text
    assert any("#6" in w and "material_en" in w for w in warnings)
    assert any("#6" in w and "outside ¥20–30" in w for w in warnings)
    assert quote.main(["check", str(path)]) == 1
    assert quote.main(["check", str(write(tmp_path, [item()]))]) == 0


def test_build_keeps_supplier_details_out_of_the_customer_file(tmp_path):
    path = write(tmp_path, [item(), item(offer_id="1045718384572", shop="高碑店市白沟京瑞皮件厂",
                                         name_en="Vintage top-handle bag", tiers=[{"min_qty": 1, "price": 24.3}])])
    run, errors, _ = quote.load(path)
    assert not errors
    internal, customer = quote.build(run, tmp_path, Decimal(30), Decimal("7.2"), "usd", {},
                                     customer="Acme Boutique", terms=["Samples available on request."],
                                     today=date(2026, 12, 2))
    assert internal.name == "采购价-内部.xlsx"
    assert customer.name == "Quotation-Acme-Boutique-20261202.xlsx"

    cust = all_text(customer)
    joined = "\n".join(cust)
    assert not CJK.search(joined)
    for secret in ("954742898337", "1045718384572", "1688", "¥", "alicdn", "24.5", "皮件厂"):
        assert secret not in joined
    ws = load_workbook(customer).active
    assert ws["A3"].value == "Prices in USD per unit, excluding shipping."
    assert [c.value for c in ws[5]] == ["No.", "Item", "Material", "Size (cm)", "Colors", "MOQ",
                                         "Unit price (USD)", "Volume pricing"]
    assert [c.value for c in ws[6]] == [1, "Quilted nylon mini crossbody bag", "Nylon", "21 × 17 × 9",
                                         "Black, silver", "1 pc", 4.42, "≥200 pcs: $4.24"]
    assert ws["G7"].value == 4.39 and ws["H7"].value in (None, "")
    assert "Samples available on request." in cust

    wi = load_workbook(internal).active
    assert "30%" in wi["A3"].value and "7.2" in wi["A3"].value
    row = [c.value for c in wi[7]]
    assert row[0] == 1 and row[1].startswith("小众设计") and row[4] == 24.5 and row[6] == 4.42
    assert row[10] == "高碑店市新辉箱包厂"
    assert wi.cell(7, 18).hyperlink.target == "https://detail.1688.com/offer/954742898337.html"


def test_excluded_items_are_left_out_and_each_build_is_recorded(tmp_path):
    path = write(tmp_path, [
        item(offer_id="111111111", name_en="", exclude=True),  # broken, but excluded: holds nothing up
        item(),
        item(offer_id="1045718384572", name_en="Vintage top-handle bag",
             tiers=[{"min_qty": 1, "price": 24.3}, {"min_qty": 50, "price": 23}]),
    ])
    run, errors, _ = quote.load(path)
    assert not errors
    assert [(i.no, i.offer_id) for i in run.items] == [(1, "954742898337"), (2, "1045718384572")]
    assert run.excluded == ["111111111"]
    assert run.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()

    internal, customer = quote.build(run, tmp_path, Decimal(30), Decimal("7.2"), "usd", {}, customer="Acme",
                                     terms=["Samples on request."], today=date(2026, 12, 2))
    assert "111111111" not in "\n".join(all_text(internal))
    rec = json.loads((tmp_path / "quote.json").read_text(encoding="utf-8"))
    assert {k: rec[k] for k in ("markup", "rate", "currency", "symbol", "customer", "terms", "images")} == {
        "markup": "30", "rate": "7.2", "currency": "USD", "symbol": "$", "customer": "Acme",
        "terms": ["Samples on request."], "images": False}
    assert (rec["internal_file"], rec["customer_file"]) == (internal.name, customer.name)
    assert rec["items_sha256"] == run.sha256
    assert rec["items"][1] == {"offer_id": "1045718384572", "no": 2, "photo": False,
                               "sell": [{"min_qty": 1, "price": "4.39"}, {"min_qty": 50, "price": "4.15"}]}

    _, errors, _ = quote.load(write(tmp_path, [item(exclude=True)]))
    assert errors == ["every item is excluded"]


def test_build_command_rejects_bad_numbers(tmp_path, capsys):
    path = write(tmp_path, [item()])
    assert quote.main(["build", str(path), "--markup", "-5", "--rate", "7.2"]) == 1
    assert quote.main(["build", str(path), "--markup", "30", "--rate", "0"]) == 1
    assert quote.main(["build", str(path), "--markup", "30%", "--rate", "7.2", "--currency", "dollars"]) == 1
    assert "--markup must be" in capsys.readouterr().out
    assert quote.main(["build", str(path), "--markup", "30%", "--rate", "7.2"]) == 0
    assert (tmp_path / "采购价-内部.xlsx").exists()


def test_images_only_from_alicdn_and_embedded_in_both_files(tmp_path):
    from PIL import Image as PILImage

    buf = io.BytesIO()
    PILImage.new("RGB", (460, 460), (200, 40, 40)).save(buf, "PNG")
    asked: list[str] = []

    def fake_fetch(url):
        asked.append(url)
        return buf.getvalue()

    run, errors, _ = quote.load(write(tmp_path, [item(), item(offer_id="1045718384572", image="")]))
    assert not errors
    photos = quote.fetch_images(run.items, tmp_path / "images", fetch=fake_fetch)
    assert list(photos) == ["954742898337"]
    assert asked == ["https://cbu01.alicdn.com/img/ibank/O1CN01abc_!!2220040107690-0-cib.jpg_220x220.jpg"]
    assert PILImage.open(photos["954742898337"]).size == (240, 240)
    assert quote.fetch_images(run.items, tmp_path / "images", fetch=fake_fetch) == photos and len(asked) == 1

    internal, customer = quote.build(run, tmp_path, Decimal(30), Decimal("7.2"), "USD", photos)
    for path in (internal, customer):
        ws = load_workbook(path).active
        assert len(ws._images) == 1
    assert load_workbook(customer).active["B5"].value == "Photo"


def test_new_makes_a_dated_folder_in_the_workspace(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OUTREACH_HOME", str(tmp_path))
    assert quote.main(["new", "女士手提包 20/30"]) == 0
    folder = Path(capsys.readouterr().out.strip())
    assert folder.parent == tmp_path / "quotes"
    assert folder.name == f"{date.today().isoformat()}-女士手提包-20-30" and folder.is_dir()

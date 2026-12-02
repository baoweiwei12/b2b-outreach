"""报价单 API: reading the runs the 1688-sourcing skill writes, marking items out, rebuilding, opening files."""
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from outreach import quotes

RUN = "2026-12-02-女士手提包-20-30"
BASE = f"/api/quotes/{RUN}"


def item(oid: str, **kw) -> dict:
    base = {"offer_id": oid, "title": f"女包 {oid}", "name_en": "Quilted mini crossbody bag", "shop": "新辉箱包厂",
            "tiers": [{"min_qty": 1, "price": 24.5}, {"min_qty": 200, "price": 23.5}], "unit": "个",
            "material": "尼龙", "material_en": "Nylon", "ratings": {"品质体验": 4.0}, "tags": ["先采后付"],
            "weight_g": 220}
    return {**base, **kw}


@pytest.fixture
def run(settings) -> Path:
    d = settings.quotes_dir / RUN
    (d / "images").mkdir(parents=True)
    data = {"query": "女士手提包", "price_min": 20, "price_max": 30, "searched_at": "2026-12-02",
            "items": [item("954742898337"), item("1045718384572", tiers=[{"min_qty": 3, "price": 21}]),
                      item("745416331328", tiers=[{"min_qty": 1, "price": 29.5}])]}
    (d / "items.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    (d / "images" / "954742898337.jpg").write_bytes(b"\xff\xd8\xff fake jpeg")
    return d


def fake_build(settings, calls: list[list[str]], returncode: int = 0, output: str = ""):
    """Stands in for the quote command: records the arguments and writes a quote.json like it does."""
    def runner(args, cwd, env):
        calls.append(args)
        if returncode == 0:
            raw = (cwd / "items.json").read_bytes()
            kept = [x for x in json.loads(raw)["items"] if not x.get("exclude")]
            rec = {"version": 1, "built_at": "2026-12-02T15:30:00", "items_sha256": hashlib.sha256(raw).hexdigest(),
                   "markup": "30", "rate": "6.72", "currency": "USD", "symbol": "$", "customer": "Acme",
                   "terms": ["Samples on request."], "images": True, "internal_file": "采购价-内部.xlsx",
                   "customer_file": "Quotation-Acme-20261202.xlsx",
                   "items": [{"offer_id": x["offer_id"], "no": n, "photo": False,
                              "sell": [{"min_qty": t["min_qty"], "price": "4.00"} for t in x["tiers"]]}
                             for n, x in enumerate(kept, start=1)]}
            (cwd / "quote.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
            for name in (rec["internal_file"], rec["customer_file"]):
                (cwd / name).write_bytes(b"xlsx")
        return subprocess.CompletedProcess(args, returncode, output, "")
    return runner


def test_no_quotes_yet(client, settings):
    r = client.get("/api/quotes").json()
    assert r["runs"] == [] and r["root"] == str(settings.quotes_dir)


def test_list_and_detail_before_any_build(client, run):
    [s] = client.get("/api/quotes").json()["runs"]
    assert {k: s[k] for k in ("name", "query", "price_min", "price_max", "count", "excluded", "moq_min", "moq_max",
                              "built", "stale", "problem")} == {
        "name": RUN, "query": "女士手提包", "price_min": "20", "price_max": "30", "count": 3, "excluded": 0,
        "moq_min": "21.00", "moq_max": "29.50", "built": None, "stale": False, "problem": ""}
    d = client.get(f"/api/quotes/{RUN}").json()
    assert d["path"] == str(run)
    first = d["items"][0]
    assert first["offer_id"] == "954742898337" and first["photo"] is True and first["no"] is None
    assert first["url"] == "https://detail.1688.com/offer/954742898337.html"
    assert first["tiers"] == [{"min_qty": 1, "cny": "24.50", "sell": None}, {"min_qty": 200, "cny": "23.50", "sell": None}]
    assert d["items"][1]["moq"] == 3 and d["items"][1]["photo"] is False
    assert client.get(f"{BASE}/photos/954742898337").content.startswith(b"\xff\xd8")


def test_only_run_folders_and_their_photos_are_reachable(client, run, settings):
    (settings.quotes_dir / ".hidden").mkdir()
    (settings.quotes_dir / ".hidden" / "items.json").write_text("{}", encoding="utf-8")
    for url in ("/api/quotes/.hidden", "/api/quotes/..%2F..%2Fetc", "/api/quotes/nope",
                f"{BASE}/photos/1045718384572", f"{BASE}/photos/..%2Fitems.json", f"{BASE}/photos/abc"):
        assert client.get(url).status_code == 404, url
    assert [r["name"] for r in client.get("/api/quotes").json()["runs"]] == [RUN]


def test_mark_items_out_and_back_in(client, run):
    r = client.patch(f"{BASE}/items/1045718384572", json={"excluded": True})
    assert r.status_code == 200
    d = r.json()
    assert (d["count"], d["excluded"]) == (2, 1) and d["items"][-1]["offer_id"] == "1045718384572"
    assert d["items"][-1]["excluded"] is True
    saved = json.loads((run / "items.json").read_text(encoding="utf-8"))
    assert saved["items"][1]["exclude"] is True and saved["items"][1]["title"] == "女包 1045718384572"

    client.patch(f"{BASE}/items/745416331328", json={"excluded": True})
    r = client.patch(f"{BASE}/items/954742898337", json={"excluded": True})
    assert r.status_code == 400 and "至少" in r.json()["error"]
    assert client.patch(f"{BASE}/items/123456789", json={"excluded": True}).status_code == 404
    assert client.patch(f"{BASE}/items/1045718384572", json={"excluded": True},
                        headers={"X-Workbench": "0"}).status_code == 403

    client.patch(f"{BASE}/items/1045718384572", json={"excluded": False})
    saved = json.loads((run / "items.json").read_text(encoding="utf-8"))
    assert "exclude" not in saved["items"][1]


def test_rebuild_runs_the_quote_command_and_reads_back_its_record(client, run, monkeypatch):
    calls: list[list[str]] = []
    monkeypatch.setattr(quotes, "_run", fake_build(client.app.state.runtime.settings, calls))
    body = {"markup": "30%", "rate": " 6.72 ", "currency": "usd", "customer": "Acme", "images": True}
    d = client.post(f"{BASE}/build", json=body).json()
    args = calls[0]
    assert args[1:4] == ["run", "--quiet", "--script"] and args[4].endswith("quote.py")
    assert args[5:] == ["build", str(run / "items.json"), "--markup=30", "--rate=6.72", "--currency=USD", "--images",
                        "--customer=Acme"]
    assert d["built"]["customer_file"] == "Quotation-Acme-20261202.xlsx" and d["built"]["customer_exists"] is True
    assert d["stale"] is False and d["sell_min"] == "4.00"
    assert d["items"][0]["no"] == 1 and d["items"][0]["tiers"][0]["sell"] == "4.00"

    # Marking an item out makes the files out of date until the next build, which keeps the terms.
    d = client.patch(f"{BASE}/items/745416331328", json={"excluded": True}).json()
    assert d["stale"] is True and d["items"][-1]["no"] == 3
    client.post(f"{BASE}/build", json={**body, "images": False, "customer": ""})
    assert calls[1][-2:] == ["--currency=USD", "--terms=Samples on request."]
    assert client.get(BASE).json()["stale"] is False


@pytest.mark.parametrize("change, message", [
    ({"markup": "abc"}, "加价要填数字"),
    ({"markup": "-5"}, "加价要大于等于 0"),
    ({"rate": "0"}, "汇率要大于 0"),
    ({"currency": "U$D"}, "币种"),
    ({"customer": "某某公司"}, "请用英文"),
    ({"customer": "--evil\nline"}, "不能用的字符"),
])
def test_rebuild_checks_the_numbers_first(client, run, monkeypatch, change, message):
    calls: list[list[str]] = []
    monkeypatch.setattr(quotes, "_run", fake_build(None, calls))
    r = client.post(f"{BASE}/build", json={"markup": "30", "rate": "6.72", **change})
    assert r.status_code == 400 and message in r.json()["error"]
    assert calls == []


def test_a_failed_build_shows_what_the_command_said(client, run, monkeypatch):
    monkeypatch.setattr(quotes, "_run", fake_build(None, [], returncode=1, output="  ERROR: #2: name_en is missing"))
    r = client.post(f"{BASE}/build", json={"markup": "30", "rate": "6.72"})
    assert r.status_code == 400 and r.json()["error"] == "生成失败：\nERROR: #2: name_en is missing"


def test_open_files_and_folder(client, run, monkeypatch):
    opened: list[Path] = []
    monkeypatch.setattr(quotes, "_os_open", opened.append)
    assert client.post(f"{BASE}/open", json={"target": "customer"}).status_code == 404
    assert client.post(f"{BASE}/open", json={"target": "folder"}).json()["path"] == str(run)
    monkeypatch.setattr(quotes, "_run", fake_build(None, []))
    client.post(f"{BASE}/build", json={"markup": "30", "rate": "6.72"})
    client.post(f"{BASE}/open", json={"target": "internal"})
    assert opened == [run, run / "采购价-内部.xlsx"]
    assert client.post(f"{BASE}/open", json={"target": "../x"}).status_code == 422


QUOTE_SCRIPT = Path(quotes.__file__).resolve().parents[3] / "1688-sourcing" / "scripts" / "quote.py"


@pytest.mark.skipif(not QUOTE_SCRIPT.is_file() or shutil.which("uv") is None,
                    reason="needs the 1688-sourcing skill next to this one, and uv")
def test_rebuild_with_the_real_quote_command(client, run):
    r = client.post(f"{BASE}/build", json={"markup": "30", "rate": "7.2", "images": False})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["built"]["markup"] == "30" and d["built"]["rate"] == "7.2" and d["stale"] is False
    assert d["items"][0]["tiers"][0]["sell"] == "4.42"  # 24.5 × 1.3 ÷ 7.2 = 4.4236
    assert (run / d["built"]["customer_file"]).is_file() and (run / "采购价-内部.xlsx").is_file()

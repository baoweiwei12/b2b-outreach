import datetime as dt

from outreach import rules


def test_web_key_keeps_path_on_shared_hosts():
    assert rules.web_key("https://www.ZenSpa.com/about") == "zenspa.com"
    assert rules.web_key("vagaro.com/zenspa/") == "vagaro.com/zenspa"
    assert rules.web_key("https://zen.wixsite.com/home") == "zen.wixsite.com/home"


def test_ig_and_social_keys():
    assert rules.ig_key("https://www.instagram.com/Zen.Spa/?hl=en") == "zen.spa"
    assert rules.ig_key("@zen.spa") == "zen.spa"
    assert rules.social_key("https://m.facebook.com/profile.php?id=42") == "facebook.com/profile.php?id=42"
    assert rules.social_key("https://www.linkedin.com/in/someone/") == "linkedin.com/in/someone"


def test_lead_keys_match_on_any_identity():
    a = rules.lead_keys({"business": "Zen Spa", "city": "Irvine", "phone": "+1 (949) 555-0100"})
    b = rules.lead_keys({"business": "zen-spa", "city": "IRVINE"})
    c = rules.lead_keys({"phone": "949.555.0100"})
    assert a & b and a & c
    assert rules.lead_keys({"phone": "555-0100"}) == set()


def test_blockers():
    assert rules.draft_blockers("instagram", "@x", "", "Hi there") == []
    got = rules.draft_blockers("email", "", "", "Hi {名字}, 待补充")
    assert "没有收件人" in got and "邮件没有主题" in got and "含有「待补充」" in got
    assert any("{名字}" in b for b in got)
    assert any("LinkedIn" in b for b in rules.draft_blockers("linkedin", "x", "", "a" * 201))
    assert rules.draft_blockers("linkedin", "x", "", "a" * 200) == []


def test_hash_covers_recipient_subject_and_text():
    h = rules.draft_hash("email", "a@b.c", "Hi", "Body")
    assert h != rules.draft_hash("email", "x@b.c", "Hi", "Body")
    assert h != rules.draft_hash("email", "a@b.c", "Hi!", "Body")
    assert h != rules.draft_hash("email", "a@b.c", "Hi", "Body.")
    assert len(h) == 16


def test_approval_state():
    today = dt.date(2026, 12, 2)
    at = dt.datetime(2026, 12, 2, 9)
    assert rules.approval_state("pending", None, "", "h", [], today) == "pending"
    assert rules.approval_state("approved", at, "h", "h", [], today) == "ok"
    assert rules.approval_state("approved", at, "h", "h2", [], today) == "changed"
    assert rules.approval_state("approved", at, "h", "h", ["x"], today) == "blocked"
    assert rules.approval_state("approved", at, "h", "h", [], today + dt.timedelta(days=1)) == "expired"


def test_next_followup():
    today = dt.date(2026, 12, 10)
    assert rules.next_followup("contacted", dt.date(2026, 12, 6), 1, today) == "followup1"
    assert rules.next_followup("contacted", dt.date(2026, 12, 7), 1, today) is None
    assert rules.next_followup("contacted", dt.date(2026, 12, 3), 2, today) == "followup2"
    assert rules.next_followup("contacted", dt.date(2026, 12, 1), 3, today) is None
    assert rules.next_followup("replied", dt.date(2026, 12, 1), 1, today) is None
    assert rules.next_followup("contacted", dt.date(2026, 12, 10), 1, today, days=0) == "followup1"

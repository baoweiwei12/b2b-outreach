import pytest
from sqlalchemy import update

from outreach.errors import Conflict, Invalid, NotFound
from outreach.models import Draft

from .conftest import lead


def ig_draft(code="L0001", **kw):
    return {"lead_id": code, "channel": "instagram", "recipient": "@zen", "text": "Hi Zen, love the rituals.", **kw}


def test_add_lead_assigns_codes_and_refuses_duplicates(svc):
    a = svc.add_lead(lead(instagram="https://instagram.com/Zen/"))
    assert (a.code, a.status, a.instagram, a.touches) == ("L0001", "new", "zen", 0)
    with pytest.raises(Conflict, match="duplicate of L0001"):
        svc.add_lead({"business": "Other name", "instagram": "@zen"})
    with pytest.raises(Invalid, match="unknown fields"):
        svc.add_lead({"business": "X", "colour": "red"})
    with pytest.raises(Invalid, match="business is required"):
        svc.add_lead({"city": "Irvine"})
    assert svc.add_lead({"business": "Second"}).code == "L0002"


def test_import_dry_run_writes_nothing_and_dedupes_within_batch(svc):
    items = [lead(), lead(email="other@zen.com"), {"business": "B", "city": "LA"}]
    res = svc.import_leads(items, dry_run=True)
    assert [r.code for r in res] == ["L0001", None, "L0002"]
    assert "duplicate of L0001" in res[1].error
    assert svc.leads() == []
    assert [r.code for r in svc.import_leads(items)] == ["L0001", None, "L0002"]
    assert len(svc.leads()) == 2


def test_add_drafts_checks_each_item(svc):
    svc.add_lead(lead())
    svc.add_lead({"business": "Closed", "status": "do_not_contact"})
    res = svc.add_drafts([ig_draft(), ig_draft(), ig_draft("L0009"), ig_draft("L0002"),
                          {**ig_draft(), "channel": "sms"}, {**ig_draft(), "extra": 1}])
    assert res[0].code == "D0001"
    assert "already has an open draft D0001" in res[1].error
    assert res[2].error == "no such lead"
    assert res[3].error == "lead is do_not_contact"
    assert "channel must be" in res[4].error
    assert "unknown fields" in res[5].error
    assert svc.lead("L0001").status == "drafted"


def test_approval_lifecycle(svc, clock):
    svc.add_lead(lead())
    svc.add_drafts([ig_draft()])
    d = svc.draft("D0001")
    assert svc.ready() == {"ready": [], "not_ready": []}

    with pytest.raises(Conflict):
        svc.approve_draft("D0001", "stale-hash")
    svc.approve_draft("D0001", svc.hash_of(d))
    assert svc.state_of(d) == "ok"
    assert [r["id"] for r in svc.ready()["ready"]] == ["D0001"]

    # Editing approved text sends it back for approval.
    svc.edit_draft("D0001", text="Hi Zen, new words.")
    assert d.status == "pending" and d.approved_at is None
    svc.approve_draft("D0001", svc.hash_of(d))

    # Approval lasts for the day it was given.
    clock.advance(days=1)
    assert svc.state_of(d) == "expired"
    assert svc.ready()["not_ready"] == [{"id": "D0001", "lead_id": "L0001", "reason": "expired"}]
    with pytest.raises(Invalid, match="not ready"):
        svc.mark_sent("D0001")


def test_text_changed_behind_the_workbench_is_not_sendable(svc):
    svc.add_lead(lead())
    svc.add_drafts([ig_draft()])
    d = svc.draft("D0001")
    svc.approve_draft("D0001", svc.hash_of(d))
    svc.s.execute(update(Draft).where(Draft.id == d.id).values(text="Something else"))
    svc.s.expire_all()
    assert svc.state_of(svc.draft("D0001")) == "changed"
    assert svc.ready()["ready"] == []


def test_blocked_drafts_cannot_be_approved(svc):
    svc.add_lead(lead())
    res = svc.add_drafts([{"lead_id": "L0001", "channel": "email", "recipient": "hi@zen.com", "subject": "Hi",
                           "text": "Hi {名字}"}])
    assert res[0].warnings
    with pytest.raises(Invalid, match="占位符"):
        svc.approve_draft("D0001", svc.hash_of(svc.draft("D0001")))
    d = svc.approve_draft("D0001", svc.hash_of(svc.draft("D0001")), text="Hi Alex")
    assert d.status == "approved"


def test_mark_sent_logs_exact_text_and_updates_lead(svc, clock):
    svc.add_lead(lead())
    svc.add_drafts([{"lead_id": "L0001", "channel": "email", "recipient": "hi@zen.com", "subject": "Beds",
                     "text": "Hello"}])
    svc.approve_draft("D0001", svc.hash_of(svc.draft("D0001")))
    d = svc.mark_sent("D0001")
    assert d.status == "sent" and d.sent_at == clock.now()
    [entry] = svc.log_entries()
    assert (entry.text, entry.draft_id) == ("Subject: Beds\n\nHello", d.id)
    lead_row = svc.lead("L0001")
    assert (lead_row.status, lead_row.touches, lead_row.channel) == ("contacted", 1, "email")
    assert svc.today_summary()["left"] == {"instagram": 2, "email": 2, "total": 3}
    with pytest.raises(Invalid):
        svc.edit_draft("D0001", text="x")
    with pytest.raises(Invalid):
        svc.mark_sent("D0001")


def test_closing_a_lead_skips_its_drafts_and_blocks_restore(svc):
    svc.add_lead(lead())
    svc.add_drafts([ig_draft()])
    svc.skip_draft("D0001", "old reason")
    svc.restore_draft("D0001")
    svc.approve_draft("D0001", svc.hash_of(svc.draft("D0001")))
    svc.update_lead("L0001", {"status": "do_not_contact"})
    d = svc.draft("D0001")
    assert d.status == "skipped" and d.note == "店铺标记为「勿再联系」"
    with pytest.raises(Invalid, match="不能再联系"):
        svc.restore_draft("D0001")
    assert svc.add_drafts([ig_draft()])[0].error == "lead is do_not_contact"


def test_skip_and_restore_move_the_lead(svc):
    svc.add_lead(lead())
    svc.add_drafts([ig_draft()])
    svc.skip_draft("D0001", "too pushy")
    assert svc.lead("L0001").status == "qualified"
    assert svc.draft("D0001").note == "too pushy"
    svc.restore_draft("D0001")
    assert (svc.draft("D0001").status, svc.lead("L0001").status) == ("pending", "drafted")


def test_reply_and_followups(svc, clock):
    svc.add_lead(lead())
    svc.log("L0001", "instagram", "first", "Hi")
    assert svc.due() == []
    clock.advance(days=4)
    assert [(x.code, k) for x, k in svc.due()] == [("L0001", "followup1")]
    svc.log("L0001", "instagram", "reply", "Tell me more")
    assert svc.lead("L0001").status == "replied"
    assert svc.due() == []
    assert svc.today_summary()["total"] == 0


def test_unknown_things(svc):
    with pytest.raises(NotFound):
        svc.lead("L0404")
    with pytest.raises(NotFound):
        svc.draft("D0404")
    with pytest.raises(Invalid):
        svc.update_lead(svc.add_lead(lead()).code, {"status": "maybe"})

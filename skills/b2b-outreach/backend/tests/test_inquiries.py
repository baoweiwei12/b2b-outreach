"""Alibaba.com inquiries: syncing conversations, deciding what each needs, and guarding stale drafts."""
import datetime as dt

import pytest

from outreach import rules
from outreach.errors import Invalid

TEMPLATE = "Hi there,\nThanks for your message. This is Ivy.\nCould you tell me your target market?"


def conv(n="20510815997", messages=None, **kw):
    msgs = messages if messages is not None else [
        {"at": "2026-11-14 12:47", "from": "buyer", "text": "Hi, can I get 3 black ones and one without the sink?"},
    ]
    return {"alibaba": n, "business": "Chloe U", "country": "US", "email": "chloe@example.com", "messages": msgs, **kw}


def answer(lead="L0001", text="Hi Chloe, yes: 3 black chairs plus one without the basin works.", **kw):
    return {"lead_id": lead, "channel": "alibaba", "kind": "answer", "recipient": "20510815997", "text": text, **kw}


def test_conversation_next():
    t = dt.datetime(2026, 11, 1, 9, 0)
    today = dt.date(2026, 11, 10)
    assert rules.conversation_next([], today) is None
    assert rules.conversation_next([(t, "reply")], today) == "answer"
    assert rules.conversation_next([(t, "reply"), (t, "answer")], today) == "followup1"
    assert rules.conversation_next([(t, "reply"), (t, "answer")], dt.date(2026, 11, 4)) is None
    # Two of ours since their last message: the second follow-up waits 7 days.
    assert rules.conversation_next([(t, "reply"), (t, "answer"), (t, "followup1")], today) == "followup2"
    assert rules.conversation_next([(t, "reply"), (t, "answer"), (t, "followup1")], dt.date(2026, 11, 7)) is None
    assert rules.conversation_next([(t, "answer"), (t, "followup1"), (t, "followup2")], today) is None
    # A new message from them starts the count again.
    assert rules.conversation_next([(t, "answer"), (t, "followup1"), (t, "reply"), (t, "answer")],
                                   today) == "followup1"


def test_alibaba_ids_and_keys():
    assert rules.alibaba_ids("20510815997") == ["20510815997"]
    assert rules.alibaba_ids("https://message.alibaba.com/message/maDetail.htm?imInquiryId=20510815997") == \
        ["20510815997"]
    assert rules.alibaba_ids("20510815997 13954767550") == ["20510815997", "13954767550"]
    assert {"ali:20510815997", "ali:13954767550"} <= rules.lead_keys({"alibaba": "20510815997 13954767550"})
    assert rules.draft_blockers("alibaba", "205", "", "Hi there") == ["国际站回复至少 10 个字符"]
    assert rules.draft_blockers("alibaba", "205", "", "Hi there, yes we can.") == []


def test_sync_creates_the_buyer_and_says_an_answer_is_due(svc):
    [r] = svc.sync_inquiries([conv()])
    assert (r["lead_id"], r["new_messages"], r["last_from"], r["next"]) == ("L0001", 1, "buyer", "answer")
    lead = svc.lead("L0001")
    assert (lead.business, lead.alibaba, lead.channel, lead.source, lead.status) == \
        ("Chloe U", "20510815997", "alibaba", "alibaba", "replied")
    assert [(e.kind, e.at) for e in svc.log_entries(lead)] == [("reply", dt.datetime(2026, 11, 14, 12, 47))]
    assert [(x.code, k) for x, k in svc.due()] == [("L0001", "answer")]


def test_sync_is_idempotent_and_merges_inquiry_numbers(svc):
    svc.sync_inquiries([conv()])
    again = conv(messages=[
        {"at": "2026-11-14 12:47", "from": "buyer", "text": "Hi, can I get 3 black ones  and one without the sink?"},
        {"at": "2026-12-03 23:01", "from": "us", "text": TEMPLATE},
    ])
    [r] = svc.sync_inquiries([again])
    assert (r["new_messages"], r["last_from"]) == (1, "us")
    # The same buyer's other inquiry number (found by email) is the same conversation.
    [r2] = svc.sync_inquiries([conv("13954767550", messages=again["messages"])])
    assert (r2["lead_id"], r2["new_messages"]) == ("L0001", 0)
    lead = svc.lead("L0001")
    assert lead.alibaba == "20510815997 13954767550"
    assert (lead.status, lead.touches, lead.last_contact) == ("contacted", 1, dt.date(2026, 12, 3))
    assert len(svc.leads()) == 1


def test_sync_flags_canned_replies(svc):
    for i, email in enumerate(("a@x.com", "b@x.com", "c@x.com")):
        svc.sync_inquiries([conv(f"1000000000{i}", email=email, business=f"B{i}", messages=[
            {"at": "2026-11-20 10:00", "from": "buyer", "text": f"Price for {i} chairs?"},
            {"at": "2026-11-21 10:00", "from": "us", "text": TEMPLATE},
        ])])
    res = svc.sync_inquiries([conv("10000000000", email="a@x.com", business="B0", messages=[])])
    assert res[0]["our_last_is_template"] is True
    assert res[0]["next"] == "followup1"  # 2026-11-21 + 4 days <= 2026-12-02


def test_sync_reports_bad_items_and_keeps_the_rest(svc):
    res = svc.sync_inquiries([{"business": "x", "messages": []}, conv(messages=[{"at": "yesterday", "from": "buyer",
                                                                                  "text": "hi"}]),
                              conv(colour="red"), conv()])
    assert "inquiry number" in res[0]["error"]
    assert "not a time" in res[1]["error"]
    assert "unknown fields" in res[2]["error"]
    assert res[3]["lead_id"] == "L0001"
    with pytest.raises(Invalid):
        svc.sync_inquiries({"alibaba": "1"})


def test_a_draft_is_blocked_once_the_buyer_writes_again(svc, clock):
    svc.sync_inquiries([conv()])
    [res] = svc.add_drafts([answer()])
    assert res.code == "D0001" and res.warnings == []
    d = svc.draft("D0001")
    assert [m.kind for m in svc.thread(d)] == ["reply"]
    svc.approve_draft("D0001", svc.hash_of(d))
    assert [r["id"] for r in svc.ready()["ready"]] == ["D0001"]

    # The buyer adds a message after the draft was written (clock is 2026-12-02 10:00).
    [r] = svc.sync_inquiries([conv(messages=[{"at": "2026-12-02 11:30", "from": "buyer", "text": "Also, price?"}])])
    assert (r["open_draft"], r["stale_draft"]) == ("D0001", True)
    assert svc.ready()["ready"] == []
    assert svc.ready()["not_ready"] == [{"id": "D0001", "lead_id": "L0001", "reason": "blocked"}]
    assert any("又发来了消息" in b for b in svc.blockers_of(d))
    with pytest.raises(Invalid, match="又发来了消息"):
        svc.approve_draft("D0001", svc.hash_of(d))

    # Rewriting it after reading the new message lifts the block (it needs approving again).
    clock.advance(hours=2)
    svc.edit_draft("D0001", text="Hi Chloe, yes to 3 black plus one without the basin; price is {价格}.")
    assert not any("又发来了消息" in b for b in svc.blockers_of(d))
    assert d.status == "pending"


def test_sending_an_answer_then_syncing_the_page_does_not_duplicate_it(svc, clock):
    svc.sync_inquiries([conv()])
    text = "Hi Chloe,\nyes: 3 black chairs plus one without the basin works."
    svc.add_drafts([answer(text=text)])
    d = svc.draft("D0001")
    svc.approve_draft("D0001", svc.hash_of(d))
    svc.mark_sent("D0001")
    lead = svc.lead("L0001")
    assert (lead.status, lead.touches) == ("contacted", 1)
    # The page shows it a few hours off and with the line break rendered as a space.
    [r] = svc.sync_inquiries([conv(messages=[
        {"at": "2026-11-14 12:47", "from": "buyer", "text": "Hi, can I get 3 black ones and one without the sink?"},
        {"at": "2026-12-02 13:05", "from": "us", "text": text.replace("\n", " ")},
    ])])
    assert r["new_messages"] == 0
    assert [e.kind for e in svc.log_entries(lead)] == ["reply", "answer"]
    clock.advance(days=4)
    assert [(x.code, k) for x, k in svc.due()] == [("L0001", "followup1")]


def test_statuses_set_by_the_user_are_kept(svc):
    svc.sync_inquiries([conv()])
    svc.update_lead("L0001", {"status": "do_not_contact"})
    [r] = svc.sync_inquiries([conv(messages=[{"at": "2026-12-01 09:00", "from": "buyer", "text": "Any news?"}])])
    assert (r["status"], r["next"]) == ("do_not_contact", None)
    assert svc.due() == []


def test_plan_opens_new_and_updated_conversations_only(svc):
    svc.sync_inquiries([conv(messages=[{"at": "2026-12-01 09:00", "from": "buyer", "text": "Hello, price please"}])])
    plan = svc.plan_inquiries([
        {"alibaba": "20510815997", "updated": "2026-11-30"},  # older than what we have
        {"alibaba": "13963674025", "updated": "2026-12-02 14:06"},  # never seen
        {"alibaba": "20510815997", "updated": "2026-12-01 09:00"},  # repeated row
    ])
    assert plan == {"open": [{"alibaba": "13963674025", "why": "new"}], "skip": ["20510815997"]}
    plan = svc.plan_inquiries([{"alibaba": "20510815997", "updated": "2026-12-01"}])
    assert plan["open"] == [{"alibaba": "20510815997", "lead_id": "L0001", "why": "updated"}]  # same day, no time
    plan = svc.plan_inquiries([{"alibaba": "20510815997", "updated": "2026-12-01 09:40"}])
    assert plan["open"][0]["why"] == "updated"


def test_api_shows_the_thread_and_the_inquiry_number(client, svc):
    svc.sync_inquiries([conv()])
    svc.add_drafts([answer()])
    svc.s.commit()
    d = client.get("/api/campaigns/test-camp/drafts").json()[0]
    assert [(m["kind"], m["text"][:6]) for m in d["thread"]] == [("reply", "Hi, ca")]
    lead = client.get("/api/campaigns/test-camp/leads/L0001").json()["lead"]
    assert lead["alibaba"] == "20510815997"


def test_a_dash_for_email_does_not_merge_buyers(svc):
    assert not any(k.startswith("email:") for k in rules.lead_keys({"email": "-"}))
    svc.sync_inquiries([conv("20511001899", email="-", business="Daiana"),
                        conv("13964878953", email="-", business="Andrea")])
    assert [(x.business, x.email) for x in svc.leads()] == [("Daiana", ""), ("Andrea", "")]


def test_a_buyer_who_cannot_be_answered_is_skipped_and_not_opened_again(svc):
    svc.sync_inquiries([conv()])
    svc.add_drafts([answer()])
    [r] = svc.sync_inquiries([conv(cannot_reply="对方账号已自行注销或者因违反平台规则被管控，当前无法回复。")])
    assert (r["status"], r["next"], r["open_draft"]) == ("skipped", None, None)
    lead = svc.lead("L0001")
    assert "国际站：对方账号已自行注销" in lead.notes
    assert svc.draft("D0001").status == "skipped"
    # Synced again: the note is not repeated.
    svc.sync_inquiries([conv(cannot_reply="对方账号已自行注销或者因违反平台规则被管控，当前无法回复。")])
    assert lead.notes.count("国际站：") == 1

    # One that never had a readable message is recorded too, and the plan leaves it alone afterwards.
    [r] = svc.sync_inquiries([{"alibaba": "50000137035931", "business": "", "messages": [],
                               "cannot_reply": "当前无法回复。"}])
    assert (r["lead_id"], r["status"]) == ("L0002", "skipped")
    assert svc.plan_inquiries([{"alibaba": "50000137035931", "updated": "2026-10-14"}])["open"] == []

import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { errMsg } from "../api/client";
import { draftActions, putDraft, refreshCampaign, useDrafts, useOverview } from "../api/queries";
import type { DraftOut } from "../api/types";
import { dirty } from "../lib/dirty";
import { group, type Group } from "../lib/drafts";
import { useCampaign, useCampaignPath, useLimits } from "../lib/hooks";
import { channelLabel } from "../lib/labels";
import { Loading } from "../ui/bits";
import { useConfirm } from "../ui/Confirm";
import { useToast } from "../ui/Toast";
import { draftKey, LetterCard } from "./LetterCard";

const TABS: [Group, string][] = [
  ["pending", "待批准"], ["approved", "今天已批准"], ["sent", "已发送"], ["skipped", "已跳过"],
];
const EMPTY: Record<Group, string> = {
  pending: "没有等你批准的消息。在 Claude Code 里说「找客户」或「今天的私信」，新草稿会出现在这里。",
  approved: "今天还没有批准的消息。",
  sent: "还没有发出过消息。",
  skipped: "没有跳过的草稿。",
};
const toTab = (v: string | null): Group => (TABS.some(([k]) => k === v) ? (v as Group) : "pending");

export function ApprovePage() {
  const c = useCampaign();
  const to = useCampaignPath();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const limits = useLimits();
  const [params, setParams] = useSearchParams();
  const tab = toTab(params.get("tab"));
  const draftsQ = useDrafts(c);
  const ov = useOverview(c).data;

  // Approved on this visit: keep them in the 待批准 list, stamped, until the tab changes.
  const [stay, setStay] = useState<ReadonlySet<string>>(() => new Set());
  // Approved a moment ago: play the stamp animation once.
  const [fresh, setFresh] = useState<ReadonlySet<string>>(() => new Set());
  const [shownTab, setShownTab] = useState(tab);
  if (shownTab !== tab) {
    setShownTab(tab);
    setStay(new Set());
    setFresh(new Set());
  }
  const [bulk, setBulk] = useState(false);
  // The hash each card is showing, so 全部批准 approves exactly what is on screen.
  const shown = useRef(new Map<string, string>());
  const track = useCallback((id: string, hash: string | null) => {
    if (hash) shown.current.set(id, hash);
    else shown.current.delete(id);
  }, []);
  const onApproved = useCallback((id: string) => {
    setStay((s) => new Set(s).add(id));
    setFresh((s) => new Set(s).add(id));
  }, []);
  const toSettings = useCallback(() => navigate(to("settings")), [navigate, to]);

  const all = useMemo(() => draftsQ.data ?? [], [draftsQ.data]);
  const groups = useMemo(() => {
    const g: Record<Group, DraftOut[]> = { pending: [], approved: [], sent: [], skipped: [] };
    all.forEach((d) => g[group(d)].push(d));
    g.sent.sort((a, b) => (b.sent_at ?? "").localeCompare(a.sent_at ?? ""));
    return g;
  }, [all]);
  const list =
    tab === "pending"
      ? all.filter((d) => group(d) === "pending" || (stay.has(d.id) && group(d) === "approved"))
      : groups[tab];
  const sendable = groups.pending.filter((d) => !d.blockers.length);
  const missing = groups.pending.length - sendable.length;
  const senderTodo = (ov?.todos ?? []).some((t) => t.section.startsWith("发件人"));

  async function approveAll() {
    // Each with the version its card is showing right now; cards being edited are left alone.
    const ready = all.filter((d) => group(d) === "pending" && !d.blockers.length);
    const batch = ready
      .filter((d) => !dirty.has(draftKey(c, d.id)))
      .map((d) => ({ d, base: shown.current.get(d.id) ?? d.hash }));
    const editing = ready.length - batch.length;
    if (!batch.length) {
      if (editing) toast("正在修改的消息要先保存或单独批准");
      return;
    }
    const ok = await confirm({
      message: `批准这 ${batch.length} 条消息？`,
      items: batch.map(({ d }) => `${d.business}（${channelLabel(d.channel)}）`),
      note: editing
        ? `批准后 Claude 会按原文发送。正在修改的 ${editing} 条不在里面，改完请单独保存或批准。`
        : "批准后 Claude 会按原文发送。",
      ok: `全部批准（${batch.length}）`,
    });
    if (!ok) return;
    setBulk(true);
    let n = 0;
    for (const { d, base } of batch) {
      try {
        const out = await draftActions.approve(c, d.id, { base_hash: base });
        putDraft(qc, c, out);
        onApproved(d.id);
        n++;
      } catch (e) {
        toast(`${d.business}：${errMsg(e)}`, true);
      }
    }
    toast(`已批准 ${n} 条`);
    setBulk(false);
    await refreshCampaign(qc, c);
  }

  return (
    <>
      <header className="head">
        <div>
          <div className="kicker">Approve · {ov?.today}</div>
          <h1>待批准</h1>
          <p className="sub">每一条都按这里的原文发送。改完记得批准，批准只在今天有效。</p>
        </div>
        <div className="seg" role="tablist" aria-label="草稿">
          {TABS.map(([k, label]) => (
            <button
              key={k}
              type="button"
              role="tab"
              aria-selected={k === tab}
              className={k === tab ? "on" : undefined}
              onClick={() => setParams(k === "pending" ? {} : { tab: k })}
            >
              {label}
              <span className="c">{groups[k].length}</span>
            </button>
          ))}
        </div>
      </header>
      <div className="rules">
        <span>
          私信 {limits.dm_words} 词以内，邮件 {limits.email_words} 词以内，LinkedIn 附言 {limits.linkedin_chars} 字符以内
        </span>
        <span>改过的消息要重新批准</span>
        <span>批准后由 Claude 在你登录的浏览器里一条条发</span>
      </div>
      {tab === "pending" && sendable.length > 1 && (
        <div className="batch">
          <span className="hint">
            {sendable.length} 条信息齐全，可以批准{missing ? `；${missing} 条还缺信息` : ""}
          </span>
          <button type="button" className="btn" disabled={bulk} onClick={approveAll}>
            逐条看过了，全部批准（{sendable.length}）
          </button>
        </div>
      )}
      <section className="letters">
        {draftsQ.isPending ? (
          <Loading />
        ) : list.length ? (
          list.map((d) => (
            <LetterCard
              key={d.id}
              campaign={c}
              d={d}
              today={ov?.today ?? ""}
              limits={limits}
              senderTodo={senderTodo}
              fresh={fresh.has(d.id)}
              onApproved={onApproved}
              track={track}
              toSettings={toSettings}
            />
          ))
        ) : (
          <p className="empty">{EMPTY[tab]}</p>
        )}
      </section>
    </>
  );
}

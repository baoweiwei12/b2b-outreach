import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router";
import { errMsg } from "../api/client";
import { draftActions, putDraft, refreshCampaign, useDrafts, useOverview } from "../api/queries";
import type { DraftOut } from "../api/types";
import { dirty } from "../lib/dirty";
import { draftKey, group, GROUP_LABEL, type Edit, type Group } from "../lib/drafts";
import { cx } from "../lib/format";
import { useCampaign, useCampaignPath, useLimits } from "../lib/hooks";
import { channelLabel, kindLabel } from "../lib/labels";
import { DESKTOP, isTyping, modalOpen, plainKey, useMedia } from "../lib/ui";
import { ChannelTag, DraftStatusIcon, Empty, Loading } from "../ui/bits";
import { useConfirm } from "../ui/Confirm";
import { ChannelIcon } from "../ui/icons";
import { PageHeader, Tabs } from "../ui/PageHeader";
import { useToast } from "../ui/Toast";
import { DraftDetail } from "./DraftDetail";

const TABS: Group[] = ["pending", "approved", "sent", "skipped"];
const EMPTY: Record<Group, [string, string]> = {
  pending: ["没有等你批准的消息", "在 Claude Code 里说「找客户」或「今天的私信」，新草稿会出现在这里。"],
  approved: ["今天还没有批准的消息", "批准只在当天有效。"],
  sent: ["还没有发出过消息", "批准后由 Claude 在你登录的浏览器里一条条发。"],
  skipped: ["没有跳过的草稿", ""],
};
const toTab = (v: string | null): Group => (TABS.includes(v as Group) ? (v as Group) : "pending");
const rowId = (id: string) => `draft-row-${id}`;

function without<T>(o: Record<string, T>, ids: string[]): Record<string, T> {
  const next = { ...o };
  for (const id of ids) delete next[id];
  return next;
}

export function ApprovePage() {
  const c = useCampaign();
  const to = useCampaignPath();
  const navigate = useNavigate();
  const location = useLocation();
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const limits = useLimits();
  const desktop = useMedia(DESKTOP);
  const [params, setParams] = useSearchParams();
  const tab = toTab(params.get("tab"));
  const selParam = params.get("d");
  const draftsQ = useDrafts(c);
  const ov = useOverview(c).data;

  // Approved on this visit: keep them in the 待批准 list, shown approved, until the tab changes.
  const [stay, setStay] = useState<ReadonlySet<string>>(() => new Set());
  // Approved a moment ago: let the check scale in once.
  const [fresh, setFresh] = useState<ReadonlySet<string>>(() => new Set());
  // Where the selection was, so a draft that leaves the list (skipped, restored) hands it to its
  // neighbour rather than jumping back to the top.
  const [lastIdx, setLastIdx] = useState(0);
  const [shownTab, setShownTab] = useState(tab);
  if (shownTab !== tab) {
    setShownTab(tab);
    setStay(new Set());
    setFresh(new Set());
    setLastIdx(0);
  }
  const [bulk, setBulk] = useState(false);

  const all = useMemo(() => draftsQ.data ?? [], [draftsQ.data]);

  // Unsaved edits per draft. They live here (not in the detail view) so they survive moving the
  // selection or switching tabs; a draft that can no longer be edited drops them.
  const [edits, setEdits] = useState<Record<string, Edit>>({});
  if (draftsQ.data) {
    const gone = Object.keys(edits).filter((id) => {
      const d = all.find((x) => x.id === id);
      return !d || group(d) !== "pending";
    });
    if (gone.length) setEdits((e) => without(e, gone));
  }
  const setEdit = useCallback(
    (id: string, e: Edit | null) => setEdits((x) => (e ? { ...x, [id]: e } : id in x ? without(x, [id]) : x)),
    [],
  );
  useEffect(() => {
    const ks = Object.keys(edits).map((id) => draftKey(c, id));
    ks.forEach((k) => dirty.set(k, true));
    return () => ks.forEach((k) => dirty.set(k, false));
  }, [edits, c]);

  const onApproved = useCallback((id: string) => {
    setStay((s) => new Set(s).add(id));
    setFresh((s) => new Set(s).add(id));
  }, []);
  const toSettings = useCallback(() => navigate(to("settings")), [navigate, to]);

  const groups = useMemo(() => {
    const g: Record<Group, DraftOut[]> = { pending: [], approved: [], sent: [], skipped: [] };
    all.forEach((d) => g[group(d)].push(d));
    g.sent.sort((a, b) => (b.sent_at ?? "").localeCompare(a.sent_at ?? ""));
    return g;
  }, [all]);
  const list = useMemo(
    () =>
      tab === "pending"
        ? all.filter((d) => group(d) === "pending" || (stay.has(d.id) && group(d) === "approved"))
        : groups[tab],
    [tab, all, stay, groups],
  );
  const sendable = groups.pending.filter((d) => !d.blockers.length);
  const missing = groups.pending.length - sendable.length;
  const senderTodo = (ov?.todos ?? []).some((t) => t.section.startsWith("发件人"));

  // The selection lives in ?d= (so ⌘K and links can point at a draft). Side by side, the first
  // row is selected when nothing is; on a phone no selection means the list is showing.
  const found = list.findIndex((d) => d.id === selParam);
  const selected = found >= 0 ? list[found] : desktop ? list[Math.min(lastIdx, list.length - 1)] : undefined;
  if (found >= 0 && found !== lastIdx) setLastIdx(found);
  const mobileOpen = !desktop && !!selParam && !!selected;

  const select = useCallback(
    (id: string, push = false) =>
      setParams(
        (p) => {
          const n = new URLSearchParams(p);
          n.set("d", id);
          return n;
        },
        { replace: !push, state: push ? { fromList: true } : undefined },
      ),
    [setParams],
  );
  const closeDetail = useCallback(() => {
    if ((location.state as { fromList?: boolean } | null)?.fromList) navigate(-1);
    else
      setParams(
        (p) => {
          const n = new URLSearchParams(p);
          n.delete("d");
          return n;
        },
        { replace: true },
      );
  }, [location.state, navigate, setParams]);
  const focusRow = useCallback((id: string) => {
    const el = document.getElementById(rowId(id));
    el?.focus({ preventScroll: true });
    el?.scrollIntoView({ block: "nearest" });
  }, []);

  // After a keyboard move, focus follows the selection; after Enter, the editor takes it.
  // When the selected draft leaves the list, its detail (and the focus in it) goes with it: the
  // neighbour's row takes the focus, so J/K and ⌘↵ carry on from there.
  const after = useRef<"row" | "editor" | null>(null);
  const shown = useRef(false);
  useEffect(() => {
    if (!selected) return;
    const what = after.current;
    after.current = null;
    const lost = shown.current && document.activeElement === document.body;
    shown.current = true;
    if (what === "row" || lost) focusRow(selected.id);
    else if (what === "editor") document.getElementById("draft-body")?.focus();
    else document.getElementById(rowId(selected.id))?.scrollIntoView({ block: "nearest" });
  }, [selected?.id, focusRow]);
  // Side by side, keep ?d= on the row that is actually selected.
  useEffect(() => {
    if (desktop && selParam && selected && selected.id !== selParam) select(selected.id);
  }, [desktop, selParam, selected, select]);

  // J/K or ↑/↓ move the selection, Enter opens the editor (not while typing or in a dialog).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || modalOpen() || !plainKey(e) || e.shiftKey || isTyping(e.target)) return;
      const inDetail = e.target instanceof Element && !!e.target.closest(".detail");
      const k = e.key;
      const step = k === "j" || k === "J" || k === "ArrowDown" ? 1 : k === "k" || k === "K" || k === "ArrowUp" ? -1 : 0;
      if (step && !(inDetail && k.startsWith("Arrow"))) {
        // On a phone the list has no visible selection; moving only makes sense inside a detail.
        if (!list.length || (!desktop && !mobileOpen)) return;
        // Count from the URL, not this render: a quick J then K lands before React re-renders.
        const cur = new URLSearchParams(window.location.search).get("d");
        let i = list.findIndex((d) => d.id === cur);
        if (i < 0 && selected) i = list.findIndex((d) => d.id === selected.id);
        const next = list[Math.min(list.length - 1, Math.max(0, i + step))];
        if (!next) return;
        e.preventDefault();
        after.current = "row";
        if (next.id === selected?.id) focusRow(next.id);
        else select(next.id);
      } else if (k === "Enter" && selected && desktop && !inDetail) {
        const t = e.target instanceof Element ? e.target : null;
        if (t && t !== document.body && !t.closest(".dlist")) return;
        e.preventDefault();
        document.getElementById("draft-body")?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [list, selected, desktop, mobileOpen, select, focusRow]);

  // The full-screen detail on a phone: keep the page behind it still.
  useEffect(() => {
    if (!mobileOpen) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prev;
    };
  }, [mobileOpen]);

  async function approveAll() {
    // Each with the version the list is showing right now; drafts being edited are left alone.
    const ready = all.filter((d) => group(d) === "pending" && !d.blockers.length);
    const batch = ready.filter((d) => !edits[d.id]).map((d) => ({ d, base: d.hash }));
    const editing = ready.length - batch.length;
    if (!batch.length) {
      if (editing) toast("正在修改的消息要先保存或单独批准");
      return;
    }
    const ok = await confirm({
      message: `批准这 ${batch.length} 条消息？`,
      items: batch.map(({ d }) => (
        <>
          <ChannelIcon c={d.channel} size={14} />
          <span>{d.business}</span>
          <span className="faint">
            {channelLabel(d.channel)} · {d.id}
          </span>
        </>
      )),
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

  const detail = selected ? (
    <DraftDetail
      key={selected.id}
      campaign={c}
      d={selected}
      edit={edits[selected.id]}
      setEdit={setEdit}
      today={ov?.today ?? ""}
      limits={limits}
      senderTodo={senderTodo}
      fresh={fresh.has(selected.id)}
      onApproved={onApproved}
      toSettings={toSettings}
      desktop={desktop}
      onBack={closeDetail}
      focusRow={focusRow}
    />
  ) : null;

  return (
    <>
      <PageHeader
        title="待批准"
        count={groups.pending.length}
        tabs={
          <Tabs
            label="草稿"
            value={tab}
            onChange={(k) => setParams(k === "pending" ? {} : { tab: k })}
            items={TABS.map((k) => ({ key: k, label: GROUP_LABEL[k], n: groups[k].length }))}
          />
        }
        actions={
          tab === "pending" &&
          sendable.length > 1 && (
            <button type="button" className="btn btn-sm" disabled={bulk} onClick={approveAll}>
              全部批准（{sendable.length}）
            </button>
          )
        }
      />
      <div className="split">
        <section className="pane-list" aria-label="草稿列表">
          {tab === "pending" && groups.pending.length > 0 && (
            <p className="list-caption">
              {sendable.length} 条信息齐全{missing ? ` · ${missing} 条还缺信息` : ""} · 批准只在今天有效
            </p>
          )}
          {draftsQ.isPending ? (
            <Loading />
          ) : list.length ? (
            <ul className="dlist" aria-label={GROUP_LABEL[tab]}>
              {list.map((d) => {
                const on = d.id === selected?.id;
                return (
                  <li key={d.id}>
                    <button
                      id={rowId(d.id)}
                      type="button"
                      className={cx("drow", on && "on")}
                      aria-current={on ? "true" : undefined}
                      tabIndex={on || (!selected && d === list[0]) ? 0 : -1}
                      onClick={() => (desktop ? select(d.id) : select(d.id, true))}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" && plainKey(e) && desktop) {
                          e.preventDefault();
                          if (on) document.getElementById("draft-body")?.focus();
                          else {
                            after.current = "editor";
                            select(d.id);
                          }
                        }
                      }}
                    >
                      <span className="drow-top">
                        <DraftStatusIcon d={d} pop={fresh.has(d.id)} />
                        <span className="biz ellipsis">{d.business}</span>
                        {edits[d.id] && <span className="edited">未保存</span>}
                        <span className="mono faint">{d.id}</span>
                      </span>
                      <span className="drow-sub">
                        <ChannelTag c={d.channel} short />
                        <span className="kind">{kindLabel(d.kind)}</span>
                        <span className="excerpt ellipsis">{(edits[d.id]?.text ?? d.text).replace(/\s+/g, " ")}</span>
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          ) : (
            <Empty title={EMPTY[tab][0]}>{EMPTY[tab][1]}</Empty>
          )}
        </section>
        {desktop && <section className="pane-detail">{detail ?? <Empty title="选一条消息" />}</section>}
      </div>
      {mobileOpen && <div className="m-detail">{detail}</div>}
    </>
  );
}

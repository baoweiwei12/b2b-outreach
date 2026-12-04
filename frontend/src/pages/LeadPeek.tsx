import { useQueryClient } from "@tanstack/react-query";
import { Fragment, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router";
import { errMsg } from "../api/client";
import { keys, patchLead, refreshCampaign, useLead, useOverview } from "../api/queries";
import type { LeadDetail } from "../api/types";
import { useDirtyFlag } from "../lib/dirty";
import { group } from "../lib/drafts";
import { cx, fmt } from "../lib/format";
import { useCampaignPath, useClosedStatuses, useStatusLabels } from "../lib/hooks";
import { channelLabel, kindLabel, ST_ORDER } from "../lib/labels";
import { DRAFT_LABEL, draftKind } from "../lib/status";
import { modalOpen, MOD } from "../lib/ui";
import { ChannelTag, DraftStatusIcon, ExtLink, LeadStatusIcon, Loading } from "../ui/bits";
import { ArrowInIcon, ArrowOutIcon, CloseIcon } from "../ui/icons";
import { useConfirm } from "../ui/Confirm";
import { useToast } from "../ui/Toast";

/**
 * The lead detail as a peek panel on the right (full screen on a phone), opened by ?lead=L0001 so
 * it can be linked to. The list beside it stays usable.
 */
export function LeadPeek({
  campaign,
  code,
  onClose,
  takeFocus,
}: {
  campaign: string;
  code: string;
  onClose: () => void;
  /** Opened by click or Enter (focus moves in); not when J/K walks the list. */
  takeFocus: boolean;
}) {
  const q = useLead(campaign, code);
  const closeBtn = useRef<HTMLButtonElement>(null);
  const inside = useRef(false);

  useEffect(() => {
    const before = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    if (takeFocus) closeBtn.current?.focus();
    return () => {
      // Give the focus back only if it was in here (not when J/K moved on to another row).
      if (inside.current && before?.isConnected) before.focus();
    };
  }, []);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      // Escape inside a dialog belongs to the dialog; in the search box it clears the search.
      if (e.key !== "Escape" || e.defaultPrevented || modalOpen()) return;
      if (e.target instanceof HTMLElement && e.target.closest(".search")) return;
      onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <aside
      className="peek"
      role="dialog"
      aria-modal="false"
      aria-label={q.data?.lead.business ?? code}
      onFocus={() => (inside.current = true)}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) inside.current = false;
      }}
    >
      <div className="peek-head">
        <span className="mono subtle">{code}</span>
        <span className="grow" />
        <button ref={closeBtn} type="button" className="btn btn-ghost btn-icon" onClick={onClose} aria-label="关闭">
          <CloseIcon />
        </button>
      </div>
      <div className="peek-body">
        {q.data ? (
          <LeadBody campaign={campaign} detail={q.data} />
        ) : q.isError ? (
          <p className="empty">{errMsg(q.error)}</p>
        ) : (
          <Loading />
        )}
      </div>
    </aside>
  );
}

function LeadBody({ campaign, detail }: { campaign: string; detail: LeadDetail }) {
  const { lead, log, drafts } = detail;
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
  const to = useCampaignPath();
  const labels = useStatusLabels();
  const closed = useClosedStatuses();
  const today = useOverview(campaign).data?.today ?? "";
  const [savingStatus, setSavingStatus] = useState<string | null>(null);
  const [notes, setNotes] = useState(lead.notes);
  const [baseNotes, setBaseNotes] = useState(lead.notes);
  const [savingNotes, setSavingNotes] = useState(false);
  const notesDirty = notes !== baseNotes;
  if (lead.notes !== baseNotes && !notesDirty) {
    setBaseNotes(lead.notes);
    setNotes(lead.notes);
  }
  useDirtyFlag(`notes:${campaign}:${lead.id}`, notesDirty);

  const after = (out: LeadDetail) => {
    qc.setQueryData(keys.lead(campaign, lead.id), out);
    void refreshCampaign(qc, campaign);
  };

  async function changeStatus(v: string) {
    const label = labels[v] ?? v;
    if (closed.includes(v)) {
      const ok = await confirm({
        message: `把 ${lead.business} 标成「${label}」？`,
        note: "之后不会再联系这家店，没发的草稿会跳过。",
        ok: `标成「${label}」`,
        focusCancel: true,
        danger: true,
      });
      if (!ok) return;
    }
    setSavingStatus(v);
    try {
      after(await patchLead(campaign, lead.id, { status: v }));
      toast(`状态改成：${label}`);
    } catch (e) {
      toast(errMsg(e), true);
    } finally {
      setSavingStatus(null);
    }
  }

  async function saveNotes() {
    if (savingNotes || !notesDirty) return;
    setSavingNotes(true);
    const sent = notes;
    try {
      const out = await patchLead(campaign, lead.id, { notes: sent });
      // The server tidies whitespace; show what it stored (unless the user kept typing).
      setBaseNotes(out.lead.notes);
      setNotes((cur) => (cur === sent ? out.lead.notes : cur));
      after(out);
      toast("备注已保存");
    } catch (e) {
      toast(errMsg(e), true);
    } finally {
      setSavingNotes(false);
    }
  }
  const saveRef = useRef(saveNotes);
  useLayoutEffect(() => {
    saveRef.current = saveNotes;
  });

  const field = (label: string, v: string, kind?: string): ReactNode =>
    v ? (
      <Fragment key={label}>
        <dt>{label}</dt>
        <dd>{kind ? <ExtLink v={v} kind={kind} /> : v}</dd>
      </Fragment>
    ) : null;
  const statuses = ST_ORDER.includes(lead.status) ? ST_ORDER : [...ST_ORDER, lead.status];
  const shown = savingStatus ?? lead.status;

  return (
    <>
      <h2 className="peek-title">{lead.business}</h2>
      <p className="subtle peek-where">
        {[lead.city, lead.region, lead.country].filter(Boolean).join(", ")}
        {lead.category ? ` · ${lead.category}` : ""}
      </p>

      <label className="status-select">
        <LeadStatusIcon s={shown} labels={labels} />
        <select
          className="input"
          value={shown}
          disabled={savingStatus !== null}
          aria-label="状态"
          onChange={(e) => void changeStatus(e.target.value)}
        >
          {statuses.map((s) => (
            <option key={s} value={s}>
              {labels[s] ?? s}
            </option>
          ))}
        </select>
      </label>
      <p className="hint">标成「不感兴趣」或「勿再联系」以后，这家店不会再收到任何消息，没发的草稿会自动跳过。</p>

      <dl className="props">
        {field("官网", lead.website, "web")}
        {field("邮箱", lead.email)}
        {field("电话", lead.phone)}
        {field("Instagram", lead.instagram, "instagram")}
        {field("Facebook", lead.facebook, "web")}
        {field("LinkedIn", lead.linkedin, "web")}
        {field("YouTube", lead.youtube, "web")}
        {field("国际站询价单号", lead.alibaba, "alibaba")}
        {field("联系人", lead.contact_name)}
        {field("适合的产品", lead.product_fit)}
        {field("开头细节", lead.hook)}
        {field("来源", lead.source)}
        {field("加入日期", lead.added)}
        {field("首次联系", lead.first_contact)}
        {field("最近联系", lead.last_contact)}
        <dt>联系次数</dt>
        <dd className="mono">{lead.touches || "0"}</dd>
      </dl>

      <section className="sect">
        <h3 className="eyebrow">备注</h3>
        <textarea
          className="input notes"
          value={notes}
          aria-label="备注"
          rows={3}
          onChange={(e) => setNotes(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
              e.preventDefault();
              void saveRef.current();
            }
          }}
        />
        <div className="row">
          <button type="button" className="btn btn-sm" disabled={savingNotes || !notesDirty} onClick={() => void saveNotes()}>
            保存备注
          </button>
          <span className={cx("save-state", notesDirty && "dirty")}>
            {notesDirty ? `有未保存的修改 · ${MOD}↵ 保存` : ""}
          </span>
        </div>
      </section>

      <section className="sect">
        <h3 className="eyebrow">往来记录</h3>
        {log.length ? (
          <ol className="feed">
            {[...log].reverse().map((g, i) => {
              const inbound = g.kind === "reply";
              return (
                <li key={i} className={cx("feed-item", inbound && "in")}>
                  <span className="feed-ico">{inbound ? <ArrowInIcon size={14} /> : <ArrowOutIcon size={14} />}</span>
                  <div className="feed-main">
                    <div className="feed-line">
                      <b>{inbound ? "对方回复" : `发出 · ${kindLabel(g.kind)}`}</b>
                      <ChannelTag c={g.channel} />
                      <span className="when mono">{fmt(g.at, today)}</span>
                    </div>
                    <p className="feed-text">{g.text}</p>
                  </div>
                </li>
              );
            })}
          </ol>
        ) : (
          <p className="hint">还没有联系过。</p>
        )}
      </section>

      {drafts.length > 0 && (
        <section className="sect">
          <h3 className="eyebrow">草稿</h3>
          <ul className="mini-drafts">
            {drafts.map((d) => {
              const g = group(d);
              return (
                <li key={d.id}>
                  <Link to={to(`approve?${g === "pending" ? "" : `tab=${g}&`}d=${encodeURIComponent(d.id)}`)}>
                    <span className="mini-top">
                      <DraftStatusIcon d={d} />
                      <span>{DRAFT_LABEL[draftKind(d)]}</span>
                      <span className="faint">
                        {channelLabel(d.channel)} · {kindLabel(d.kind)}
                      </span>
                      <span className="mono faint">{d.id}</span>
                    </span>
                    <span className="mini-text">{d.text}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </>
  );
}

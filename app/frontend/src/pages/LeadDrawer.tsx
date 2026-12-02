import { useQueryClient } from "@tanstack/react-query";
import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { errMsg } from "../api/client";
import { keys, patchLead, refreshCampaign, useLead, useOverview } from "../api/queries";
import type { LeadDetail } from "../api/types";
import { useDirtyFlag } from "../lib/dirty";
import { GROUP_LABEL, group } from "../lib/drafts";
import { cx, fmt } from "../lib/format";
import { useClosedStatuses, useStatusLabels } from "../lib/hooks";
import { kindLabel, ST_ORDER } from "../lib/labels";
import { Chip, ExtLink, Loading } from "../ui/bits";
import { useConfirm } from "../ui/Confirm";
import { useToast } from "../ui/Toast";

/** The lead drawer, opened by ?lead=L0001 on the leads page (so it can be linked to). */
export function LeadDrawer({ campaign, code, onClose }: { campaign: string; code: string; onClose: () => void }) {
  const q = useLead(campaign, code);
  const closeBtn = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const before = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    closeBtn.current?.focus();
    return () => {
      before?.focus();
    };
  }, []);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      // Escape inside the confirm dialog belongs to the dialog.
      if (e.key === "Escape" && !document.querySelector("dialog[open]")) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return createPortal(
    <>
      <div className="scrim" onClick={onClose} />
      <aside className="drawer" role="dialog" aria-modal="true" aria-label={q.data?.lead.business ?? code}>
        <button ref={closeBtn} type="button" className="btn ghost x" onClick={onClose} aria-label="关闭">
          关闭
        </button>
        {q.data ? (
          <LeadBody campaign={campaign} detail={q.data} />
        ) : q.isError ? (
          <p className="empty" style={{ paddingTop: 40 }}>
            {errMsg(q.error)}
          </p>
        ) : (
          <Loading />
        )}
      </aside>
    </>,
    document.body,
  );
}

function LeadBody({ campaign, detail }: { campaign: string; detail: LeadDetail }) {
  const { lead, log, drafts } = detail;
  const qc = useQueryClient();
  const toast = useToast();
  const confirm = useConfirm();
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

  const field = (label: string, v: string, kind?: string): ReactNode =>
    v ? (
      <Fragment key={label}>
        <dt>{label}</dt>
        <dd>{kind ? <ExtLink v={v} kind={kind} /> : v}</dd>
      </Fragment>
    ) : null;

  return (
    <>
      <div className="kicker">
        {lead.id} · {lead.category}
      </div>
      <h2>{lead.business}</h2>
      <div className="hint">{[lead.city, lead.region, lead.country].filter(Boolean).join(", ")}</div>
      <dl className="fields">
        {field("官网", lead.website, "web")}
        {field("邮箱", lead.email)}
        {field("电话", lead.phone)}
        {field("Instagram", lead.instagram, "instagram")}
        {field("Facebook", lead.facebook, "web")}
        {field("LinkedIn", lead.linkedin, "web")}
        {field("YouTube", lead.youtube, "web")}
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

      <div className="sect">
        <h3>状态</h3>
        <select
          value={savingStatus ?? lead.status}
          disabled={savingStatus !== null}
          aria-label="状态"
          onChange={(e) => void changeStatus(e.target.value)}
        >
          {ST_ORDER.map((s) => (
            <option key={s} value={s}>
              {labels[s] ?? s}
            </option>
          ))}
        </select>
        <p className="hint">标成「不感兴趣」或「勿再联系」以后，这家店不会再收到任何消息，没发的草稿会自动跳过。</p>
      </div>

      <div className="sect">
        <h3>备注</h3>
        <textarea value={notes} aria-label="备注" onChange={(e) => setNotes(e.target.value)} />
        <div className="row">
          <button type="button" className="btn" disabled={savingNotes} onClick={saveNotes}>
            保存备注
          </button>
          <span className={cx("save-state", notesDirty && "dirty")}>{notesDirty ? "有未保存的修改" : ""}</span>
        </div>
      </div>

      <div className="sect">
        <h3>往来记录</h3>
        {log.length ? (
          [...log].reverse().map((g, i) => (
            <div key={i} className={cx("msg", g.kind === "reply" && "reply")}>
              <div className="meta">
                <Chip c={g.channel} />
                <span>{kindLabel(g.kind)}</span>
                <span className="mono">{fmt(g.at, today)}</span>
              </div>
              <p>{g.text}</p>
            </div>
          ))
        ) : (
          <p className="empty">还没有联系过。</p>
        )}
      </div>

      {drafts.length > 0 && (
        <div className="sect">
          <h3>草稿</h3>
          {drafts.map((d) => (
            <div key={d.id} className="msg">
              <div className="meta">
                <Chip c={d.channel} />
                <span>{kindLabel(d.kind)}</span>
                <span>{GROUP_LABEL[group(d)]}</span>
                <span className="mono">{d.id}</span>
              </div>
              <p>{d.text.length > 240 ? d.text.slice(0, 240) + "…" : d.text}</p>
            </div>
          ))}
        </div>
      )}
    </>
  );
}

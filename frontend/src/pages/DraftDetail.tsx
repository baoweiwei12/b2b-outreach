import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { errMsg, isConflict } from "../api/client";
import { draftActions, fetchDrafts, keys, putDraft, refreshCampaign } from "../api/queries";
import type { DraftOut, Limits } from "../api/types";
import { group, liveBlockers, measure, type Edit } from "../lib/drafts";
import { cx, fmt, hm } from "../lib/format";
import { useCampaignPath } from "../lib/hooks";
import { kindLabel } from "../lib/labels";
import { DRAFT_LABEL, draftKind } from "../lib/status";
import { modalOpen, MOD } from "../lib/ui";
import { ChannelTag, DraftStatusIcon, ExtLink } from "../ui/bits";
import { ChevronIcon, ErrorIcon, StatusGlyph } from "../ui/icons";
import { useToast } from "../ui/Toast";

type Act = "approve" | "save" | "unapprove" | "skip" | "restore";

type Props = {
  campaign: string;
  d: DraftOut;
  /** Unsaved edits of this draft (kept by the page, so they survive moving the selection). */
  edit: Edit | undefined;
  setEdit: (id: string, e: Edit | null) => void;
  today: string;
  limits: Limits;
  /** The 发件人 section of campaign.md is still 待补充 (offer a link to settings). */
  senderTodo: boolean;
  /** Approved a moment ago: let the check scale in. */
  fresh: boolean;
  onApproved: (id: string) => void;
  toSettings: () => void;
  /** List and detail side by side (the list keeps ⌘↵ and Esc goes back to it). */
  desktop: boolean;
  onBack: () => void;
  /** Focus the list row of this draft (Esc from the editor). */
  focusRow: (id: string) => void;
};

/** The alibaba.com product pages the inquiry snippet adds to a card, as links (to check the price tiers).
 * Other addresses in a buyer's text stay plain text: they come from strangers. */
const PRODUCT_URL = /(https:\/\/www\.alibaba\.com\/product-detail\/_\d+\.html)/;

function productLinks(text: string) {
  return text.split(PRODUCT_URL).map((part, i) =>
    i % 2 ? (
      <a key={i} className="ext" href={part} target="_blank" rel="noopener noreferrer">
        商品页面<span aria-hidden="true"> ↗</span>
      </a>
    ) : (
      part
    ),
  );
}

function fit(t: HTMLTextAreaElement | null) {
  if (!t) return;
  t.style.height = "auto";
  t.style.height = t.scrollHeight + 2 + "px";
}

export function DraftDetail({
  campaign, d, edit, setEdit, today, limits, senderTodo, fresh, onApproved, toSettings, desktop, onBack, focusRow,
}: Props) {
  const qc = useQueryClient();
  const toast = useToast();
  const to = useCampaignPath();
  const [skipping, setSkipping] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const root = useRef<HTMLElement>(null);
  const ta = useRef<HTMLTextAreaElement>(null);
  const back = useRef<HTMLButtonElement>(null);

  const g = group(d);
  const editable = g === "pending";
  // `base` is the server version this view was drawn from; its hash goes back to the server as
  // base_hash, so an approval only ever covers the text the user was looking at. Without edits the
  // view simply follows the server; with edits it keeps them (and a save then gets a 409).
  const base = edit?.base ?? { hash: d.hash, text: d.text, subject: d.subject };
  const text = edit?.text ?? d.text;
  const subject = edit?.subject ?? d.subject;
  const changed = edit !== undefined;
  const update = (t: string, s: string) =>
    setEdit(d.id, t === base.text && s === base.subject ? null : { base, text: t, subject: s });

  const m = measure(d.channel, text, limits);
  const blockers = changed ? liveBlockers(d.channel, subject, text, d.recipient, limits) : d.blockers;
  const kind = draftKind(d, editable ? blockers : d.blockers);
  const stale = d.status === "approved" && d.state !== "ok";
  const staleMsg =
    d.state === "expired"
      ? `这条是 ${(d.approved_at ?? "").slice(0, 10)} 批准的，批准只在当天有效，请再批准一次。`
      : d.state === "changed"
        ? "批准以后内容被改过，需要重新批准。"
        : d.state === "blocked"
          ? "批准以后发现还缺信息，不能发送。"
          : "";
  const canApprove = editable && !busy && blockers.length === 0;

  async function act(k: Act) {
    if (busy) return;
    setBusy(true);
    try {
      let out: DraftOut;
      switch (k) {
        case "approve":
          out = await draftActions.approve(
            campaign, d.id, changed ? { base_hash: base.hash, text, subject } : { base_hash: base.hash },
          );
          break;
        case "save":
          out = await draftActions.save(campaign, d.id, { base_hash: base.hash, text, subject });
          break;
        case "unapprove":
          out = await draftActions.unapprove(campaign, d.id);
          break;
        case "skip":
          out = await draftActions.skip(campaign, d.id, reason);
          break;
        case "restore":
          out = await draftActions.restore(campaign, d.id);
          break;
      }
      setEdit(d.id, null);
      putDraft(qc, campaign, out);
      if (k === "approve") {
        onApproved(d.id);
        toast(`已批准：${d.business}`);
      } else if (k === "save") toast("已保存");
      else if (k === "unapprove") toast("已撤销批准");
      else if (k === "skip") {
        setSkipping(false);
        toast(`已跳过：${d.business}`);
      } else toast("已恢复成待批准");
    } catch (e) {
      toast(errMsg(e), true);
      if (isConflict(e)) {
        // Changed since it was shown: drop the local edits and show what the server has now.
        const list = await qc.fetchQuery({ queryKey: keys.drafts(campaign), queryFn: () => fetchDrafts(campaign), staleTime: 0 });
        if (list.some((x) => x.id === d.id)) setEdit(d.id, null);
      }
      // Anything else (e.g. still missing info): keep the edits as they are.
    } finally {
      setBusy(false);
      void refreshCampaign(qc, campaign);
    }
  }

  // ⌘↵ / Ctrl+↵ approves this draft: from inside the detail, or (side by side) from the list.
  const approveKey = useRef(() => {});
  useLayoutEffect(() => {
    approveKey.current = () => {
      if (!editable || busy) return;
      if (blockers.length) {
        toast(`还不能批准：${blockers.join("；")}`, true);
        return;
      }
      void act("approve");
    };
  });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Enter" || !(e.metaKey || e.ctrlKey) || e.altKey || e.shiftKey || e.isComposing) return;
      if (modalOpen()) return;
      const a = document.activeElement;
      const inDetail = !!a && !!root.current?.contains(a);
      const inList = desktop && !!a?.closest(".dlist");
      if (!inDetail && !inList) return;
      if (a instanceof HTMLElement && a.dataset.skipReason !== undefined) return;
      e.preventDefault();
      approveKey.current();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [desktop]);

  // Opened full screen on a phone: start on the back button.
  useEffect(() => {
    if (!desktop) back.current?.focus();
  }, [desktop]);

  useLayoutEffect(() => {
    fit(ta.current);
  }, [text]);
  useEffect(() => {
    const onResize = () => fit(ta.current);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  let actions;
  if (g === "sent")
    actions = (
      <div className="state-line">
        <StatusGlyph glyph="check" tone="success" size={16} />
        <span>已发送 · {fmt(d.sent_at, today)}</span>
      </div>
    );
  else if (g === "skipped")
    actions = (
      <>
        <div className="state-line">
          <StatusGlyph glyph="slash" tone="gray" size={16} />
          <span>已跳过</span>
        </div>
        <button type="button" className="btn" disabled={busy} onClick={() => act("restore")}>
          恢复成待批准
        </button>
      </>
    );
  else if (g === "approved")
    actions = (
      <>
        <div className="state-line approved">
          <StatusGlyph glyph="check" tone="accent" size={16} pop={fresh} />
          <span>
            已批准 · {hm(d.approved_at)} · 等 Claude 发送
          </span>
        </div>
        <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => act("unapprove")}>
          撤销批准
        </button>
      </>
    );
  else
    actions = (
      <>
        <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => setSkipping(true)}>
          跳过
        </button>
        <span className="grow" />
        {changed && (
          <button type="button" className="btn" disabled={busy} onClick={() => act("save")}>
            保存修改
          </button>
        )}
        <button
          type="button"
          className="btn btn-primary"
          disabled={!canApprove}
          title={blockers.length ? blockers.join("；") : `${MOD}+Enter`}
          onClick={() => act("approve")}
        >
          {changed ? "保存并批准" : "批准"}
          <kbd aria-hidden="true">{MOD}↵</kbd>
        </button>
      </>
    );

  return (
    <article
      ref={root}
      className={cx("detail", `k-${kind}`)}
      aria-label={`${d.business} · ${kindLabel(d.kind)}`}
      onKeyDown={(e) => {
        if (e.key !== "Escape" || e.defaultPrevented || modalOpen()) return;
        e.preventDefault();
        if (desktop) focusRow(d.id);
        else onBack();
      }}
    >
      {!desktop && (
        <div className="detail-top">
          <button ref={back} type="button" className="btn btn-ghost back" onClick={onBack}>
            <ChevronIcon dir="left" />
            待批准
          </button>
          <span className="mono faint">{d.id}</span>
        </div>
      )}
      <div className="detail-inner">
        <header className="detail-head">
          <div className="detail-state">
            <DraftStatusIcon d={d} kind={kind} pop={fresh} />
            <span>{DRAFT_LABEL[kind]}</span>
            <span className="faint">·</span>
            <span className="mono subtle">{d.id}</span>
          </div>
          <h2>{d.business}</h2>
          <div className="detail-meta">
            <ChannelTag c={d.channel} />
            <span className="tag">{kindLabel(d.kind)}</span>
            {d.city && <span className="tag">{d.city}</span>}
            <Link className="tag lead-link" to={to(`leads?lead=${encodeURIComponent(d.lead_id)}`)}>
              <span className="mono">{d.lead_id}</span> 客户详情
            </Link>
          </div>
        </header>

        <dl className="props">
          <dt>发给</dt>
          <dd className="to">
            <ExtLink v={d.recipient} kind={d.channel} />
            {!d.recipient && <span className="faint">没有收件人</span>}
          </dd>
          {d.hook && g !== "sent" && (
            <>
              <dt>开头用的细节</dt>
              <dd className="hook">{d.hook}</dd>
            </>
          )}
        </dl>

        {d.thread.length > 0 && (
          <section className="thread" aria-label="最近的对话">
            <h3 className="eyebrow">最近的对话</h3>
            <ol>
              {d.thread.map((msg, i) => (
                <li key={`${msg.at}-${i}`} className={cx("msg", msg.kind === "reply" ? "them" : "us")}>
                  <div className="msg-meta">
                    <span>{msg.kind === "reply" ? "对方" : `我们 · ${kindLabel(msg.kind)}`}</span>
                    <span className="mono faint">{fmt(msg.at, today)}</span>
                  </div>
                  <p>{productLinks(msg.text)}</p>
                </li>
              ))}
            </ol>
            {d.thread[d.thread.length - 1]?.kind === "reply" && <p className="hint">下面这条回复的是对方最后这条消息。</p>}
          </section>
        )}

        <div className={cx("compose", !editable && "readonly", m.over && "over")}>
          {d.channel === "email" && (
            <label className="compose-subject">
              <span>主题</span>
              <input
                value={subject}
                readOnly={!editable || busy}
                aria-label="邮件主题"
                onChange={(e) => update(text, e.target.value)}
              />
            </label>
          )}
          <textarea
            ref={ta}
            id="draft-body"
            className="compose-body"
            rows={4}
            value={text}
            readOnly={!editable || busy}
            aria-label="消息正文"
            spellCheck
            onChange={(e) => update(e.target.value, subject)}
          />
          <div className="compose-foot">
            <span className={cx("count mono", m.over && "over")}>
              {m.n} / {m.limit} {m.unit}
            </span>
            {changed && <span className="edited">已修改，未保存</span>}
            {editable && <span className="hint">每一条都按这里的原文发送</span>}
          </div>
        </div>

        {changed && d.hash !== base.hash && (
          <p className="notice">
            <ErrorIcon size={14} className="tone-warn" />
            这条在你修改时被改过了。保存或批准时会提示冲突，并换成最新的内容。
          </p>
        )}
        {stale && staleMsg && (
          <p className="notice">
            <ErrorIcon size={14} className="tone-warn" />
            {staleMsg}
          </p>
        )}
        {(editable || stale) && blockers.length > 0 && (
          <ul className="blockers" aria-label="还不能批准的原因">
            {blockers.map((b) => (
              <li key={b}>
                <ErrorIcon size={14} className="tone-warn" />
                {b}
              </li>
            ))}
            {senderTodo && blockers.some((b) => b.includes("占位符")) && (
              <li>
                <button type="button" className="btn btn-sm fix" onClick={toSettings}>
                  去设置里填发件人
                </button>
              </li>
            )}
          </ul>
        )}
        {g === "skipped" && d.note ? (
          <p className="note">跳过原因：{d.note}</p>
        ) : g === "sent" && d.note ? (
          <p className="note">{d.note}</p>
        ) : null}

        <footer className="detail-actions">{actions}</footer>
        {skipping && editable && (
          <div className="skipbox">
            <input
              autoFocus
              className="input"
              data-skip-reason
              value={reason}
              placeholder="跳过的原因（可不填），比如：不是目标客户"
              aria-label="跳过原因"
              onChange={(e) => setReason(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.nativeEvent.isComposing && !e.metaKey && !e.ctrlKey) {
                  e.preventDefault();
                  void act("skip");
                } else if (e.key === "Escape") {
                  e.preventDefault();
                  setSkipping(false);
                }
              }}
            />
            <button type="button" className="btn" disabled={busy} onClick={() => act("skip")}>
              确认跳过
            </button>
            <button type="button" className="btn btn-ghost" onClick={() => setSkipping(false)}>
              取消
            </button>
          </div>
        )}
      </div>
    </article>
  );
}

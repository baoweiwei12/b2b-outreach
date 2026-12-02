import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { errMsg, isConflict } from "../api/client";
import { draftActions, fetchDrafts, keys, putDraft, refreshCampaign } from "../api/queries";
import type { DraftOut, Limits } from "../api/types";
import { useDirtyFlag } from "../lib/dirty";
import { group, liveBlockers, measure } from "../lib/drafts";
import { cx, fmt } from "../lib/format";
import { kindLabel } from "../lib/labels";
import { Chip, ExtLink } from "../ui/bits";
import { useToast } from "../ui/Toast";

export const draftKey = (campaign: string, id: string) => `draft:${campaign}:${id}`;

type Shown = Pick<DraftOut, "hash" | "text" | "subject">;
type Act = "approve" | "save" | "unapprove" | "skip" | "restore";

type Props = {
  campaign: string;
  d: DraftOut;
  today: string;
  limits: Limits;
  /** The 发件人 section of campaign.md is still 待补充 (offer a link to settings). */
  senderTodo: boolean;
  /** Approved a moment ago: play the stamp animation. */
  fresh: boolean;
  onApproved: (id: string) => void;
  /** Tell the page which version (hash) this card is showing, for 全部批准. */
  track: (id: string, hash: string | null) => void;
  toSettings: () => void;
};

function fit(t: HTMLTextAreaElement | null) {
  if (!t) return;
  t.style.height = "auto";
  t.style.height = t.scrollHeight + 2 + "px";
}

export function LetterCard({ campaign, d, today, limits, senderTodo, fresh, onApproved, track, toSettings }: Props) {
  const qc = useQueryClient();
  const toast = useToast();
  // `base` is the server version this card was drawn from; its hash goes back to the server as
  // base_hash, so an approval only ever covers the text the user was looking at.
  const [base, setBase] = useState<Shown>({ hash: d.hash, text: d.text, subject: d.subject });
  const [text, setText] = useState(d.text);
  const [subject, setSubject] = useState(d.subject);
  const [skipping, setSkipping] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const ta = useRef<HTMLTextAreaElement>(null);

  const g = group(d);
  const editable = g === "pending";
  const changed = text !== base.text || subject !== base.subject;
  const isDirty = editable && changed;

  const adopt = (x: Shown) => {
    setBase({ hash: x.hash, text: x.text, subject: x.subject });
    setText(x.text);
    setSubject(x.subject);
  };
  // Follow a newer server version unless the user is editing this card (saving it then gets a 409
  // and the card is reset). A card that can no longer be edited always shows the server's text.
  if ((d.hash !== base.hash && !isDirty) || (!editable && changed)) adopt(d);

  useDirtyFlag(draftKey(campaign, d.id), isDirty);
  useEffect(() => {
    track(d.id, base.hash);
  }, [track, d.id, base.hash]);
  useEffect(
    () => () => {
      track(d.id, null);
    },
    [track, d.id],
  );
  useLayoutEffect(() => {
    fit(ta.current);
  }, [text]);
  useEffect(() => {
    const onResize = () => fit(ta.current);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  const m = measure(d.channel, text, limits);
  const blockers = changed ? liveBlockers(d.channel, subject, text, d.recipient, limits) : d.blockers;
  const stale = d.status === "approved" && d.state !== "ok";
  const staleMsg =
    d.state === "expired"
      ? `这条是 ${(d.approved_at ?? "").slice(0, 10)} 批准的，批准只在当天有效，请再批准一次。`
      : d.state === "changed"
        ? "批准以后内容被改过，需要重新批准。"
        : d.state === "blocked"
          ? "批准以后发现还缺信息，不能发送。"
          : "";
  const k = g === "approved" ? "k-ok" : g === "sent" ? "k-sent" : g === "skipped" ? "k-skipped" : stale ? "k-stale" : "";

  async function act(kind: Act) {
    if (busy) return;
    setBusy(true);
    try {
      let out: DraftOut;
      switch (kind) {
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
      adopt(out);
      putDraft(qc, campaign, out);
      if (kind === "approve") {
        onApproved(d.id);
        toast(`已批准：${d.business}`);
      } else if (kind === "save") toast("已保存");
      else if (kind === "unapprove") toast("已撤销批准");
      else if (kind === "skip") {
        setSkipping(false);
        toast(`已跳过：${d.business}`);
      } else toast("已恢复成待批准");
    } catch (e) {
      toast(errMsg(e), true);
      if (isConflict(e)) {
        // Changed since it was shown: drop the local edits and show what the server has now.
        const list = await qc.fetchQuery({ queryKey: keys.drafts(campaign), queryFn: () => fetchDrafts(campaign), staleTime: 0 });
        const now = list.find((x) => x.id === d.id);
        if (now) adopt(now);
      }
      // Anything else (e.g. still missing info): keep the card and the edits as they are.
    } finally {
      setBusy(false);
      void refreshCampaign(qc, campaign);
    }
  }

  let actions;
  if (g === "sent") actions = <span className="done-at sent">已发送 · {fmt(d.sent_at, today)}</span>;
  else if (g === "skipped")
    actions = (
      <button type="button" className="btn ghost" disabled={busy} onClick={() => act("restore")}>
        恢复成待批准
      </button>
    );
  else if (g === "approved")
    actions = (
      <>
        <span className="done-at">{fmt(d.approved_at, today)} 批准 · 等 Claude 发送</span>
        <button type="button" className="btn ghost" disabled={busy} onClick={() => act("unapprove")}>
          撤销批准
        </button>
      </>
    );
  else
    actions = (
      <>
        <button type="button" className="btn ghost" disabled={busy} onClick={() => setSkipping(true)}>
          跳过
        </button>
        <button type="button" className="btn" hidden={!changed} disabled={busy} onClick={() => act("save")}>
          保存修改
        </button>
        <button
          type="button"
          className="btn seal"
          disabled={busy || blockers.length > 0}
          title={blockers.length ? blockers.join("；") : undefined}
          onClick={() => act("approve")}
        >
          {changed ? "保存并批准" : "批准"}
        </button>
      </>
    );

  return (
    <article className={cx("letter", k)} data-id={d.id} aria-label={`${d.business} · ${kindLabel(d.kind)}`}>
      {g === "approved" && (
        <div className={cx("stamp", fresh && "fresh")} role="img" aria-label="已批准">
          准
        </div>
      )}
      <header className="letter-head">
        <div className="who">
          <span className="mono id">{d.lead_id}</span>
          <h3>{d.business}</h3>
          <span className="city">{d.city}</span>
        </div>
        <div className="tags">
          <Chip c={d.channel} />
          <span className="tag">{kindLabel(d.kind)}</span>
          <span className="mono did hide-sm">{d.id}</span>
        </div>
      </header>
      <div className="to">
        致 <ExtLink v={d.recipient} kind={d.channel} />
      </div>
      {d.hook && g !== "sent" && (
        <p className="hook">
          <span>开头用的细节</span>
          {d.hook}
        </p>
      )}
      {d.channel === "email" && (
        <label className="subject">
          <span>主题</span>
          <input
            value={subject}
            readOnly={!editable || busy}
            aria-label="邮件主题"
            onChange={(e) => setSubject(e.target.value)}
          />
        </label>
      )}
      <textarea
        ref={ta}
        rows={3}
        value={text}
        readOnly={!editable || busy}
        aria-label="消息正文"
        onChange={(e) => setText(e.target.value)}
      />
      {stale && <p className="notice">{staleMsg}</p>}
      {(editable || stale) && (
        <ul className="blockers" hidden={!blockers.length} aria-label="还不能批准的原因">
          {blockers.map((b) => (
            <li key={b}>{b}</li>
          ))}
          {senderTodo && blockers.some((b) => b.includes("占位符")) && (
            <button type="button" className="fix" onClick={toSettings}>
              去设置里填发件人
            </button>
          )}
        </ul>
      )}
      {g === "skipped" && d.note ? (
        <p className="note">跳过原因：{d.note}</p>
      ) : g === "sent" && d.note ? (
        <p className="note">{d.note}</p>
      ) : null}
      <footer className="letter-foot">
        <span className={cx("count mono", m.over && "over")}>
          {m.n} / {m.limit} {m.unit}
        </span>
        <div className="actions">{actions}</div>
        {skipping && editable && (
          <div className="skipbox">
            <input
              autoFocus
              value={reason}
              placeholder="跳过的原因（可不填），比如：不是目标客户"
              aria-label="跳过原因"
              onChange={(e) => setReason(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  void act("skip");
                } else if (e.key === "Escape") setSkipping(false);
              }}
            />
            <button type="button" className="btn" disabled={busy} onClick={() => act("skip")}>
              确认跳过
            </button>
            <button type="button" className="btn ghost" onClick={() => setSkipping(false)}>
              取消
            </button>
          </div>
        )}
      </footer>
    </article>
  );
}

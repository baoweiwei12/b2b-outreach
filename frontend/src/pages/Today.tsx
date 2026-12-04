import type { CSSProperties, ReactNode } from "react";
import { Link } from "react-router";
import { useDrafts, useLeads, useOverview } from "../api/queries";
import { group } from "../lib/drafts";
import { cnDate, cx, fmt } from "../lib/format";
import { useCampaign, useCampaignPath } from "../lib/hooks";
import { CH, CHANNELS, channelLabel, kindLabel, needLabel } from "../lib/labels";
import { Empty, Loading } from "../ui/bits";
import { ArrowInIcon, ArrowOutIcon, ChannelIcon, ChevronIcon, StatusGlyph } from "../ui/icons";
import { PageHeader } from "../ui/PageHeader";

function Metric({ label, icon, sent, cap, total }: { label: string; icon?: ReactNode; sent: number; cap: number | undefined; total?: boolean }) {
  const pct = cap ? Math.min(100, Math.round((sent / cap) * 100)) : 0;
  const full = !!cap && sent >= cap;
  return (
    <div className={cx("metric", total && "total", full && "full")}>
      <div className="m-label">
        {icon}
        {label}
      </div>
      <div className="m-num tnum">
        <b>{sent}</b>
        <span> / {cap ?? "—"}</span>
      </div>
      <div className="m-bar" role="progressbar" aria-label={label} aria-valuenow={sent} aria-valuemin={0} aria-valuemax={cap}>
        <i style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

function InboxRow({ icon, title, meta, side, to }: { icon: ReactNode; title: ReactNode; meta?: ReactNode; side?: ReactNode; to: string }) {
  return (
    <li>
      <Link className="irow" to={to}>
        <span className="irow-ico">{icon}</span>
        <span className="irow-main">
          <span className="irow-title">{title}</span>
          {meta && <span className="irow-meta">{meta}</span>}
        </span>
        {side && <span className="irow-side">{side}</span>}
        <ChevronIcon dir="right" size={14} className="faint" />
      </Link>
    </li>
  );
}

export function TodayPage() {
  const c = useCampaign();
  const to = useCampaignPath();
  const ov = useOverview(c).data;
  const drafts = useDrafts(c).data ?? [];
  const leads = useLeads(c).data ?? [];
  if (!ov)
    return (
      <>
        <PageHeader title="今日" />
        <Loading />
      </>
    );

  const s = ov.summary;
  const pend = drafts.filter((d) => group(d) === "pending");
  const sendable = pend.filter((d) => !d.blockers.length).length;
  const ready = drafts.filter((d) => group(d) === "approved");
  // Alibaba.com buyers who wrote are listed with what is due (their answer), not here.
  const replied = leads.filter((l) => l.status === "replied" && !l.alibaba);
  const recent = ov.recent.slice(0, 8);
  // Channels this campaign uses: a daily cap in campaign.md, or something sent today. An inquiry campaign
  // has no caps, so it shows its one channel; a campaign with neither shows them all.
  const used = CHANNELS.filter((ch) => s.caps[ch] != null || (s.sent[ch] ?? 0) > 0);
  const tiles = used.length ? used : leads.some((l) => l.alibaba) ? ["alibaba"] : CHANNELS;
  const todo = replied.length + (pend.length ? 1 : 0) + ov.due.length + (ready.length ? 1 : 0) + ov.todos.length;

  return (
    <>
      <PageHeader
        title="今日"
        sub={
          <>
            {cnDate(ov.today)} · {ov.playbook_status.replace(/^状态：/, "话术：")}
          </>
        }
      />
      <div className="page-body today">
        <section
          className="metrics"
          aria-label="今天发出的数量"
          style={{ "--cols": tiles.length + 1 } as CSSProperties}
        >
          {tiles.map((ch) => (
            <Metric
              key={ch}
              label={CH[ch] ?? ch}
              icon={<ChannelIcon c={ch} size={14} />}
              sent={s.sent[ch] ?? 0}
              cap={s.caps[ch]}
            />
          ))}
          <Metric label="今天合计" sent={s.total} cap={s.caps.total} total />
        </section>

        <section className="block" aria-labelledby="inbox-h">
          <h2 className="block-title" id="inbox-h">
            需要你处理 <span className="n tnum">{todo || ""}</span>
          </h2>
          {todo ? (
            <ul className="inbox">
              {replied.map((l) => (
                <InboxRow
                  key={`r-${l.id}`}
                  to={to(`leads?lead=${encodeURIComponent(l.id)}`)}
                  icon={<StatusGlyph glyph="reply" tone="orange" />}
                  title={`${l.business} 回复了`}
                  meta={`${l.id}${l.city ? " · " + l.city : ""} · 等你决定怎么回`}
                />
              ))}
              {pend.length > 0 && (
                <InboxRow
                  to={to("approve")}
                  icon={<StatusGlyph glyph="todo" tone="todo" />}
                  title={`${pend.length} 条消息等你批准`}
                  meta={`${sendable} 条信息齐全${pend.length - sendable ? ` · ${pend.length - sendable} 条还缺信息` : ""}`}
                />
              )}
              {ov.due.map((d) => (
                <InboxRow
                  key={`d-${d.id}`}
                  to={to(`leads?lead=${encodeURIComponent(d.id)}`)}
                  icon={<StatusGlyph glyph="clock" tone="blue" />}
                  title={d.next === "answer" ? `${d.business} 的询盘等你回复` : `该跟进 ${d.business}`}
                  meta={
                    d.next === "answer"
                      ? `${channelLabel(d.channel)} · ${d.last_contact ? `上次回复 ${d.last_contact}` : "还没回复过"}`
                      : `上次 ${d.last_contact} · 第 ${d.touches} 次 · ${channelLabel(d.channel)}${
                          d.channel === "linkedin" ? " · 先确认对方已接受好友请求" : ""
                        }`
                  }
                  side={<span className="pill">{d.has_draft ? `已写好${kindLabel(d.next)}` : `该写${kindLabel(d.next)}`}</span>}
                />
              ))}
              {ready.length > 0 && (
                <InboxRow
                  to={to("approve?tab=approved")}
                  icon={<StatusGlyph glyph="check" tone="accent" />}
                  title={`${ready.length} 条已批准，等 Claude 发送`}
                  meta="在 Claude Code 里说「发送今天批准的消息」"
                />
              )}
              {ov.todos.map((t, i) => (
                <InboxRow
                  key={`t-${i}`}
                  to={to(`settings?${t.doc === "playbook.md" ? "doc=playbook.md&" : ""}s=${encodeURIComponent(t.section)}`)}
                  icon={<StatusGlyph glyph="alert" tone="warn" />}
                  title={`补充「${t.section || t.doc}」`}
                  meta={<span className="mono">{t.doc}</span>}
                  side={<span className="pill">影响：{needLabel(t.blocks)}</span>}
                />
              ))}
            </ul>
          ) : (
            <Empty title="都处理完了">没有等你批准、跟进或补充的东西。</Empty>
          )}
        </section>

        <section className="block" aria-labelledby="recent-h">
          <h2 className="block-title" id="recent-h">
            最近往来
          </h2>
          {recent.length ? (
            <ol className="feed">
              {recent.map((g) => {
                const inbound = g.kind === "reply";
                return (
                  <li key={`${g.at}-${g.lead_id}-${g.kind}`}>
                    <Link className={cx("feed-item", inbound && "in")} to={to(`leads?lead=${encodeURIComponent(g.lead_id)}`)}>
                      <span className="feed-ico">{inbound ? <ArrowInIcon size={14} /> : <ArrowOutIcon size={14} />}</span>
                      <span className="feed-main">
                        <span className="feed-line">
                          <b>{g.business}</b>
                          <span className="subtle">
                            {inbound
                              ? g.channel === "alibaba"
                                ? "发来消息"
                                : "回复了"
                              : `收到你的${kindLabel(g.kind)}消息`}
                          </span>
                          <span className="tag">
                            <ChannelIcon c={g.channel} size={13} />
                            {channelLabel(g.channel)}
                          </span>
                          <span className="when mono">{fmt(g.at, ov.today)}</span>
                        </span>
                        <span className="feed-text clamp">{g.text}</span>
                      </span>
                    </Link>
                  </li>
                );
              })}
            </ol>
          ) : (
            <Empty title="还没有往来">批准的消息发出后会出现在这里。</Empty>
          )}
        </section>
      </div>
    </>
  );
}

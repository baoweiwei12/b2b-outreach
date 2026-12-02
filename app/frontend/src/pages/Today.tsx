import { useNavigate } from "react-router";
import { useDrafts, useLeads, useOverview } from "../api/queries";
import { group } from "../lib/drafts";
import { cnDate, cx, fmt } from "../lib/format";
import { useCampaign, useCampaignPath } from "../lib/hooks";
import { CH, CHANNELS, channelLabel, kindLabel, needLabel } from "../lib/labels";
import { Chip, Loading } from "../ui/bits";

function Meter({ label, sent, cap, total }: { label: string; sent: number; cap: number | undefined; total?: boolean }) {
  const pct = cap ? Math.min(100, Math.round((sent / cap) * 100)) : 0;
  return (
    <div className={cx("meter", total && "total", !!cap && sent >= cap && "full")}>
      <div className="lbl">{label}</div>
      <div className="num">
        {sent}
        <small> / {cap ?? "—"}</small>
      </div>
      <div className="bar">
        <i style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function TodayPage() {
  const c = useCampaign();
  const to = useCampaignPath();
  const navigate = useNavigate();
  const ov = useOverview(c).data;
  const drafts = useDrafts(c).data ?? [];
  const leads = useLeads(c).data ?? [];
  if (!ov) return <Loading />;

  const s = ov.summary;
  const pend = drafts.filter((d) => group(d) === "pending");
  const sendable = pend.filter((d) => !d.blockers.length).length;
  const ready = drafts.filter((d) => group(d) === "approved");
  const replied = leads.filter((l) => l.status === "replied");
  const recent = ov.recent.slice(0, 8);

  return (
    <>
      <header className="head">
        <div>
          <div className="kicker">Today · {ov.today}</div>
          <h1>{cnDate(ov.today)}</h1>
          <p className="sub">
            {ov.campaign} · {ov.playbook_status.replace(/^状态：/, "话术：")}
          </p>
        </div>
      </header>

      <section className="meters" aria-label="今天发出的数量">
        {CHANNELS.map((ch) => (
          <Meter key={ch} label={CH[ch] ?? ch} sent={s.sent[ch] ?? 0} cap={s.caps[ch]} />
        ))}
        <Meter label="今天合计" sent={s.total} cap={s.caps.total} total />
      </section>

      <section className="tiles">
        <button type="button" className={cx("tile", pend.length > 0 && "hot")} onClick={() => navigate(to("approve"))}>
          <span className="n">{pend.length}</span>
          <span className="t">待你批准</span>
          <span className="d">
            {pend.length
              ? `${sendable} 条可以直接批准${pend.length - sendable ? `，${pend.length - sendable} 条还缺信息` : ""}`
              : "没有等你看的消息"}
          </span>
        </button>
        <button type="button" className="tile" onClick={() => navigate(to("approve?tab=approved"))}>
          <span className="n">{ready.length}</span>
          <span className="t">已批准，等发送</span>
          <span className="d">
            {ready.length ? "在 Claude Code 里说「发送今天批准的消息」" : "批准后由 Claude 在你的浏览器里发"}
          </span>
        </button>
        <button
          type="button"
          className="tile"
          onClick={() => document.getElementById("due")?.scrollIntoView({ behavior: "smooth", block: "center" })}
        >
          <span className="n">{ov.due.length}</span>
          <span className="t">该跟进了</span>
          <span className="d">{ov.due.length ? "首次联系 4 天、第二次 7 天没回复" : "还没有到期的跟进"}</span>
        </button>
        <button
          type="button"
          className={cx("tile", replied.length > 0 && "hot")}
          onClick={() => navigate(to("leads?st=replied"))}
        >
          <span className="n">{replied.length}</span>
          <span className="t">对方回复了</span>
          <span className="d">{replied.length ? "等你决定怎么回" : "还没有回复"}</span>
        </button>
      </section>

      <section className="cols">
        <div className="panel" id="due">
          <h2>该跟进的</h2>
          {ov.due.length ? (
            <ul className="list">
              {ov.due.map((d) => (
                <li key={d.id}>
                  <span className="grow">
                    <b>{d.business}</b> <span className="meta">{d.city}</span>
                    <br />
                    <span className="meta">
                      上次 {d.last_contact} · 第 {d.touches} 次 · {channelLabel(d.channel)}
                      {d.channel === "linkedin" ? " · 先确认对方已接受好友请求" : ""}
                    </span>
                  </span>
                  <span className="tag">{d.has_draft ? `已写好${kindLabel(d.next)}` : `该写${kindLabel(d.next)}`}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="empty">没有到期的跟进。</p>
          )}
        </div>
        <div className="panel">
          <h2>还缺的信息</h2>
          {ov.todos.length ? (
            <>
              <ul className="list">
                {ov.todos.map((t, i) => (
                  <li key={i} className="todo">
                    <span className="grow">
                      <b>{t.section || t.doc}</b> <span className="meta">{t.doc}</span>
                    </span>
                    <span className="need">影响：{needLabel(t.blocks)}</span>
                  </li>
                ))}
              </ul>
              <div className="row">
                <button type="button" className="btn" onClick={() => navigate(to("settings"))}>
                  去填写
                </button>
              </div>
            </>
          ) : (
            <p className="empty">都填好了。</p>
          )}
        </div>
      </section>

      <section className="panel">
        <h2>最近往来</h2>
        {recent.length ? (
          <ul className="list timeline">
            {recent.map((g) => (
              <li key={`${g.at}-${g.lead_id}-${g.kind}`}>
                <span className="when">{fmt(g.at, ov.today)}</span>
                <Chip c={g.channel} />
                <span className="grow">
                  <b>{g.business}</b> <span className="meta">{kindLabel(g.kind)}</span>
                  <span className="excerpt">{g.text}</span>
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="empty">还没有发出过消息。</p>
        )}
      </section>
    </>
  );
}

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { useLeads, useOverview } from "../api/queries";
import type { LeadOut } from "../api/types";
import { cx } from "../lib/format";
import { useCampaign, useStatusLabels } from "../lib/hooks";
import { CHANNELS, channelLabel, ST_ORDER } from "../lib/labels";
import { isTyping, modalOpen, plainKey } from "../lib/ui";
import { Empty, LeadStatusIcon, Loading } from "../ui/bits";
import { ChannelIcon, ChevronIcon, SearchIcon } from "../ui/icons";
import { PageHeader } from "../ui/PageHeader";
import { LeadPeek } from "./LeadPeek";

const haystack = (l: LeadOut) =>
  [l.id, l.business, l.city, l.category, l.email, l.instagram, l.facebook, l.linkedin, l.website, l.contact_name, l.alibaba]
    .join(" ")
    .toLowerCase();

/** Closed groups start folded. */
const FOLDED = ["not_interested", "do_not_contact", "skipped"];

const lastContact = (d: string, today: string) => (!d ? "—" : d === today ? "今天" : d.slice(5));

export function LeadsPage() {
  const c = useCampaign();
  const labels = useStatusLabels();
  const [params, setParams] = useSearchParams();
  const st = params.get("st") || "all";
  const open = params.get("lead");
  const [q, setQ] = useState("");
  const search = useRef<HTMLInputElement>(null);
  const leadsQ = useLeads(c);
  const today = useOverview(c).data?.today ?? "";
  const leads = useMemo(() => leadsQ.data ?? [], [leadsQ.data]);
  const [folded, setFolded] = useState<ReadonlySet<string>>(() => new Set(FOLDED));
  // How the peek was opened: by click/Enter it takes the focus; by J/K the focus stays in the list.
  const peekFocus = useRef(true);

  const setParam = useCallback(
    (k: string, v: string | null, replace = false) =>
      setParams(
        (p) => {
          const next = new URLSearchParams(p);
          if (v) next.set(k, v);
          else next.delete(k);
          return next;
        },
        { replace },
      ),
    [setParams],
  );
  const close = useCallback(() => setParam("lead", null), [setParam]);
  const openLead = useCallback(
    (id: string, viaKeys = false) => {
      peekFocus.current = !viaKeys;
      setParam("lead", id, viaKeys);
    },
    [setParam],
  );

  const counts: Record<string, number> = {};
  leads.forEach((l) => (counts[l.status] = (counts[l.status] ?? 0) + 1));
  const order = [...ST_ORDER, ...Object.keys(counts).filter((s) => !ST_ORDER.includes(s))];
  const needle = q.trim().toLowerCase();
  const rows = leads.filter((l) => (st === "all" || l.status === st) && (!needle || haystack(l).includes(needle)));
  const groups = order
    .map((s) => [s, rows.filter((l) => l.status === s)] as const)
    .filter(([, ls]) => ls.length > 0);
  // Searching or filtering to one status shows everything that matches.
  const isFolded = (s: string) => !needle && st === "all" && folded.has(s);

  // "/" focuses the search; J/K or ↑/↓ move through the rows (and the peek follows when open).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || modalOpen() || !plainKey(e) || isTyping(e.target)) return;
      if (e.key === "/") {
        e.preventDefault();
        search.current?.focus();
        search.current?.select();
        return;
      }
      const step = e.key === "j" || e.key === "ArrowDown" ? 1 : e.key === "k" || e.key === "ArrowUp" ? -1 : 0;
      if (!step) return;
      if (e.target instanceof Element && e.target.closest(".peek") && e.key.startsWith("Arrow")) return;
      const rowEls = [...document.querySelectorAll<HTMLButtonElement>(".lrow")];
      if (!rowEls.length) return;
      const cur = rowEls.findIndex((r) => r === document.activeElement || (open !== null && r.dataset.id === open));
      const next = rowEls[cur < 0 ? 0 : Math.min(rowEls.length - 1, Math.max(0, cur + step))];
      if (!next) return;
      e.preventDefault();
      next.focus({ preventScroll: true });
      next.scrollIntoView({ block: "nearest" });
      if (open && next.dataset.id && next.dataset.id !== open) openLead(next.dataset.id, true);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, openLead]);

  const pills: [string, string, number][] = [
    ["all", "全部", leads.length],
    ...order
      .filter((s) => counts[s] || s === st)
      .map((s): [string, string, number] => [s, labels[s] ?? s, counts[s] ?? 0]),
  ];

  return (
    <>
      <PageHeader
        title="客户"
        count={leads.length}
        actions={
          <label className="search">
            <SearchIcon size={14} />
            <input
              ref={search}
              type="search"
              placeholder="搜店名、城市、邮箱、IG…"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Escape") {
                  e.preventDefault();
                  if (q) setQ("");
                  else e.currentTarget.blur();
                }
              }}
              aria-label="搜索客户"
            />
            <kbd aria-hidden="true">/</kbd>
          </label>
        }
      />
      <div className={cx("leads-main", open && "has-peek")}>
        <div className="filterbar" role="group" aria-label="按状态筛选">
          {pills.map(([k, label, n]) => (
            <button
              key={k}
              type="button"
              className={cx("fpill", k === st && "on")}
              aria-pressed={k === st}
              onClick={() => setParam("st", k === "all" ? null : k)}
            >
              {k !== "all" && <LeadStatusIcon s={k} labels={labels} size={12} />}
              {label}
              <span className="n tnum">{n}</span>
            </button>
          ))}
        </div>
        <div className="page-body leads-body">
          {leadsQ.isPending ? (
            <Loading />
          ) : groups.length ? (
            groups.map(([s, ls]) => {
              const shut = isFolded(s);
              return (
                <section key={s} className="lgroup" aria-label={labels[s] ?? s}>
                  <h2>
                    <button
                      type="button"
                      className="ghead"
                      aria-expanded={!shut}
                      onClick={() =>
                        setFolded((f) => {
                          const n = new Set(f);
                          if (n.has(s)) n.delete(s);
                          else n.add(s);
                          return n;
                        })
                      }
                    >
                      <ChevronIcon dir={shut ? "right" : "down"} size={12} />
                      <LeadStatusIcon s={s} labels={labels} />
                      <span>{labels[s] ?? s}</span>
                      <span className="n tnum">{ls.length}</span>
                    </button>
                  </h2>
                  {!shut && (
                    <ul>
                      {ls.map((l) => (
                        <li key={l.id}>
                          <button
                            type="button"
                            className={cx("lrow", open === l.id && "on")}
                            data-id={l.id}
                            aria-current={open === l.id ? "true" : undefined}
                            onClick={() => openLead(l.id)}
                          >
                            <span className="mono id">{l.id}</span>
                            <LeadStatusIcon s={l.status} labels={labels} />
                            <span className="biz ellipsis">{l.business}</span>
                            <span className="where ellipsis">
                              {l.city}
                              {l.category ? ` · ${l.category}` : ""}
                            </span>
                            <span className="reach" aria-label="能联系上的渠道">
                              {CHANNELS.map((ch) => {
                                const has = !!(ch === "email" ? l.email : l[ch]);
                                return (
                                  <span key={ch} className={has ? "y" : undefined} title={`${channelLabel(ch)}${has ? "" : "：没有"}`}>
                                    <ChannelIcon c={ch} size={13} />
                                  </span>
                                );
                              })}
                            </span>
                            <span className="last mono" title="最近联系">
                              {lastContact(l.last_contact, today)}
                            </span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              );
            })
          ) : (
            <Empty title="没有符合条件的客户">{needle ? "换个关键词试试。" : ""}</Empty>
          )}
        </div>
        {open && (
          <LeadPeek key={open} campaign={c} code={open} onClose={close} takeFocus={peekFocus.current} />
        )}
      </div>
    </>
  );
}

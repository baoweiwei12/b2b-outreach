import { useCallback, useState } from "react";
import { useSearchParams } from "react-router";
import { useLeads } from "../api/queries";
import type { LeadOut } from "../api/types";
import { useCampaign, useStatusLabels } from "../lib/hooks";
import { ST_ORDER } from "../lib/labels";
import { Loading, StatusBadge } from "../ui/bits";
import { LeadDrawer } from "./LeadDrawer";

function Reach({ y, g }: { y: string; g: string }) {
  return (
    <i className={y ? "y" : undefined} title={y ? "有" : "没有"}>
      {g}
    </i>
  );
}

const haystack = (l: LeadOut) =>
  [l.id, l.business, l.city, l.email, l.instagram, l.facebook, l.linkedin, l.website, l.contact_name]
    .join(" ")
    .toLowerCase();

export function LeadsPage() {
  const c = useCampaign();
  const labels = useStatusLabels();
  const [params, setParams] = useSearchParams();
  const st = params.get("st") || "all";
  const open = params.get("lead");
  const [q, setQ] = useState("");
  const leadsQ = useLeads(c);
  const leads = leadsQ.data ?? [];

  const setParam = useCallback(
    (k: string, v: string | null) =>
      setParams((p) => {
        const next = new URLSearchParams(p);
        if (v) next.set(k, v);
        else next.delete(k);
        return next;
      }),
    [setParams],
  );
  const close = useCallback(() => setParam("lead", null), [setParam]);

  const counts: Record<string, number> = {};
  leads.forEach((l) => (counts[l.status] = (counts[l.status] ?? 0) + 1));
  const chips: [string, string, number][] = [
    ["all", "全部", leads.length],
    ...ST_ORDER.filter((s) => counts[s] || s === st).map((s): [string, string, number] => [s, labels[s] ?? s, counts[s] ?? 0]),
  ];
  const needle = q.trim().toLowerCase();
  const rows = leads.filter((l) => (st === "all" || l.status === st) && (!needle || haystack(l).includes(needle)));

  return (
    <>
      <header className="head">
        <div>
          <div className="kicker">Leads · {leads.length}</div>
          <h1>客户</h1>
          <p className="sub">点一行看这家店的全部信息和往来记录。</p>
        </div>
      </header>
      <div className="toolbar">
        <input
          className="search"
          type="search"
          placeholder="搜店名、城市、邮箱、IG…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          aria-label="搜索客户"
        />
      </div>
      <div className="chips" role="group" aria-label="按状态筛选">
        {chips.map(([k, label, n]) => (
          <button
            key={k}
            type="button"
            className={k === st ? "on" : undefined}
            aria-pressed={k === st}
            onClick={() => setParam("st", k === "all" ? null : k)}
          >
            {label}
            <span className="c">{n}</span>
          </button>
        ))}
      </div>
      {leadsQ.isPending ? (
        <Loading />
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>编号</th>
                <th>店名</th>
                <th>状态</th>
                <th className="hide-sm">能联系上</th>
                <th className="hide-sm">最近联系</th>
                <th className="hide-sm">次数</th>
              </tr>
            </thead>
            <tbody>
              {rows.length ? (
                rows.map((l) => (
                  <tr
                    key={l.id}
                    tabIndex={0}
                    onClick={() => setParam("lead", l.id)}
                    onKeyDown={(e) => {
                      if (e.target !== e.currentTarget || (e.key !== "Enter" && e.key !== " ")) return;
                      e.preventDefault();
                      setParam("lead", l.id);
                    }}
                  >
                    <td className="mono">{l.id}</td>
                    <td>
                      <div className="biz">{l.business}</div>
                      <div className="city">
                        {l.city}
                        {l.category ? " · " + l.category : ""}
                      </div>
                    </td>
                    <td>
                      <StatusBadge s={l.status} labels={labels} />
                    </td>
                    <td className="hide-sm">
                      <span className="reach">
                        <Reach y={l.instagram} g="IG" />
                        <Reach y={l.email} g="@" />
                        <Reach y={l.facebook} g="FB" />
                        <Reach y={l.linkedin} g="in" />
                      </span>
                    </td>
                    <td className="hide-sm mono">{l.last_contact || "—"}</td>
                    <td className="hide-sm mono">{l.touches || "0"}</td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={6} className="empty" style={{ padding: "22px 14px" }}>
                    没有符合条件的客户。
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
      {open && <LeadDrawer key={open} campaign={c} code={open} onClose={close} />}
    </>
  );
}

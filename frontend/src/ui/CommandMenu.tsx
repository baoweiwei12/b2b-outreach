/**
 * ⌘K: jump to a page, a campaign, a lead, a draft or a quote, or copy a 常用语句. Navigation and the
 * clipboard only: nothing here approves, skips or changes anything.
 */
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useNavigate } from "react-router";
import { useCampaigns, useDrafts, useLeads, useQuotes } from "../api/queries";
import { group } from "../lib/drafts";
import { cx } from "../lib/format";
import { useStatusLabels } from "../lib/hooks";
import { channelLabel } from "../lib/labels";
import { phraseGroups } from "../lib/phrases";
import { DRAFT_LABEL, draftKind } from "../lib/status";
import { copyText } from "../lib/ui";
import { DraftStatusIcon, LeadStatusIcon } from "./bits";
import { CampaignIcon, ChatIcon, CopyIcon, InboxIcon, QuoteIcon, SlidersIcon, TodayIcon, UsersIcon } from "./icons";
import { useToast } from "./Toast";

/** A command opens `path`, or puts `copy` on the clipboard. */
type Cmd = { id: string; group: string; label: string; hint?: string; icon: ReactNode; keys: string } & (
  | { path: string; copy?: undefined }
  | { copy: string; path?: undefined }
);

const PAGES: [string, string, string, ReactNode][] = [
  ["today", "今日", "today jinri home", <TodayIcon key="t" />],
  ["approve", "待批准", "approve drafts daipizhun inbox", <InboxIcon key="a" />],
  ["leads", "客户", "leads customers kehu", <UsersIcon key="l" />],
  ["settings", "设置", "settings docs shezhi campaign.md playbook.md", <SlidersIcon key="s" />],
  ["phrases", "常用语句", "phrases prompts changyong yuju copy 复制 语句", <ChatIcon key="p" />],
];
const MAX_PER_GROUP = 7;

function matches(hay: string, tokens: string[]): boolean {
  const h = hay.toLowerCase();
  return tokens.every((t) => h.includes(t));
}

/** `campaign` is the one the sidebar shows ("" when there is none: only 报价单 is listed). */
export function CommandMenu({ open, onClose, campaign: c }: { open: boolean; onClose: () => void; campaign: string }) {
  const ref = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();
  const campaigns = useCampaigns().data?.campaigns ?? [];
  const leads = useLeads(c).data;
  const drafts = useDrafts(c).data;
  const quotes = useQuotes().data?.runs;
  const labels = useStatusLabels();
  const toast = useToast();
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);
  const [wasOpen, setWasOpen] = useState(open);
  if (wasOpen !== open) {
    setWasOpen(open);
    if (open) {
      setQ("");
      setActive(0);
    }
  }

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) {
      d.showModal();
      input.current?.focus();
    } else if (!open && d.open) d.close();
  }, [open]);

  const cmds = useMemo(() => {
    const tokens = q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const out: Cmd[] = [];
    const base = `/c/${encodeURIComponent(c)}`;
    for (const [page, label, keys, icon] of c ? PAGES : []) {
      if (matches(`${label} ${keys}`, tokens))
        out.push({ id: `p-${page}`, group: "页面", label: `打开${label}`, icon, keys, path: `${base}/${page}` });
    }
    if (matches("报价单 quotes quotation baojiadan 1688", tokens))
      out.push({ id: "p-quotes", group: "页面", label: "打开报价单", icon: <QuoteIcon />, keys: "quotes", path: "/quotes" });
    for (const x of campaigns) {
      if (matches(`${x.name} 项目 campaign`, tokens))
        out.push({
          id: `c-${x.name}`,
          group: "切换项目",
          label: x.name,
          hint: x.name === c ? "当前" : `${x.pending} 条待批准`,
          icon: <CampaignIcon />,
          keys: x.name,
          path: `/c/${encodeURIComponent(x.name)}/today`,
        });
    }
    if (tokens.length) {
      let n = 0;
      for (const p of c ? phraseGroups(c).flatMap((g) => g.items) : []) {
        if (n >= MAX_PER_GROUP) break;
        if (!matches(`${p.text} ${p.what} ${p.keys} 复制 语句 copy`, tokens)) continue;
        n++;
        out.push({ id: `s-${p.id}`, group: "复制语句", label: p.text, hint: "回车复制", icon: <CopyIcon />, keys: p.keys, copy: p.text });
      }
      n = 0;
      for (const r of quotes ?? []) {
        if (n >= MAX_PER_GROUP) break;
        if (!matches(`${r.query} ${r.name} 报价单 quote`, tokens)) continue;
        n++;
        out.push({
          id: `q-${r.name}`,
          group: "报价单",
          label: r.query,
          hint: `${r.searched_at.slice(5)} · ${r.count} 款`,
          icon: <QuoteIcon />,
          keys: r.name,
          path: `/quotes/${encodeURIComponent(r.name)}`,
        });
      }
      n = 0;
      for (const l of leads ?? []) {
        if (n >= MAX_PER_GROUP) break;
        if (!matches(`${l.id} ${l.business} ${l.city} ${l.email} ${l.instagram} ${l.contact_name}`, tokens)) continue;
        n++;
        out.push({
          id: `l-${l.id}`,
          group: "客户",
          label: l.business,
          hint: `${l.id}${l.city ? " · " + l.city : ""} · ${labels[l.status] ?? l.status}`,
          icon: <LeadStatusIcon s={l.status} labels={labels} />,
          keys: l.id,
          path: `${base}/leads?lead=${encodeURIComponent(l.id)}`,
        });
      }
      n = 0;
      for (const d of drafts ?? []) {
        if (n >= MAX_PER_GROUP) break;
        if (!matches(`${d.id} ${d.lead_id} ${d.business} ${channelLabel(d.channel)} ${d.channel}`, tokens)) continue;
        n++;
        const g = group(d);
        out.push({
          id: `d-${d.id}`,
          group: "草稿",
          label: d.business,
          hint: `${d.id} · ${channelLabel(d.channel)} · ${DRAFT_LABEL[draftKind(d)]}`,
          icon: <DraftStatusIcon d={d} />,
          keys: d.id,
          path: `${base}/approve?${g === "pending" ? "" : `tab=${g}&`}d=${encodeURIComponent(d.id)}`,
        });
      }
    }
    return out;
  }, [q, c, campaigns, leads, drafts, quotes, labels]);

  const at = Math.min(active, Math.max(0, cmds.length - 1));
  useEffect(() => {
    list.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest" });
  }, [at, cmds]);

  const run = (cmd: Cmd | undefined) => {
    if (!cmd) return;
    if (cmd.copy !== undefined) {
      const text = cmd.copy;
      void copyText(text).then((ok) => {
        onClose();
        toast(ok ? `已复制：${text}` : "浏览器没让复制。请到「常用语句」页手动复制。", !ok);
      });
      return;
    }
    onClose();
    navigate(cmd.path);
  };

  let lastGroup = "";
  return (
    <dialog
      ref={ref}
      className="dialog cmdk"
      aria-label="跳转"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      {open && (
        <>
          <input
            ref={input}
            className="cmdk-input"
            value={q}
            placeholder="跳转到页面、项目、客户、草稿或报价单，或搜索常用语句…"
            role="combobox"
            aria-expanded="true"
            aria-controls="cmdk-list"
            aria-activedescendant={cmds[at] ? `cmdk-${cmds[at].id}` : undefined}
            aria-autocomplete="list"
            autoComplete="off"
            spellCheck={false}
            onChange={(e) => {
              setQ(e.target.value);
              setActive(0);
            }}
            onKeyDown={(e) => {
              if (e.key === "ArrowDown" || e.key === "ArrowUp") {
                e.preventDefault();
                const n = cmds.length;
                if (n) setActive((at + (e.key === "ArrowDown" ? 1 : n - 1)) % n);
              } else if (e.key === "Enter" && !e.nativeEvent.isComposing) {
                e.preventDefault();
                run(cmds[at]);
              }
            }}
          />
          <div className="cmdk-list" id="cmdk-list" role="listbox" ref={list} aria-label="结果">
            {cmds.length ? (
              cmds.map((cmd, i) => {
                const head = cmd.group !== lastGroup ? cmd.group : null;
                lastGroup = cmd.group;
                return (
                  <div key={cmd.id} role="presentation">
                    {head && (
                      <div className="cmdk-group" role="presentation">
                        {head}
                      </div>
                    )}
                    <div
                      id={`cmdk-${cmd.id}`}
                      role="option"
                      aria-selected={i === at}
                      className={cx("cmdk-item", i === at && "on")}
                      onMouseMove={() => i !== at && setActive(i)}
                      onClick={() => run(cmd)}
                    >
                      {cmd.icon}
                      <span className="ellipsis">{cmd.label}</span>
                      {cmd.hint && <span className="hint ellipsis">{cmd.hint}</span>}
                    </div>
                  </div>
                );
              })
            ) : (
              <p className="empty">没有找到。试试店名、L0001 或 D0001。</p>
            )}
          </div>
          <div className="cmdk-foot" aria-hidden="true">
            <span>
              <kbd>↑</kbd> <kbd>↓</kbd> 选择
            </span>
            <span>
              <kbd>↵</kbd> 打开
            </span>
            <span>
              <kbd>esc</kbd> 关闭
            </span>
          </div>
        </>
      )}
    </dialog>
  );
}

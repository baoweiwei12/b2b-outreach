import { Fragment, useEffect, useState } from "react";
import { NavLink, Outlet, useBlocker, useLocation, useNavigate, type Location } from "react-router";
import { ApiError } from "../api/client";
import { useCampaigns, useDrafts, useMeta, useOverview, useQuotes } from "../api/queries";
import { toDoc } from "../api/types";
import { dirty } from "../lib/dirty";
import { group } from "../lib/drafts";
import { cx, hms } from "../lib/format";
import { useCampaign } from "../lib/hooks";
import { MOD } from "../lib/ui";
import { CommandMenu } from "../ui/CommandMenu";
import { useConfirm } from "../ui/Confirm";
import { UpdateDialog } from "../ui/UpdateDialog";
import { CampaignIcon, ChatIcon, ChevronIcon, InboxIcon, QuoteIcon, SearchIcon, SlidersIcon, TodayIcon, UsersIcon } from "../ui/icons";

const navCls = ({ isActive }: { isActive: boolean }) => (isActive ? "on" : undefined);
/** The campaign in a /c/<campaign>/... path; "" elsewhere (报价单). */
const campaignOf = (p: string) => (p.startsWith("/c/") ? (p.split("/")[2] ?? "") : "");

// The campaign the sidebar points at while 报价单 (which belongs to no campaign) is open.
const LAST_CAMPAIGN = "wb.campaign";
function lastCampaign(): string {
  try {
    return localStorage.getItem(LAST_CAMPAIGN) ?? "";
  } catch {
    return "";
  }
}
function rememberCampaign(c: string): void {
  try {
    localStorage.setItem(LAST_CAMPAIGN, c);
  } catch {
    // private window or blocked storage: the first campaign is fine
  }
}

/**
 * Which unsaved editors a navigation would throw away. Draft edits live in the 待批准 page and
 * survive its own ?tab= / ?d= changes; the doc editor is per ?doc=, lead notes per ?lead=.
 */
function lostEditors(from: Location, to: Location): string[] {
  const keys = dirty.list();
  if (!keys.length) return [];
  if (from.pathname !== to.pathname) return keys;
  const a = new URLSearchParams(from.search);
  const b = new URLSearchParams(to.search);
  return keys.filter(
    (k) =>
      (k.startsWith("doc:") && toDoc(a.get("doc")) !== toDoc(b.get("doc"))) ||
      (k.startsWith("notes:") && b.get("lead") !== k.slice(k.lastIndexOf(":") + 1)),
  );
}

/** The question to ask before a navigation would throw away unsaved edits. */
function leaveMessage(from: Location, to: Location): string {
  const lost = lostEditors(from, to);
  const [a, b] = [campaignOf(from.pathname), campaignOf(to.pathname)];
  if (a && b && a !== b) return "有没保存的修改，切换项目会丢掉。继续吗？";
  const samePage = from.pathname === to.pathname;
  if (lost.some((k) => k.startsWith("notes:"))) return `备注还没保存，${samePage ? "关闭" : "离开"}会丢掉。继续吗？`;
  if (lost.some((k) => k.startsWith("draft:"))) return "有改过但没保存的消息，离开会丢掉这些修改。继续吗？";
  return samePage ? "当前文件有没保存的修改，切换会丢掉。继续吗？" : "文件有没保存的修改，离开会丢掉。继续吗？";
}

export function Layout() {
  const routeCampaign = useCampaign();
  const navigate = useNavigate();
  const location = useLocation();
  const confirm = useConfirm();
  const campaigns = useCampaigns();
  const listed = campaigns.data?.campaigns.map((c) => c.name) ?? [];
  // 报价单 pages have no campaign in the URL: keep showing the one used last.
  const inQuotes = !routeCampaign;
  const last = lastCampaign();
  const campaign = routeCampaign || (listed.includes(last) ? last : (listed[0] ?? ""));
  const overview = useOverview(campaign);
  const drafts = useDrafts(campaign);
  const quotes = useQuotes();
  const [cmdk, setCmdk] = useState(false);
  const [upd, setUpd] = useState(false);
  const version = useMeta().data?.version;

  useEffect(() => {
    if (routeCampaign) rememberCampaign(routeCampaign);
  }, [routeCampaign]);

  // Unsaved edits: ask before any in-app navigation that would drop them...
  const blocker = useBlocker(({ currentLocation, nextLocation }) => lostEditors(currentLocation, nextLocation).length > 0);
  useEffect(() => {
    if (blocker.state !== "blocked") return;
    void confirm({ message: leaveMessage(location, blocker.location), ok: "继续", focusCancel: true, danger: true }).then(
      (ok) => (ok ? blocker.proceed() : blocker.reset()),
    );
    // Runs once per blocked navigation; `blocker` itself is a new object on every render.
  }, [blocker.state]);
  // ...and before closing or reloading the tab.
  useEffect(() => {
    const onUnload = (e: BeforeUnloadEvent) => {
      if (!dirty.any()) return;
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", onUnload);
    return () => window.removeEventListener("beforeunload", onUnload);
  }, []);

  // ⌘K / Ctrl+K opens the command menu from anywhere (not over the confirm dialog).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey) || e.altKey || e.shiftKey || e.key.toLowerCase() !== "k") return;
      if (document.querySelector("dialog[open]:not(.cmdk)")) return;
      e.preventDefault();
      setCmdk((o) => !o);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // On phones the window scrolls; start each page at the top. (Block body: scrollTo may return a
  // Promise in current Chrome, and an effect may only return a cleanup.)
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [location.pathname]);

  const view = (!inQuotes && location.pathname.split("/")[3]) || "today";
  const names = [...listed];
  if (campaign && !names.includes(campaign)) names.unshift(campaign);
  const base = `/c/${encodeURIComponent(campaign)}`;
  const pending = (drafts.data ?? []).filter((d) => group(d) === "pending").length;
  const todos = overview.data?.todos.length ?? 0;
  // The connection dot and the banner follow what this page reads.
  const live = inQuotes ? quotes : overview;
  const err = live.error;
  const footPath = inQuotes ? quotes.data?.root : overview.data?.path;

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            准
          </div>
          <span className="brand-name">外联工作台</span>
        </div>
        {campaign && (
          <label className="switcher">
            <span className="sr-only">项目</span>
            <CampaignIcon size={14} />
            <select value={campaign} onChange={(e) => navigate(`/c/${encodeURIComponent(e.target.value)}/${view}`)}>
              {names.map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
            <ChevronIcon size={12} />
          </label>
        )}
        <button type="button" className="cmdk-btn" onClick={() => setCmdk(true)} aria-label="跳转（⌘K）">
          <SearchIcon size={14} />
          <span className="lbl">跳转到…</span>
          <kbd>{MOD}K</kbd>
        </button>
        <nav className="nav" aria-label="页面">
          {campaign && (
            <>
              <NavLink to={`${base}/today`} className={navCls}>
                <TodayIcon />
                <span>今日</span>
              </NavLink>
              <NavLink to={`${base}/approve`} className={navCls}>
                <InboxIcon />
                <span>待批准</span>
                <span className={cx("count tnum", pending > 0 && "hot")}>{pending || ""}</span>
              </NavLink>
              <NavLink to={`${base}/leads`} className={navCls}>
                <UsersIcon />
                <span>客户</span>
                <span className="count tnum">{overview.data?.counts.leads ?? ""}</span>
              </NavLink>
              <NavLink to={`${base}/settings`} className={navCls}>
                <SlidersIcon />
                <span>设置</span>
                <span className={cx("count tnum", todos > 0 && "warn")}>{todos || ""}</span>
              </NavLink>
              <div className="nav-sep" role="separator" />
            </>
          )}
          <NavLink to="/quotes" className={navCls}>
            <QuoteIcon />
            <span>报价单</span>
            <span className="count tnum">{quotes.data?.runs.length || ""}</span>
          </NavLink>
          {campaign && (
            <NavLink to={`${base}/phrases`} className={navCls}>
              <ChatIcon />
              <span>
                <span className="nav-pre">常用</span>语句
              </span>
            </NavLink>
          )}
        </nav>
        <div className="side-foot">
          <div className="sync">
            <span className={cx("dot", live.isError && "off")} aria-hidden="true" />
            <span>
              {live.isError ? "连不上" : live.dataUpdatedAt ? `已同步 ${hms(new Date(live.dataUpdatedAt))}` : "连接中…"}
            </span>
          </div>
          <div className="path" title={footPath}>
            {footPath}
          </div>
          <button type="button" className="ver" onClick={() => setUpd(true)} title="查看如何更新">
            <span className="tnum">{version ? `v${version}` : "版本…"}</span>
            <span className="ver-link">更新</span>
          </button>
        </div>
      </aside>
      <main className="main">
        <div className="panel-main">
          {live.isError && (
            <div className="banner" role="alert">
              {err instanceof ApiError
                ? `出错了：${err.message}`
                : "连不上工作台服务。请让 Claude 或 Codex 启动工作台（skill 里的 scripts/outreach serve），然后刷新。"}
            </div>
          )}
          <Fragment key={campaign}>
            <Outlet />
          </Fragment>
        </div>
      </main>
      <CommandMenu open={cmdk} onClose={() => setCmdk(false)} campaign={campaign} />
      <UpdateDialog open={upd} onClose={() => setUpd(false)} version={version} />
    </div>
  );
}

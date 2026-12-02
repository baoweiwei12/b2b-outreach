import { Fragment, useEffect } from "react";
import { NavLink, Outlet, useBlocker, useLocation, useNavigate, type Location } from "react-router";
import { ApiError } from "../api/client";
import { useCampaigns, useDrafts, useOverview } from "../api/queries";
import { dirty } from "../lib/dirty";
import { group } from "../lib/drafts";
import { cx, hms } from "../lib/format";
import { useCampaign } from "../lib/hooks";
import { useConfirm } from "../ui/Confirm";

const navCls = ({ isActive }: { isActive: boolean }) => (isActive ? "on" : undefined);

/** The question to ask before a navigation would throw away unsaved edits. */
function leaveMessage(from: Location, to: Location): string {
  const keys = dirty.list();
  const campaignOf = (p: string) => p.split("/")[2] ?? "";
  if (campaignOf(from.pathname) !== campaignOf(to.pathname)) return "有没保存的修改，切换项目会丢掉。继续吗？";
  const samePage = from.pathname === to.pathname;
  if (keys.some((k) => k.startsWith("notes:"))) return `备注还没保存，${samePage ? "关闭" : "离开"}会丢掉。继续吗？`;
  if (keys.some((k) => k.startsWith("draft:")))
    return `有改过但没保存的消息，${samePage ? "切换" : "离开"}会丢掉这些修改。继续吗？`;
  return samePage ? "当前文件有没保存的修改，切换会丢掉。继续吗？" : "文件有没保存的修改，离开会丢掉。继续吗？";
}

export function Layout() {
  const campaign = useCampaign();
  const navigate = useNavigate();
  const location = useLocation();
  const confirm = useConfirm();
  const overview = useOverview(campaign);
  const drafts = useDrafts(campaign);
  const campaigns = useCampaigns();

  // Unsaved edits: ask before any in-app navigation that would drop them...
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      dirty.any() &&
      (currentLocation.pathname !== nextLocation.pathname || currentLocation.search !== nextLocation.search),
  );
  useEffect(() => {
    if (blocker.state !== "blocked") return;
    void confirm({ message: leaveMessage(location, blocker.location), ok: "继续", focusCancel: true }).then((ok) =>
      ok ? blocker.proceed() : blocker.reset(),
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

  // (Block body: scrollTo returns a Promise in current Chrome, and an effect may only return a cleanup.)
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [location.pathname]);

  const view = location.pathname.split("/")[3] || "today";
  const names = campaigns.data?.campaigns.map((c) => c.name) ?? [];
  if (!names.includes(campaign)) names.unshift(campaign);
  const pending = (drafts.data ?? []).filter((d) => group(d) === "pending").length;
  const todos = overview.data?.todos.length ?? 0;
  const err = overview.error;

  return (
    <div className="app">
      <aside className="rail">
        <div className="brand">
          <div className="brand-seal" aria-hidden="true">准</div>
          <div>
            <b>外联工作台</b>
            <small>数据只在这台电脑上</small>
          </div>
        </div>
        <label className="campaign-pick">
          项目
          <select
            value={campaign}
            aria-label="项目"
            onChange={(e) => navigate(`/c/${encodeURIComponent(e.target.value)}/${view}`)}
          >
            {names.map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </label>
        <nav aria-label="页面">
          <NavLink to="today" className={navCls}>
            <span className="glyph" aria-hidden="true">今</span>今日
          </NavLink>
          <NavLink to="approve" className={navCls}>
            <span className="glyph" aria-hidden="true">准</span>待批准
            <span className={cx("badge", pending > 0 && "hot")}>{pending}</span>
          </NavLink>
          <NavLink to="leads" className={navCls}>
            <span className="glyph" aria-hidden="true">客</span>客户
            <span className="badge">{overview.data?.counts.leads ?? 0}</span>
          </NavLink>
          <NavLink to="settings" className={navCls}>
            <span className="glyph" aria-hidden="true">设</span>设置
            <span className="badge" hidden={!todos}>
              {todos}
            </span>
          </NavLink>
        </nav>
        <div className="rail-foot">
          <div>
            <span className={cx("dot", overview.isError && "off")} />
            <span>
              {overview.isError
                ? "连不上"
                : overview.dataUpdatedAt
                  ? `已同步 ${hms(new Date(overview.dataUpdatedAt))}`
                  : "连接中…"}
            </span>
          </div>
          <div>{overview.data?.path}</div>
        </div>
      </aside>
      <main>
        {overview.isError && (
          <div className="banner" role="alert">
            {err instanceof ApiError
              ? `出错了：${err.message}`
              : "连不上工作台服务。在终端运行 bin/outreach serve 后刷新。"}
          </div>
        )}
        <Fragment key={campaign}>
          <Outlet />
        </Fragment>
      </main>
    </div>
  );
}

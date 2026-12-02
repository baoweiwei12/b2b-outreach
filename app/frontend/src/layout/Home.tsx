import { Navigate, useRouteError } from "react-router";
import { ApiError } from "../api/client";
import { useCampaigns } from "../api/queries";

/** "/" goes to the first campaign's Today page. */
export function Home() {
  const q = useCampaigns();
  const first = q.data?.campaigns[0];
  if (first) return <Navigate to={`/c/${encodeURIComponent(first.name)}/today`} replace />;
  return (
    <main>
      {q.isError ? (
        <div className="banner" role="alert">
          {q.error instanceof ApiError
            ? `出错了：${q.error.message}`
            : "连不上工作台服务。在终端运行 bin/outreach serve 后刷新。"}
        </div>
      ) : q.data ? (
        <p className="empty">{q.data.root} 下面还没有项目。在 Claude Code 里说「新建 campaign」。</p>
      ) : (
        <p className="empty">连接中…</p>
      )}
    </main>
  );
}

export function RouteError() {
  const e = useRouteError();
  return (
    <main>
      <div className="banner" role="alert">
        页面出错了：{e instanceof Error ? e.message : String(e)}
      </div>
      <button type="button" className="btn" onClick={() => window.location.reload()}>
        刷新
      </button>
    </main>
  );
}

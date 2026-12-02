import type { ReactNode } from "react";
import { Navigate, useRouteError } from "react-router";
import { ApiError } from "../api/client";
import { useCampaigns } from "../api/queries";

function Splash({ children }: { children: ReactNode }) {
  return (
    <main className="splash">
      <div className="brand">
        <div className="brand-mark" aria-hidden="true">
          准
        </div>
        <span className="brand-name">外联工作台</span>
      </div>
      {children}
    </main>
  );
}

/** "/" goes to the first campaign's Today page, or to 报价单 when there is no campaign. */
export function Home() {
  const q = useCampaigns();
  const first = q.data?.campaigns[0];
  if (first) return <Navigate to={`/c/${encodeURIComponent(first.name)}/today`} replace />;
  if (q.data) return <Navigate to="/quotes" replace />;
  return (
    <Splash>
      {q.isError ? (
        <div className="banner" role="alert">
          {q.error instanceof ApiError
            ? `出错了：${q.error.message}`
            : "连不上工作台服务。请让 Claude 或 Codex 启动工作台（skill 里的 scripts/outreach serve），然后刷新。"}
        </div>
      ) : (
        <p className="subtle">连接中…</p>
      )}
    </Splash>
  );
}

export function RouteError() {
  const e = useRouteError();
  return (
    <Splash>
      <div className="banner" role="alert">
        页面出错了：{e instanceof Error ? e.message : String(e)}
      </div>
      <button type="button" className="btn" onClick={() => window.location.reload()}>
        刷新
      </button>
    </Splash>
  );
}

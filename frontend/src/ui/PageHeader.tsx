import type { ReactNode } from "react";
import { Link } from "react-router";
import { cx } from "../lib/format";
import { ChevronIcon } from "./icons";

/** The slim bar on top of every page: title and count, view tabs, actions on the right. */
export function PageHeader({
  title,
  count,
  sub,
  tabs,
  actions,
  back,
}: {
  title: string;
  count?: ReactNode;
  sub?: ReactNode;
  tabs?: ReactNode;
  actions?: ReactNode;
  /** A breadcrumb to the parent page, shown before the title. */
  back?: { to: string; label: string };
}) {
  return (
    <header className="page-header">
      <div className="page-title">
        {back && (
          <span className="crumb">
            <Link to={back.to}>{back.label}</Link>
            <ChevronIcon dir="right" size={12} />
          </span>
        )}
        <h1>{title}</h1>
        {count !== undefined && <span className="count tnum">{count}</span>}
        {sub && <span className="sub ellipsis">{sub}</span>}
      </div>
      {tabs}
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}

export type TabItem<K extends string> = { key: K; label: string; n?: number };

/** Pill toggles; the selected one is lifted onto surface-2. */
export function Tabs<K extends string>({
  items,
  value,
  onChange,
  label,
}: {
  items: TabItem<K>[];
  value: K;
  onChange: (k: K) => void;
  label: string;
}) {
  return (
    <div className="tabs" role="tablist" aria-label={label}>
      {items.map((t) => (
        <button
          key={t.key}
          type="button"
          role="tab"
          aria-selected={t.key === value}
          className={cx("tab", t.key === value && "on")}
          onClick={() => t.key !== value && onChange(t.key)}
        >
          {t.label}
          {t.n !== undefined && <span className="n tnum">{t.n}</span>}
        </button>
      ))}
    </div>
  );
}

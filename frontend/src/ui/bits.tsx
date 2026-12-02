import type { ReactNode } from "react";
import type { DraftOut } from "../api/types";
import { href } from "../lib/format";
import { channelLabel } from "../lib/labels";
import { DRAFT_ICON, DRAFT_LABEL, draftKind, leadIcon, type DraftKind } from "../lib/status";
import { ChannelIcon, StatusGlyph } from "./icons";

export function LeadStatusIcon({ s, labels, size }: { s: string; labels: Record<string, string>; size?: number }) {
  const [glyph, tone] = leadIcon(s);
  return <StatusGlyph glyph={glyph} tone={tone} size={size} title={labels[s] ?? s} />;
}

/** A lead status as a round pill with its glyph. */
export function StatusPill({ s, labels }: { s: string; labels: Record<string, string> }) {
  const [glyph, tone] = leadIcon(s);
  return (
    <span className="pill">
      <StatusGlyph glyph={glyph} tone={tone} size={12} />
      {labels[s] ?? s}
    </span>
  );
}

export function DraftStatusIcon({
  d,
  kind = draftKind(d),
  size,
  pop,
}: {
  d: DraftOut;
  kind?: DraftKind;
  size?: number;
  pop?: boolean;
}) {
  const [glyph, tone] = DRAFT_ICON[kind];
  // Keyed by kind so a change of state mounts a fresh glyph (and only then plays the pop).
  return <StatusGlyph key={kind} glyph={glyph} tone={tone} size={size} title={DRAFT_LABEL[kind]} pop={pop && kind === "approved"} />;
}

/** Channel icon plus its name. */
export function ChannelTag({ c, short }: { c: string; short?: boolean }) {
  return (
    <span className="tag" title={short ? channelLabel(c) : undefined}>
      <ChannelIcon c={c} size={14} />
      {short ? null : channelLabel(c)}
    </span>
  );
}

/** A contact value as an outside link when it is a safe http(s) URL, else plain text. */
export function ExtLink({ v, kind }: { v: string; kind: string }) {
  const h = href(v, kind);
  if (!h) return <>{v}</>;
  return (
    <a className="ext" href={h} target="_blank" rel="noopener noreferrer">
      {v}
      <span aria-hidden="true"> ↗</span>
    </a>
  );
}

export function Loading() {
  return <p className="empty">加载中…</p>;
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <b>{title}</b>
      {children}
    </div>
  );
}

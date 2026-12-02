import { href } from "../lib/format";
import { CH_G, channelLabel } from "../lib/labels";

export function Chip({ c }: { c: string }) {
  return (
    <span className="ch" data-g={CH_G[c] ?? "?"}>
      {channelLabel(c)}
    </span>
  );
}

export function StatusBadge({ s, labels }: { s: string; labels: Record<string, string> }) {
  return <span className={`st st-${s}`}>{labels[s] ?? s}</span>;
}

/** A contact value as an outside link when it is a safe http(s) URL, else plain text. */
export function ExtLink({ v, kind }: { v: string; kind: string }) {
  const h = href(v, kind);
  if (!h) return <>{v}</>;
  return (
    <a href={h} target="_blank" rel="noopener noreferrer">
      {v} ↗
    </a>
  );
}

/** The SVG filter that gives the 准 stamp its uneven ink edge (referenced as url(#ink) in the CSS). */
export function InkFilter() {
  return (
    <svg width="0" height="0" style={{ position: "absolute" }} aria-hidden="true">
      <filter id="ink">
        <feTurbulence type="fractalNoise" baseFrequency=".05" numOctaves={3} seed={7} />
        <feDisplacementMap in="SourceGraphic" scale={2.4} />
      </filter>
    </svg>
  );
}

export function Loading() {
  return <p className="empty">加载中…</p>;
}

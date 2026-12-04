/**
 * Inline SVG icons. Status glyphs follow Linear's workflow icons (dashed circle = backlog, empty
 * circle = to do, pie = in progress, check = done, x = closed, slash = skipped); colour comes from
 * the surrounding `tone-*` class through currentColor.
 */
import type { ReactNode, SVGProps } from "react";
import type { Glyph, Tone } from "../lib/status";
import { cx } from "../lib/format";

type IconProps = { size?: number; className?: string; title?: string };

function Svg({ size = 16, className, title, children, ...rest }: IconProps & SVGProps<SVGSVGElement> & { children: ReactNode }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      className={cx("ico", className)}
      role={title ? "img" : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
      {...rest}
    >
      {children}
    </svg>
  );
}

const DARK = "#0f1011";

/** A Linear-style status circle (14px by default). */
export function StatusGlyph({
  glyph,
  tone,
  size = 14,
  title,
  pop,
}: {
  glyph: Glyph;
  tone: Tone;
  size?: number;
  title?: string;
  /** Scale in once when it appears (an approval made in this visit). */
  pop?: boolean;
}) {
  let body: ReactNode;
  switch (glyph) {
    case "backlog":
      body = <circle cx="8" cy="8" r="6" stroke="currentColor" strokeWidth="1.5" strokeDasharray="1.6 1.9" />;
      break;
    case "todo":
      body = <circle cx="8" cy="8" r="6" stroke="currentColor" strokeWidth="1.5" />;
      break;
    case "half":
      body = (
        <>
          <circle cx="8" cy="8" r="6" stroke="currentColor" strokeWidth="1.5" />
          <path d="M8 4.5a3.5 3.5 0 0 1 0 7z" fill="currentColor" />
        </>
      );
      break;
    case "three":
      body = (
        <>
          <circle cx="8" cy="8" r="6" stroke="currentColor" strokeWidth="1.5" />
          <path d="M8 4.5a3.5 3.5 0 1 1-3.5 3.5H8z" fill="currentColor" />
        </>
      );
      break;
    case "ring":
      body = (
        <>
          <circle cx="8" cy="8" r="6" stroke="currentColor" strokeOpacity=".35" strokeWidth="1.5" />
          <path d="M8 2a6 6 0 1 1-5.2 9" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
        </>
      );
      break;
    case "full":
      body = (
        <>
          <circle cx="8" cy="8" r="6" stroke="currentColor" strokeWidth="1.5" />
          <circle cx="8" cy="8" r="3.5" fill="currentColor" />
        </>
      );
      break;
    case "reply":
      body = (
        <>
          <circle cx="8" cy="8" r="6.75" fill="currentColor" />
          <path
            d="M10.4 10.6V9.6A2.1 2.1 0 0 0 8.3 7.5H5.4m1.8-1.9L5.3 7.5l1.9 1.9"
            stroke={DARK}
            strokeWidth="1.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </>
      );
      break;
    case "check":
      body = (
        <>
          <circle cx="8" cy="8" r="6.75" fill="currentColor" />
          <path d="m5.2 8.2 1.9 1.9 3.7-3.8" stroke={DARK} strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
        </>
      );
      break;
    case "x":
      body = (
        <>
          <circle cx="8" cy="8" r="6.75" fill="currentColor" />
          <path d="m5.8 5.8 4.4 4.4m0-4.4-4.4 4.4" stroke={DARK} strokeWidth="1.5" strokeLinecap="round" />
        </>
      );
      break;
    case "slash":
      body = (
        <>
          <circle cx="8" cy="8" r="6" stroke="currentColor" strokeWidth="1.5" />
          <path d="M4 12 12 4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
        </>
      );
      break;
    case "alert":
      body = (
        <>
          <circle cx="8" cy="8" r="6.75" fill="currentColor" />
          <path d="M8 4.6v4" stroke={DARK} strokeWidth="1.6" strokeLinecap="round" />
          <circle cx="8" cy="11.1" r=".95" fill={DARK} />
        </>
      );
      break;
    case "clock":
      body = (
        <>
          <circle cx="8" cy="8" r="6" stroke="currentColor" strokeWidth="1.5" />
          <path d="M8 4.8V8l2.1 1.3" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
        </>
      );
      break;
  }
  return (
    <Svg size={size} title={title} className={cx(`tone-${tone}`, pop && "pop")}>
      {body}
    </Svg>
  );
}

// ---- navigation and actions ------------------------------------------------------------------

const stroke = { stroke: "currentColor", strokeWidth: 1.5, strokeLinecap: "round", strokeLinejoin: "round" } as const;

export const TodayIcon = (p: IconProps) => (
  <Svg {...p}>
    <rect x="2.25" y="3" width="11.5" height="10.75" rx="2.25" {...stroke} />
    <path d="M2.5 6.5h11M5.5 1.75v2.5M10.5 1.75v2.5" {...stroke} />
  </Svg>
);
export const InboxIcon = (p: IconProps) => (
  <Svg {...p}>
    <path d="M2.25 9.25h3l1 1.75h3.5l1-1.75h3" {...stroke} />
    <path d="M4.2 3h7.6l2 6.2v3.3a1.5 1.5 0 0 1-1.5 1.5H3.7a1.5 1.5 0 0 1-1.5-1.5V9.2z" {...stroke} />
  </Svg>
);
export const UsersIcon = (p: IconProps) => (
  <Svg {...p}>
    <circle cx="6" cy="5.75" r="2.5" {...stroke} />
    <path d="M1.75 13.25c.5-2.2 2.2-3.5 4.25-3.5s3.75 1.3 4.25 3.5" {...stroke} />
    <path d="M10.75 3.5a2.4 2.4 0 0 1 0 4.6M12 9.9c1.2.4 2 1.6 2.25 3.1" {...stroke} />
  </Svg>
);
export const SlidersIcon = (p: IconProps) => (
  <Svg {...p}>
    <path d="M2.5 4.5h6.5M12.5 4.5h1M2.5 11.5h1.5M7 11.5h6.5" {...stroke} />
    <circle cx="10.75" cy="4.5" r="1.75" {...stroke} />
    <circle cx="5.5" cy="11.5" r="1.75" {...stroke} />
  </Svg>
);
export const SearchIcon = (p: IconProps) => (
  <Svg {...p}>
    <circle cx="7" cy="7" r="4.5" {...stroke} />
    <path d="m10.5 10.5 3 3" {...stroke} />
  </Svg>
);
export const ChevronIcon = ({ dir = "down", ...p }: IconProps & { dir?: "down" | "right" | "left" }) => (
  <Svg {...p}>
    <path d={dir === "down" ? "m4.5 6.5 3.5 3.5 3.5-3.5" : dir === "right" ? "m6.5 4.5 3.5 3.5-3.5 3.5" : "M9.5 4.5 6 8l3.5 3.5"} {...stroke} />
  </Svg>
);
export const CloseIcon = (p: IconProps) => (
  <Svg {...p}>
    <path d="m4.5 4.5 7 7m0-7-7 7" {...stroke} />
  </Svg>
);
export const ArrowOutIcon = (p: IconProps) => (
  <Svg {...p}>
    <path d="M5 11 11 5M6 5h5v5" {...stroke} />
  </Svg>
);
export const ArrowInIcon = (p: IconProps) => (
  <Svg {...p}>
    <path d="M11 5 5 11m5 0H5V6" {...stroke} />
  </Svg>
);
export const PencilIcon = (p: IconProps) => (
  <Svg {...p}>
    <path d="m10.2 3.3 2.5 2.5-7 7H3.2v-2.5z" {...stroke} />
  </Svg>
);
export const DocIcon = (p: IconProps) => (
  <Svg {...p}>
    <path d="M4 1.75h5l3.25 3.25v8a1.25 1.25 0 0 1-1.25 1.25H4A1.25 1.25 0 0 1 2.75 13V3A1.25 1.25 0 0 1 4 1.75Z" {...stroke} />
    <path d="M8.75 1.75V5.25h3.5M5.5 8.5h5M5.5 11h3.5" {...stroke} />
  </Svg>
);
export const ErrorIcon = (p: IconProps) => (
  <Svg {...p}>
    <circle cx="8" cy="8" r="6.75" fill="currentColor" />
    <path d="M8 4.6v4" stroke={DARK} strokeWidth="1.6" strokeLinecap="round" />
    <circle cx="8" cy="11.1" r=".95" fill={DARK} />
  </Svg>
);
export const CheckIcon = (p: IconProps) => (
  <Svg {...p}>
    <path d="m3.5 8.5 3 3 6-6.5" {...stroke} />
  </Svg>
);
export const QuoteIcon = (p: IconProps) => (
  <Svg {...p}>
    <path d="M2.25 3.5v3.55c0 .4.16.78.44 1.06l5.2 5.2a1.25 1.25 0 0 0 1.77 0l3.56-3.56a1.25 1.25 0 0 0 0-1.77l-5.2-5.2a1.5 1.5 0 0 0-1.06-.44H3.5A1.25 1.25 0 0 0 2.25 3.5Z" {...stroke} />
    <circle cx="5.25" cy="5.25" r="1" fill="currentColor" />
  </Svg>
);
export const RefreshIcon = (p: IconProps) => (
  <Svg {...p}>
    <path d="M13.25 8a5.25 5.25 0 1 1-1.54-3.71M13.25 2.5v2.75H10.5" {...stroke} />
  </Svg>
);
export const CampaignIcon = (p: IconProps) => (
  <Svg {...p}>
    <path d="M2.25 4.25A1.5 1.5 0 0 1 3.75 2.75h2.5l1.5 1.5h4.5a1.5 1.5 0 0 1 1.5 1.5v6a1.5 1.5 0 0 1-1.5 1.5h-8.5a1.5 1.5 0 0 1-1.5-1.5z" {...stroke} />
  </Svg>
);
export const ChatIcon = (p: IconProps) => (
  <Svg {...p}>
    <path d="M3.75 2.75h8.5a1.5 1.5 0 0 1 1.5 1.5v5.5a1.5 1.5 0 0 1-1.5 1.5H7.5l-3 2.5v-2.5h-.75a1.5 1.5 0 0 1-1.5-1.5v-5.5a1.5 1.5 0 0 1 1.5-1.5Z" {...stroke} />
    <path d="M5.25 6h5.5M5.25 8.25h3.5" {...stroke} />
  </Svg>
);
export const CopyIcon = (p: IconProps) => (
  <Svg {...p}>
    <rect x="5.25" y="5.25" width="8.5" height="8.5" rx="1.75" {...stroke} />
    <path d="M10.75 5.25V3.75a1.5 1.5 0 0 0-1.5-1.5h-5.5a1.5 1.5 0 0 0-1.5 1.5v5.5a1.5 1.5 0 0 0 1.5 1.5h1.5" {...stroke} />
  </Svg>
);

// ---- channels ---------------------------------------------------------------------------------

export function ChannelIcon({ c, ...p }: IconProps & { c: string }) {
  switch (c) {
    case "instagram":
      return (
        <Svg {...p}>
          <rect x="2.25" y="2.25" width="11.5" height="11.5" rx="3.25" {...stroke} />
          <circle cx="8" cy="8" r="2.6" {...stroke} />
          <circle cx="11.4" cy="4.6" r=".8" fill="currentColor" />
        </Svg>
      );
    case "email":
      return (
        <Svg {...p}>
          <rect x="1.75" y="3.25" width="12.5" height="9.5" rx="1.75" {...stroke} />
          <path d="m2.5 4.5 5.5 4 5.5-4" {...stroke} />
        </Svg>
      );
    case "facebook":
      return (
        <Svg {...p}>
          <circle cx="8" cy="8" r="6.25" {...stroke} />
          <path d="M9.9 5.4H9a1.2 1.2 0 0 0-1.2 1.2v7.6M6.3 8.6h3.4" {...stroke} />
        </Svg>
      );
    case "linkedin":
      return (
        <Svg {...p}>
          <rect x="2.25" y="2.25" width="11.5" height="11.5" rx="2.25" {...stroke} />
          <path d="M5.4 7.2v3.6M8 10.8V7.2m0 1.5c0-.9.6-1.5 1.5-1.5s1.4.6 1.4 1.5v2.1" {...stroke} />
          <circle cx="5.4" cy="5.1" r=".8" fill="currentColor" />
        </Svg>
      );
    case "alibaba":
      // A speech bubble with a question: a buyer's inquiry.
      return (
        <Svg {...p}>
          <path d="M3.5 2.75h9a1.75 1.75 0 0 1 1.75 1.75v5.5A1.75 1.75 0 0 1 12.5 11.75H8l-3.25 2.5v-2.5H3.5A1.75 1.75 0 0 1 1.75 10V4.5A1.75 1.75 0 0 1 3.5 2.75Z" {...stroke} />
          <path d="M6.6 5.6a1.45 1.45 0 1 1 2 1.35c-.4.17-.6.45-.6.85v.2" {...stroke} />
          <circle cx="8" cy="9.6" r=".7" fill="currentColor" />
        </Svg>
      );
    default:
      return (
        <Svg {...p}>
          <circle cx="8" cy="8" r="5.5" {...stroke} />
        </Svg>
      );
  }
}

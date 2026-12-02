/** Which status glyph and colour each lead status and draft state gets. */
import type { DraftOut } from "../api/types";

export type Glyph =
  | "backlog" | "todo" | "half" | "three" | "ring" | "full" | "reply" | "check" | "x" | "slash" | "alert" | "clock";
export type Tone =
  | "gray" | "todo" | "yellow" | "blue" | "green" | "orange" | "red" | "lav" | "accent" | "success" | "warn";

/** Lead pipeline: backlog -> to do -> in progress -> done, closed ones as x / slash. */
export const LEAD_ICON: Record<string, [Glyph, Tone]> = {
  new: ["backlog", "gray"],
  qualified: ["todo", "todo"],
  drafted: ["half", "yellow"],
  approved: ["three", "lav"],
  contacted: ["ring", "blue"],
  replied: ["reply", "orange"],
  interested: ["full", "green"],
  won: ["check", "success"],
  not_interested: ["x", "gray"],
  do_not_contact: ["x", "red"],
  skipped: ["slash", "gray"],
};
export const leadIcon = (s: string): [Glyph, Tone] => LEAD_ICON[s] ?? ["todo", "gray"];

/** A draft as the user sees it. */
export type DraftKind = "pending" | "blocked" | "approved" | "stale" | "sent" | "skipped";

export function draftKind(d: DraftOut, blockers: readonly string[] = d.blockers): DraftKind {
  if (d.status === "sent") return "sent";
  if (d.status === "skipped") return "skipped";
  if (d.state === "ok") return "approved";
  if (d.status === "approved") return d.state === "blocked" || blockers.length ? "blocked" : "stale";
  return blockers.length ? "blocked" : "pending";
}

export const DRAFT_ICON: Record<DraftKind, [Glyph, Tone]> = {
  pending: ["todo", "todo"],
  blocked: ["alert", "warn"],
  approved: ["check", "accent"],
  stale: ["clock", "warn"],
  sent: ["check", "success"],
  skipped: ["slash", "gray"],
};

export const DRAFT_LABEL: Record<DraftKind, string> = {
  pending: "待批准",
  blocked: "还缺信息",
  approved: "已批准",
  stale: "要重新批准",
  sent: "已发送",
  skipped: "已跳过",
};

import type { DraftOut, Limits } from "../api/types";

export type Group = "pending" | "approved" | "sent" | "skipped";

/** The dirty-registry key of a draft with unsaved edits. */
export const draftKey = (campaign: string, id: string) => `draft:${campaign}:${id}`;

/** What the user is looking at: the server version an edit started from, and the edited text. */
export type Shown = Pick<DraftOut, "hash" | "text" | "subject">;
export type Edit = { base: Shown; text: string; subject: string };

export const DEFAULT_LIMITS: Limits = { linkedin_chars: 200, dm_words: 60, email_words: 120 };

export const GROUP_LABEL: Record<Group, string> = {
  pending: "待批准", approved: "今天已批准", sent: "已发送", skipped: "已跳过",
};

/**
 * Where a draft belongs on the page. Only `ok` (approved today, unchanged, nothing missing) counts
 * as approved; an approval from an earlier day or for different text is back to waiting.
 */
export function group(d: DraftOut): Group {
  if (d.status === "sent") return "sent";
  if (d.status === "skipped") return "skipped";
  if (d.state === "ok") return "approved";
  return "pending";
}

const chars = (s: string) => [...s].length;
/** The Alibaba.com reply box refuses anything shorter. */
const ALIBABA_MIN_CHARS = 10;

/** The live length counter: characters for a LinkedIn note, words for everything else. */
export function measure(channel: string, text: string, L: Limits) {
  if (channel === "linkedin") {
    const n = chars(text);
    return { n, limit: L.linkedin_chars, unit: "字符", over: n > L.linkedin_chars };
  }
  const t = text.trim();
  const n = t ? t.split(/\s+/).length : 0;
  const limit = channel === "email" || channel === "alibaba" ? L.email_words : L.dm_words;
  return { n, limit, unit: "词", over: n > limit };
}

/** Why a draft cannot be approved yet, worked out as the user types (same rules as the server). */
export function liveBlockers(channel: string, subject: string, text: string, recipient: string, L: Limits): string[] {
  const out: string[] = [];
  if (!text.trim()) out.push("正文是空的");
  if (!recipient.trim()) out.push("没有收件人");
  const ph = [...new Set((subject + "\n" + text).match(/\{[^{}\n]+\}/g) ?? [])].sort();
  if (ph.length) out.push("还有占位符没替换：" + ph.join(" "));
  if ((subject + text).includes("待补充")) out.push("含有「待补充」");
  if (channel === "email" && !subject.trim()) out.push("邮件没有主题");
  if (channel === "linkedin" && chars(text) > L.linkedin_chars)
    out.push(`LinkedIn 附言 ${chars(text)} 字符，超过 ${L.linkedin_chars}`);
  if (channel === "alibaba" && text.trim() && chars(text.trim()) < ALIBABA_MIN_CHARS)
    out.push(`国际站回复至少 ${ALIBABA_MIN_CHARS} 个字符`);
  return out;
}

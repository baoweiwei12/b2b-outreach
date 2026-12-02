/** Display labels, as on the old page. Lead status labels come from /api/meta when it has loaded. */

export const CHANNELS = ["instagram", "email", "facebook", "linkedin"] as const;

export const CH: Record<string, string> = { instagram: "Instagram", email: "邮件", facebook: "Facebook", linkedin: "LinkedIn" };
export const CH_G: Record<string, string> = { instagram: "IG", email: "@", facebook: "FB", linkedin: "in" };
export const KIND: Record<string, string> = { first: "首次", followup1: "跟进 1", followup2: "跟进 2", reply: "对方回复" };

export const ST_FALLBACK: Record<string, string> = {
  new: "新发现", qualified: "合格", skipped: "不合适", drafted: "已起草", approved: "已批准", contacted: "已联系",
  replied: "已回复", interested: "有意向", not_interested: "不感兴趣", do_not_contact: "勿再联系", won: "成交",
};
/** Order of the status chips and the status select (pipeline order, closed ones last). */
export const ST_ORDER = [
  "new", "qualified", "drafted", "approved", "contacted", "replied", "interested", "won",
  "not_interested", "do_not_contact", "skipped",
];
export const CLOSED_FALLBACK = ["not_interested", "do_not_contact"];

/** Which step a missing section blocks (the server's `blocks` text starts with one of these keys). */
const NEEDS: [string, string][] = [
  ["sourcing", "找客户"], ["qualifying", "筛选客户"], ["drafting", "写消息"], ["email", "发邮件"],
  ["replies", "回复客户时"], ["LinkedIn", "LinkedIn"], ["everything", "全部"],
];
export function needLabel(blocks: string): string {
  return NEEDS.find(([k]) => blocks.startsWith(k))?.[1] ?? blocks;
}

export const kindLabel = (k: string): string => KIND[k] ?? k;
export const channelLabel = (c: string): string => CH[c] ?? (c || "—");

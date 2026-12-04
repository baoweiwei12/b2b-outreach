const WEEK = "日一二三四五六";

/** "今天 14:05" for today, else "12-01 14:05" (time left out when it is midnight, i.e. a bare date). */
export function fmt(iso: string | null | undefined, today: string): string {
  if (!iso) return "";
  const [d = "", t = ""] = iso.split("T");
  const hm = t.slice(0, 5);
  if (d === today) return `今天 ${hm}`;
  return `${d.slice(5)}${hm && hm !== "00:00" ? " " + hm : ""}`;
}

/** "12月2日 星期三" */
export function cnDate(iso: string): string {
  const d = new Date(iso + "T12:00:00");
  if (Number.isNaN(d.getTime())) return iso;
  return `${d.getMonth() + 1}月${d.getDate()}日 星期${WEEK[d.getDay()]}`;
}

/** "14:05" from an ISO timestamp. */
export const hm = (iso: string | null | undefined): string => (iso ?? "").split("T")[1]?.slice(0, 5) ?? "";

export function hms(t: Date): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(t.getHours())}:${p(t.getMinutes())}:${p(t.getSeconds())}`;
}

/** A safe http(s) link for a contact value, or null when it should stay plain text. */
export function href(v: string, kind: string): string | null {
  if (!v) return null;
  if (kind === "instagram") {
    const handle = v.replace(/^@/, "").replace(/^.*instagram\.com\//, "").replace(/\/.*$/, "");
    return "https://www.instagram.com/" + encodeURIComponent(handle) + "/";
  }
  if (kind === "email") return null;
  if (kind === "alibaba") {
    // An inquiry number (询价单号) opens the whole conversation with that buyer.
    const n = v.match(/\d{6,}/)?.[0];
    return n ? `https://message.alibaba.com/message/maDetail.htm?imInquiryId=${n}` : null;
  }
  const u = /^https?:\/\//i.test(v) ? v : "https://" + v;
  try {
    const x = new URL(u);
    return /^https?:$/.test(x.protocol) ? x.href : null;
  } catch {
    return null;
  }
}

export const cx = (...xs: (string | false | null | undefined)[]): string => xs.filter(Boolean).join(" ");

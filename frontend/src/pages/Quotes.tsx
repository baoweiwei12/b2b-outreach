/**
 * 报价单: the quote runs the 1688-sourcing skill made. The list shows each run; a run's page shows its
 * items with supplier and quoted prices, lets the user take items out or back in, rebuild the two
 * workbooks with another markup / rate / currency / customer, and open them. Prices shown are the
 * ones the quote command wrote into the files, never computed here.
 */
import { useQueryClient } from "@tanstack/react-query";
import { Fragment, useState, type FormEvent, type MouseEvent } from "react";
import { Link, useParams } from "react-router";
import { errMsg } from "../api/client";
import { putQuote, quoteActions, useQuote, useQuotes } from "../api/queries";
import type { QuoteBuildInfo, QuoteDetail, QuoteItem, QuoteSummary, QuoteTarget, QuoteTier } from "../api/types";
import { cx, fmt } from "../lib/format";
import { Empty, Loading } from "../ui/bits";
import { CampaignIcon, ChevronIcon, DocIcon, RefreshIcon, StatusGlyph } from "../ui/icons";
import { PageHeader } from "../ui/PageHeader";
import { useToast } from "../ui/Toast";

/** The currencies quote.py has a symbol for; any other three-letter code also works. */
const CURRENCIES = ["USD", "EUR", "GBP", "AUD", "CAD", "SGD", "HKD"];
const EXAMPLE = "帮我在 1688 找 20-30 元的女士手提包，整理成报价单";

const n = (x: number) => x.toLocaleString("en-US");

function today(): string {
  const d = new Date();
  const p = (x: number) => String(x).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

/** "¥20–30" from the search's price bounds. */
function searchRange(r: QuoteSummary): string {
  if (r.price_min && r.price_max) return `¥${r.price_min}–${r.price_max}`;
  if (r.price_min) return `¥${r.price_min} 起`;
  return r.price_max ? `¥${r.price_max} 以内` : "";
}

/** "¥20.50–29.50", "$3.97", or "—". */
function priceSpan(sym: string, lo: string | null | undefined, hi: string | null | undefined): string {
  if (!lo) return "—";
  return !hi || hi === lo ? `${sym}${lo}` : `${sym}${lo}–${hi}`;
}

/** Quantity ranges of a price ladder: "1–199", "200–1,999", "≥2,000". */
function tierRanges(tiers: QuoteTier[]): string[] {
  return tiers.map((t, k) => {
    const next = tiers[k + 1];
    if (!next) return `≥${n(t.min_qty)}`;
    const hi = next.min_qty - 1;
    return hi === t.min_qty ? n(t.min_qty) : `${n(t.min_qty)}–${n(hi)}`;
  });
}

function RunState({ r }: { r: QuoteSummary }) {
  if (r.problem)
    return (
      <span className="qstate bad" title={r.problem}>
        <StatusGlyph glyph="alert" tone="red" size={12} />
        读不了
      </span>
    );
  if (!r.built) return <span className="qstate">还没生成</span>;
  if (r.stale)
    return (
      <span className="qstate warn">
        <StatusGlyph glyph="alert" tone="warn" size={12} />
        有改动没生成
      </span>
    );
  return (
    <span className="qstate">
      <StatusGlyph glyph="check" tone="success" size={12} />
      {fmt(r.built.built_at, today())}
    </span>
  );
}

// ---- the list ----------------------------------------------------------------------------------

export function QuotesPage() {
  const q = useQuotes();
  const runs = q.data?.runs ?? [];
  return (
    <>
      <PageHeader title="报价单" count={q.data ? runs.length : undefined} />
      <div className="page-body quotes">
        {q.isPending ? (
          <Loading />
        ) : runs.length ? (
          <ul className="qlist">
            {runs.map((r) => (
              <li key={r.name}>
                <Link className="qrow" to={`/quotes/${encodeURIComponent(r.name)}`}>
                  <span className="qrow-main">
                    <span className="qrow-title ellipsis">
                      {r.query}
                      <span className="faint"> {searchRange(r)}</span>
                    </span>
                    <span className="qrow-meta ellipsis">
                      {r.searched_at && `${r.searched_at.slice(5)} 搜索 · `}
                      {r.count} 款{r.excluded ? ` · 去掉 ${r.excluded}` : ""}
                      {r.built?.customer ? ` · ${r.built.customer}` : ""}
                    </span>
                  </span>
                  <span className="qrow-num qrow-cost">
                    <span className="lbl">起批价</span>
                    <span className="tnum">{priceSpan("¥", r.moq_min, r.moq_max)}</span>
                  </span>
                  <span className="qrow-num">
                    <span className="lbl">{r.built ? `报价 · 加价 ${r.built.markup}% · 汇率 ${r.built.rate}` : "报价"}</span>
                    <span className="tnum">{r.built ? priceSpan(r.built.symbol, r.sell_min, r.sell_max) : "—"}</span>
                  </span>
                  <RunState r={r} />
                  <ChevronIcon dir="right" size={14} className="qrow-go" />
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <Empty title="还没有报价单">
            对助手说「{EXAMPLE}」，做好的报价单会出现在这里。
          </Empty>
        )}
        {q.data && (
          <p className="hint quotes-root">
            文件在 <span className="mono">{q.data.root}</span>，每份报价单一个文件夹。
          </p>
        )}
      </div>
    </>
  );
}

// ---- one run -----------------------------------------------------------------------------------

export function QuotePage() {
  const name = useParams().run ?? "";
  const q = useQuote(name);
  const qc = useQueryClient();
  const toast = useToast();
  const [expanded, setExpanded] = useState<ReadonlySet<string>>(() => new Set());
  const [busy, setBusy] = useState("");
  const d = q.data;
  const back = { to: "/quotes", label: "报价单" };

  if (!d)
    return (
      <>
        <PageHeader title={name} back={back} />
        {q.isError ? (
          <Empty title="打不开这份报价单">
            {errMsg(q.error)}
            <br />
            <Link className="ext" to="/quotes">
              回到报价单列表
            </Link>
          </Empty>
        ) : (
          <Loading />
        )}
      </>
    );

  const built = d.built;
  const sym = built?.symbol ?? "$";
  const kept = d.items.filter((i) => !i.excluded);
  const out = d.items.filter((i) => i.excluded);

  const open = async (target: QuoteTarget) => {
    try {
      await quoteActions.open(d.name, target);
    } catch (e) {
      toast(errMsg(e), true);
    }
  };
  const toggleOut = async (i: QuoteItem) => {
    setBusy(i.offer_id);
    try {
      await putQuote(qc, await quoteActions.exclude(d.name, i.offer_id, !i.excluded));
      toast(i.excluded ? "已加回。重新生成后写进文件" : "已去掉。重新生成后从文件里拿掉");
    } catch (e) {
      toast(errMsg(e), true);
    } finally {
      setBusy("");
    }
  };
  const toggleOpen = (id: string) =>
    setExpanded((s) => {
      const next = new Set(s);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const table = (items: QuoteItem[]) => (
    <div className="qtable-wrap">
      <table className="qtable">
        <thead>
          <tr>
            <th className="c-no">#</th>
            <th className="c-photo">
              <span className="sr-only">图</span>
            </th>
            <th>商品</th>
            <th className="c-num c-moq">起批</th>
            <th className="c-num">采购价</th>
            <th className="c-num">报价</th>
            <th className="c-shop">店铺</th>
            <th className="c-act">
              <span className="sr-only">操作</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((i) => (
            <ItemRows
              key={i.offer_id}
              run={d.name}
              i={i}
              sym={sym}
              open={expanded.has(i.offer_id)}
              busy={busy === i.offer_id}
              onOpen={() => toggleOpen(i.offer_id)}
              onToggleOut={() => void toggleOut(i)}
            />
          ))}
        </tbody>
      </table>
    </div>
  );

  return (
    <>
      <PageHeader
        title={d.query}
        back={back}
        sub={`${searchRange(d)}${d.searched_at ? ` · ${d.searched_at} 搜索` : ""} · ${d.count} 款`}
        actions={
          <>
            <button
              type="button"
              className="btn btn-sm"
              disabled={!built?.customer_exists}
              title={built?.customer_file ? `${built.customer_file}（发给客户的这份）` : "还没生成"}
              onClick={() => void open("customer")}
            >
              <DocIcon size={14} />
              打开客户版
            </button>
            <button
              type="button"
              className="btn btn-sm btn-ghost"
              disabled={!built?.internal_exists}
              title={built?.internal_file ? `${built.internal_file}（只给自己看）` : "还没生成"}
              onClick={() => void open("internal")}
            >
              内部版
            </button>
            <button
              type="button"
              className="btn btn-sm btn-ghost btn-icon"
              aria-label="打开文件夹"
              title={d.path}
              onClick={() => void open("folder")}
            >
              <CampaignIcon size={14} />
            </button>
          </>
        }
      />
      {/* Remounts when a build lands (here or by the agent), so the form shows what the files hold. */}
      <BuildBar key={built?.built_at ?? "none"} d={d} />
      <div className="page-body quote-body">
        {d.problem && (
          <div className="banner" role="alert">
            {d.problem}
          </div>
        )}
        {kept.length > 0 && table(kept)}
        {out.length > 0 && (
          <section className="qout" aria-labelledby="qout-h">
            <h2 className="block-title" id="qout-h">
              已去掉 <span className="n tnum">{out.length}</span>
            </h2>
            {table(out)}
          </section>
        )}
      </div>
    </>
  );
}

function ItemRows({
  run,
  i,
  sym,
  open,
  busy,
  onOpen,
  onToggleOut,
}: {
  run: string;
  i: QuoteItem;
  sym: string;
  open: boolean;
  busy: boolean;
  onOpen: () => void;
  onToggleOut: () => void;
}) {
  const first = i.tiers[0];
  const quality = i.ratings["品质体验"];
  const stop = (fn: () => void) => (e: MouseEvent) => {
    e.stopPropagation();
    fn();
  };
  return (
    <Fragment>
      <tr className={cx("qitem", open && "open", i.excluded && "out")} onClick={onOpen}>
        <td className="c-no">
          <button type="button" className="qexp" aria-expanded={open} aria-label="详情" onClick={stop(onOpen)}>
            <ChevronIcon dir={open ? "down" : "right"} size={12} />
            <span className="tnum">{i.no ?? "·"}</span>
          </button>
        </td>
        <td className="c-photo">
          {i.photo ? (
            <img
              className="qphoto"
              src={`/api/quotes/${encodeURIComponent(run)}/photos/${i.offer_id}`}
              alt=""
              loading="lazy"
              width={44}
              height={44}
            />
          ) : (
            <span className="qphoto none" aria-hidden="true" />
          )}
        </td>
        <td className="c-name">
          <div className="qname ellipsis">{i.name_en || <span className="faint">没有英文名</span>}</div>
          <div className="qzh ellipsis" title={i.title}>
            {i.title}
          </div>
        </td>
        <td className="c-num c-moq">
          <span className="tnum">{n(i.moq)}</span> <span className="faint">{i.unit}</span>
        </td>
        <td className="c-num tnum">{first ? `¥${first.cny}` : "—"}</td>
        <td className="c-num tnum strong">{first?.sell ? `${sym}${first.sell}` : "—"}</td>
        <td className="c-shop">
          <div className="ellipsis" title={i.shop}>
            {i.shop}
          </div>
          {quality && <div className="qzh">品质 {quality}</div>}
        </td>
        <td className="c-act">
          <button type="button" className="btn btn-sm btn-ghost" disabled={busy} onClick={stop(onToggleOut)}>
            {i.excluded ? "加回" : "去掉"}
          </button>
        </td>
      </tr>
      {open && (
        <tr className={cx("qmore", i.excluded && "out")}>
          <td colSpan={8}>
            <ItemDetail i={i} sym={sym} />
          </td>
        </tr>
      )}
    </Fragment>
  );
}

function ItemDetail({ i, sym }: { i: QuoteItem; sym: string }) {
  const ranges = tierRanges(i.tiers);
  const both = (zh: string, en: string) => (zh && en && zh !== en ? `${zh} · ${en}` : zh || en);
  const rows: [string, string][] = [
    ["材质", both(i.material, i.material_en)],
    ["尺寸", i.size_cm ? `${i.size_cm} cm` : ""],
    ["颜色", both(i.colors, i.colors_en)],
    ["重量", i.weight_g ? `${i.weight_g} g` : ""],
    ["销量", i.sales],
    ["运费 / 发货", i.shipping],
    ["服务", i.tags.join("、")],
    ["店铺评分", Object.entries(i.ratings).map(([k, v]) => `${k} ${v}`).join(" · ")],
    ["备注", i.notes],
  ];
  return (
    <div className="qdetail">
      <div className="qladder">
        <h3 className="eyebrow">价格阶梯</h3>
        <table>
          <thead>
            <tr>
              <th>数量（{i.unit}）</th>
              <th className="c-num">采购价</th>
              <th className="c-num">报价</th>
            </tr>
          </thead>
          <tbody>
            {i.tiers.map((t, k) => (
              <tr key={t.min_qty}>
                <td className="tnum">{ranges[k]}</td>
                <td className="c-num tnum">¥{t.cny}</td>
                <td className="c-num tnum">{t.sell ? `${sym}${t.sell}` : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {i.url && (
          <a className="ext qlink" href={i.url} target="_blank" rel="noopener noreferrer">
            在 1688 打开<span aria-hidden="true"> ↗</span>
          </a>
        )}
      </div>
      <dl className="props">
        {rows
          .filter(([, v]) => v)
          .map(([k, v]) => (
            <Fragment key={k}>
              <dt>{k}</dt>
              <dd>{v}</dd>
            </Fragment>
          ))}
      </dl>
    </div>
  );
}

// ---- rebuild -----------------------------------------------------------------------------------

function BuildBar({ d }: { d: QuoteDetail }) {
  const b: QuoteBuildInfo | null | undefined = d.built;
  const qc = useQueryClient();
  const toast = useToast();
  // Markup and rate start empty on a run never built: they are asked for every time, never guessed.
  const [markup, setMarkup] = useState(b?.markup ?? "");
  const [rate, setRate] = useState(b?.rate ?? "");
  const [currency, setCurrency] = useState(b?.currency ?? "USD");
  const [customer, setCustomer] = useState(b?.customer ?? "");
  const [images, setImages] = useState(b ? b.images : true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");

  const changed =
    !b ||
    markup.trim() !== b.markup ||
    rate.trim() !== b.rate ||
    currency !== b.currency ||
    customer.trim() !== b.customer ||
    images !== b.images;
  const filled = markup.trim() !== "" && rate.trim() !== "";
  const currencies = CURRENCIES.includes(currency) ? CURRENCIES : [currency, ...CURRENCIES];

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (running || !filled || !d.tool) return;
    setRunning(true);
    setError("");
    try {
      const next = await quoteActions.build(d.name, { markup, rate, currency, customer, images });
      await putQuote(qc, next);
      toast(`已重新生成 ${next.built?.customer_file ?? ""}`);
    } catch (err) {
      setError(errMsg(err));
    } finally {
      setRunning(false);
    }
  };

  let note;
  if (running) note = <span>正在生成{images ? "，第一次下载商品图要几十秒" : ""}…</span>;
  else if (!d.tool)
    note = <span className="tone-warn">这台电脑上没找到 quote 命令，这里只能查看。请更新插件，或让助手生成。</span>;
  else if (!b) note = <span>还没生成过。填好加价和汇率，点「重新生成」。</span>;
  else if (d.stale) note = <span className="tone-warn">去掉或加回了商品，文件还是旧的。点「重新生成」更新。</span>;
  else if (changed) note = <span className="tone-warn">改了设置，点「重新生成」后才写进文件。</span>;
  else
    note = (
      <span>
        {fmt(b.built_at, today())} 生成 · <span className="mono">{b.customer_file}</span>
        <span className="faint"> · 报价 = 采购价 × (1 + 加价%) ÷ 汇率，四舍五入到分</span>
      </span>
    );

  return (
    <form className="buildbar" onSubmit={(e) => void submit(e)} aria-label="重新生成报价单">
      <div className="bfields">
        <label className="bfield">
          <span className="blabel">加价</span>
          <input
            className="input"
            inputMode="decimal"
            value={markup}
            placeholder="30"
            onChange={(e) => setMarkup(e.target.value)}
            disabled={running}
            required
          />
          <span className="bunit">%</span>
        </label>
        <label className="bfield">
          <span className="blabel">汇率</span>
          <span className="bunit">1 {currency} =</span>
          <input
            className="input"
            inputMode="decimal"
            value={rate}
            placeholder="7.2"
            onChange={(e) => setRate(e.target.value)}
            disabled={running}
            required
          />
          <span className="bunit">元</span>
        </label>
        <label className="bfield">
          <span className="blabel">币种</span>
          <select className="input" value={currency} onChange={(e) => setCurrency(e.target.value)} disabled={running}>
            {currencies.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </label>
        <label className="bfield bcustomer">
          <span className="blabel">客户</span>
          <input
            className="input"
            value={customer}
            maxLength={80}
            placeholder="英文名称，可不填"
            onChange={(e) => setCustomer(e.target.value)}
            disabled={running}
          />
        </label>
        <label className="bcheck">
          <input type="checkbox" checked={images} onChange={(e) => setImages(e.target.checked)} disabled={running} />
          商品图
        </label>
        <button
          type="submit"
          className={cx("btn btn-sm", (changed || d.stale) && "btn-primary")}
          disabled={running || !filled || !d.tool}
        >
          <RefreshIcon size={14} className={cx(running && "spin")} />
          {running ? "生成中…" : "重新生成"}
        </button>
      </div>
      <div className="bnote" role="status">
        {note}
      </div>
      {error && (
        <pre className="berror" role="alert">
          {error}
        </pre>
      )}
    </form>
  );
}

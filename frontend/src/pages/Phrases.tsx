import { useEffect, useRef, useState } from "react";
import { phraseGroups, type Phrase } from "../lib/phrases";
import { cx } from "../lib/format";
import { useCampaign } from "../lib/hooks";
import { copyText, MOD } from "../lib/ui";
import { CheckIcon, CopyIcon } from "../ui/icons";
import { PageHeader } from "../ui/PageHeader";
import { useToast } from "../ui/Toast";

/** 常用语句: click a row to copy it, then paste it to Claude Code or Codex. Read-only. */
export function PhrasesPage() {
  const c = useCampaign();
  const toast = useToast();
  const [copied, setCopied] = useState("");
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  const copy = async (p: Phrase) => {
    if (!(await copyText(p.text))) {
      toast("浏览器没让复制。请手动选中这句话复制。", true);
      return;
    }
    setCopied(p.id);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setCopied(""), 1600);
    toast(`已复制：${p.text}`);
  };

  return (
    <>
      <PageHeader title="常用语句" sub="点一下复制，粘贴给 Claude Code 或 Codex" />
      <div className="page-body phrases">
        {phraseGroups(c).map((g) => (
          <section key={g.title} className="block" aria-label={g.title}>
            <h2 className="block-title">{g.title}</h2>
            <ul className="inbox">
              {g.items.map((p) => {
                const done = copied === p.id;
                return (
                  <li key={p.id}>
                    <button type="button" className="irow prow" onClick={() => void copy(p)} aria-label={`复制「${p.text}」`}>
                      <span className="irow-main">
                        <span className="irow-title prow-text">{p.text}</span>
                        <span className="irow-meta">{p.what}</span>
                      </span>
                      <span className={cx("prow-copy", done && "done")} aria-hidden="true">
                        {done ? <CheckIcon size={14} /> : <CopyIcon size={14} />}
                        {done ? "已复制" : "复制"}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </section>
        ))}
        <p className="hint">
          语句里已经填好当前项目 <span className="mono">{c}</span>，在左上角切换项目后会跟着变。也可以按 <kbd>{MOD}K</kbd> 搜索语句，回车直接复制。
        </p>
      </div>
    </>
  );
}

import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { errMsg, isConflict } from "../api/client";
import { fetchDoc, keys, saveDoc, useDoc, useOverview } from "../api/queries";
import { DOCS, toDoc, type DocName, type DocOut } from "../api/types";
import { useDirtyFlag } from "../lib/dirty";
import { cx } from "../lib/format";
import { useCampaign } from "../lib/hooks";
import { needLabel } from "../lib/labels";
import { MOD } from "../lib/ui";
import { Empty } from "../ui/bits";
import { StatusGlyph } from "../ui/icons";
import { PageHeader, Tabs } from "../ui/PageHeader";
import { useToast } from "../ui/Toast";

export function SettingsPage() {
  const c = useCampaign();
  const [params, setParams] = useSearchParams();
  const name = toDoc(params.get("doc"));
  const section = params.get("s");
  const ov = useOverview(c).data;
  const todos = ov?.todos ?? [];

  const go = (doc: DocName, s?: string) => {
    const next = new URLSearchParams();
    if (doc !== "campaign.md") next.set("doc", doc);
    if (s) next.set("s", s);
    setParams(next);
  };

  return (
    <>
      <PageHeader title="设置" sub={c} />
      <div className="page-body settings">
        <aside className="todo-col" aria-labelledby="todo-h">
          <h2 className="block-title" id="todo-h">
            还缺的信息 <span className="n tnum">{todos.length || ""}</span>
          </h2>
          {todos.length ? (
            <ul className="todos">
              {todos.map((t, i) => (
                <li key={i}>
                  <button type="button" className="todo" onClick={() => go(toDoc(t.doc), t.section)}>
                    <StatusGlyph glyph="alert" tone="warn" />
                    <span className="todo-main">
                      <span className="todo-title">{t.section || t.doc}</span>
                      <span className="todo-meta">
                        <span className="mono">{t.doc}</span> · 影响：{needLabel(t.blocks)}
                      </span>
                      {t.lines.length > 0 && <span className="todo-lines">{t.lines.slice(0, 2).join("  ")}</span>}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <Empty title="都填好了" />
          )}
          <p className="hint">
            这里改的就是项目文件夹里的 campaign.md 和 playbook.md 本身。写消息只会用这两份文件里写到的信息；标了「待补充」的地方，用到它的那一步不会开始。
          </p>
        </aside>
        <DocEditor
          key={`${c}/${name}`}
          campaign={c}
          name={name}
          section={section}
          onSwitch={(d) => go(d)}
          onJumped={() => {
            setParams(
              (p) => {
                const n = new URLSearchParams(p);
                n.delete("s");
                return n;
              },
              { replace: true },
            );
          }}
        />
      </div>
    </>
  );
}

/** How far down the textarea's content `pos` starts, wrapped lines included (measured on a copy). */
function offsetOf(ta: HTMLTextAreaElement, pos: number): number {
  const cs = getComputedStyle(ta);
  const m = document.createElement("div");
  Object.assign(m.style, {
    position: "absolute",
    visibility: "hidden",
    boxSizing: "border-box",
    width: `${ta.clientWidth}px`,
    padding: `${cs.paddingTop} ${cs.paddingRight} 0 ${cs.paddingLeft}`,
    fontFamily: cs.fontFamily,
    fontSize: cs.fontSize,
    fontWeight: cs.fontWeight,
    lineHeight: cs.lineHeight,
    letterSpacing: cs.letterSpacing,
    tabSize: cs.tabSize,
    whiteSpace: "pre-wrap",
    overflowWrap: cs.overflowWrap,
    wordBreak: cs.wordBreak,
  });
  m.textContent = ta.value.slice(0, pos);
  document.body.append(m);
  const h = m.scrollHeight;
  m.remove();
  return h;
}

/** Put the caret on the heading (or line) that names `section` and scroll it into view. */
function jumpTo(ta: HTMLTextAreaElement, section: string): boolean {
  const lines = ta.value.split("\n");
  let at = lines.findIndex((l) => /^#+\s/.test(l) && l.includes(section));
  if (at < 0) at = lines.findIndex((l) => l.includes(section));
  if (at < 0) return false;
  const start = lines.slice(0, at).reduce((n, l) => n + l.length + 1, 0);
  const headEnd = start + (lines[at]?.length ?? 0);
  // Select the section's first 待补充 so typing fills it in; else put the caret after the heading.
  const next = lines.findIndex((l, i) => i > at && /^#+\s/.test(l));
  const end = next < 0 ? ta.value.length : lines.slice(0, next).reduce((n, l) => n + l.length + 1, 0);
  const todo = ta.value.indexOf("待补充", headEnd);
  ta.focus({ preventScroll: true });
  if (todo >= 0 && todo < end) ta.setSelectionRange(todo, todo + 3);
  else ta.setSelectionRange(headEnd, headEnd);
  ta.scrollTop = Math.max(0, offsetOf(ta, start) - 48);
  // On a phone the page itself scrolls: bring the editor (and its save bar) up under the top bar.
  if (window.matchMedia("(max-width: 767px)").matches) {
    const col = ta.closest(".doc-col") ?? ta;
    const bar = document.querySelector(".sidebar")?.getBoundingClientRect().height ?? 0;
    window.scrollTo({ top: window.scrollY + col.getBoundingClientRect().top - bar });
  }
  return true;
}

function DocEditor({
  campaign,
  name,
  section,
  onSwitch,
  onJumped,
}: {
  campaign: string;
  name: DocName;
  section: string | null;
  onSwitch: (d: DocName) => void;
  onJumped: () => void;
}) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useDoc(campaign, name);
  const ta = useRef<HTMLTextAreaElement>(null);
  // `base` is the version the editor was loaded from; saving fails (409) if the file changed since.
  const [base, setBase] = useState<DocOut | null>(null);
  const [text, setText] = useState("");
  const [saving, setSaving] = useState(false);
  const isDirty = base !== null && text !== base.text;

  const server = q.data;
  if (server && (base === null || (server.version !== base.version && !isDirty))) {
    setBase(server);
    setText(server.text);
  }
  useDirtyFlag(`doc:${campaign}:${name}`, isDirty);

  // ?s=<section> (from a todo): jump there once the text is in.
  useEffect(() => {
    if (!section || !base || !ta.current) return;
    jumpTo(ta.current, section);
    onJumped();
  }, [section, base !== null]);

  async function save() {
    if (!base || saving) return;
    if (text === base.text) return;
    setSaving(true);
    const sent = text;
    try {
      const out = await saveDoc(campaign, name, { text: sent, version: base.version });
      setBase(out);
      setText((cur) => (cur === sent ? out.text : cur));
      qc.setQueryData(keys.doc(campaign, name), out);
      toast(`${name} 已保存`);
      void qc.invalidateQueries({ queryKey: keys.overview(campaign) });
    } catch (e) {
      toast(errMsg(e), true);
      if (isConflict(e)) {
        // Someone (usually Claude) changed the file: show the new version; the edits have to be redone.
        const now = await qc.fetchQuery({ queryKey: keys.doc(campaign, name), queryFn: () => fetchDoc(campaign, name), staleTime: 0 });
        setBase(now);
        setText(now.text);
      }
    } finally {
      setSaving(false);
    }
  }

  // ⌘S / Ctrl+S saves.
  const saveRef = useRef(save);
  useLayoutEffect(() => {
    saveRef.current = save;
  });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && !e.altKey && e.key.toLowerCase() === "s") {
        e.preventDefault();
        void saveRef.current();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <section className="doc-col" aria-label="文件">
      <div className="doc-bar">
        <Tabs
          label="文件"
          value={name}
          onChange={onSwitch}
          items={DOCS.map((d) => ({ key: d, label: d }))}
        />
        <span className={cx("save-state", isDirty && "dirty")}>
          {!base ? (q.isError ? errMsg(q.error) : "加载中…") : isDirty ? "有未保存的修改" : "已保存"}
        </span>
        <button type="button" className="btn btn-primary btn-sm" disabled={!base || saving || !isDirty} onClick={() => void save()}>
          保存
          <kbd aria-hidden="true">{MOD}S</kbd>
        </button>
      </div>
      <textarea
        ref={ta}
        className="editor"
        spellCheck={false}
        aria-label={name}
        value={text}
        readOnly={!base}
        onChange={(e) => setText(e.target.value)}
      />
    </section>
  );
}

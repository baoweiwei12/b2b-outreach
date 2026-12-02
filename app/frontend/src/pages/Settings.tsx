import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { errMsg, isConflict } from "../api/client";
import { fetchDoc, keys, saveDoc, useDoc, useOverview } from "../api/queries";
import { DOCS, type DocName, type DocOut } from "../api/types";
import { useDirtyFlag } from "../lib/dirty";
import { cx } from "../lib/format";
import { useCampaign } from "../lib/hooks";
import { needLabel } from "../lib/labels";
import { useToast } from "../ui/Toast";

const toDoc = (v: string | null): DocName => (v === "playbook.md" ? "playbook.md" : "campaign.md");

export function SettingsPage() {
  const c = useCampaign();
  const [params, setParams] = useSearchParams();
  const name = toDoc(params.get("doc"));
  const ov = useOverview(c).data;
  const todos = ov?.todos ?? [];

  return (
    <>
      <header className="head">
        <div>
          <div className="kicker">Settings · {c}</div>
          <h1>设置</h1>
          <p className="sub">
            这里改的就是项目文件夹里的 campaign.md 和 playbook.md 本身。写消息只会用这两份文件里写到的信息。
          </p>
        </div>
      </header>
      <section className="cols">
        {DOCS.map((doc) => {
          const mine = todos.filter((t) => t.doc === doc);
          return (
            <div className="panel" key={doc}>
              <h2>
                {doc === "campaign.md" ? "项目信息" : "话术"} <span className="mono hint">{doc}</span>
              </h2>
              {mine.length ? (
                <ul className="list">
                  {mine.map((t, i) => (
                    <li key={i} className="todo">
                      <span className="grow">
                        <b>{t.section}</b>
                        <br />
                        <span className="meta">{t.lines.slice(0, 2).join("  ")}</span>
                      </span>
                      <span className="need">影响：{needLabel(t.blocks)}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="empty">没有待补充的内容。</p>
              )}
            </div>
          );
        })}
      </section>
      <DocEditor
        key={`${c}/${name}`}
        campaign={c}
        name={name}
        onSwitch={(d) => setParams(d === "campaign.md" ? {} : { doc: d })}
      />
    </>
  );
}

function DocEditor({ campaign, name, onSwitch }: { campaign: string; name: DocName; onSwitch: (d: DocName) => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useDoc(campaign, name);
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

  async function save() {
    if (!base || saving) return;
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

  // Cmd/Ctrl+S saves.
  const saveRef = useRef(save);
  useLayoutEffect(() => {
    saveRef.current = save;
  });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        void saveRef.current();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <>
      <div className="doc-tabs">
        <div className="seg" role="tablist" aria-label="文件">
          {DOCS.map((d) => (
            <button
              key={d}
              type="button"
              role="tab"
              aria-selected={d === name}
              className={d === name ? "on" : undefined}
              onClick={() => d !== name && onSwitch(d)}
            >
              {d}
            </button>
          ))}
        </div>
        <button type="button" className="btn seal" disabled={!base || saving} onClick={() => void save()}>
          保存
        </button>
        <span className={cx("save-state", isDirty && "dirty")}>
          {!base ? (q.isError ? errMsg(q.error) : "加载中…") : isDirty ? "有未保存的修改" : "已保存"}
        </span>
      </div>
      <textarea
        className="editor"
        spellCheck={false}
        aria-label={name}
        value={text}
        readOnly={!base}
        onChange={(e) => setText(e.target.value)}
      />
    </>
  );
}

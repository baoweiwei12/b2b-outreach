import { useEffect, useRef, useState } from "react";
import { cx } from "../lib/format";
import { copyText } from "../lib/ui";
import { UPDATE_COMMANDS, UPDATE_PHRASE } from "../lib/update";
import { CheckIcon, CopyIcon } from "./icons";
import { useToast } from "./Toast";

/**
 * 更新: the running version and how to update. Read-only: the workbench cannot update itself, it
 * only hands the user the sentence for the assistant or the command for a terminal.
 */
export function UpdateDialog({ open, onClose, version }: { open: boolean; onClose: () => void; version?: string }) {
  const ref = useRef<HTMLDialogElement>(null);
  const toast = useToast();
  const [copied, setCopied] = useState("");
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) {
      d.showModal();
      d.querySelector<HTMLButtonElement>("[data-close]")?.focus();
    } else if (!open && d.open) d.close();
  }, [open]);

  const copy = async (id: string, text: string) => {
    if (!(await copyText(text))) {
      toast("浏览器没让复制。请手动选中复制。", true);
      return;
    }
    setCopied(id);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setCopied(""), 1600);
    toast(`已复制：${text}`);
  };

  const row = (id: string, label: string, text: string) => {
    const done = copied === id;
    return (
      <li key={id}>
        <button type="button" className="upd-row" onClick={() => void copy(id, text)} aria-label={`复制「${text}」`}>
          <span className="upd-main">
            <span className="upd-how">{label}</span>
            <code className="upd-cmd">{text}</code>
          </span>
          <span className={cx("prow-copy", done && "done")} aria-hidden="true">
            {done ? <CheckIcon size={14} /> : <CopyIcon size={14} />}
            {done ? "已复制" : "复制"}
          </span>
        </button>
      </li>
    );
  };

  return (
    <dialog
      ref={ref}
      className="dialog upd"
      aria-labelledby="upd-title"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        // A click on the backdrop (the dialog element itself) closes it.
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="d-body">
        <h2 id="upd-title">更新 b2b-outreach</h2>
        <p>
          工作台现在运行的是 <span className="mono">{version ? `v${version}` : "未知版本"}</span>。
        </p>
        <h3 className="upd-h">最省事：把这句话发给 Claude Code 或 Codex</h3>
        <ul className="upd-list">{row("phrase", "助手会按你的安装方式运行更新命令", UPDATE_PHRASE)}</ul>
        <h3 className="upd-h">或者自己在终端里运行（看你当初怎么装的）</h3>
        <ul className="upd-list">{UPDATE_COMMANDS.map((c) => row(c.id, c.how, c.cmd))}</ul>
        <h3 className="upd-h">更新之后</h3>
        <ol className="upd-steps">
          <li>完全退出助手（⌘Q）再打开，开一个新对话。旧对话还在用旧版本。</li>
          <li>
            说「b2b-outreach 启动工作台」。旧版工作台还开着的话，助手会先问你能不能关掉它，再用新版启动。
          </li>
          <li>刷新这个页面，左下角的版本号变了，就是更新好了。</li>
        </ol>
      </div>
      <div className="d-foot">
        <button type="button" className="btn btn-ghost" data-close onClick={onClose}>
          关闭
        </button>
      </div>
    </dialog>
  );
}

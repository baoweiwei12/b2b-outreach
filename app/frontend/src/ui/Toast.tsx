import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { CheckIcon, ErrorIcon } from "./icons";

type Toast = { id: number; msg: string; err: boolean };
type ToastFn = (msg: string, err?: boolean) => void;

const ToastContext = createContext<ToastFn>(() => {});
let seq = 0;

/** Short notices, bottom right, read out by screen readers (aria-live). */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const toast = useCallback<ToastFn>((msg, err = false) => {
    const id = ++seq;
    setItems((xs) => [...xs.slice(-3), { id, msg, err }]);
    setTimeout(() => setItems((xs) => xs.filter((t) => t.id !== id)), err ? 6000 : 2800);
  }, []);
  return (
    <ToastContext value={toast}>
      {children}
      <div id="toast" className="toasts" role="status" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={t.err ? "toast err" : "toast"}>
            {t.err ? <ErrorIcon size={14} className="tone-red" /> : <CheckIcon size={14} className="subtle" />}
            <span>{t.msg}</span>
          </div>
        ))}
      </div>
    </ToastContext>
  );
}

export const useToast = (): ToastFn => useContext(ToastContext);

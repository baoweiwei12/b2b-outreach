import { createContext, useCallback, useContext, useState, type ReactNode } from "react";

type Toast = { id: number; msg: string; err: boolean };
type ToastFn = (msg: string, err?: boolean) => void;

const ToastContext = createContext<ToastFn>(() => {});
let seq = 0;

/** Short notices at the bottom of the page, read out by screen readers (aria-live). */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const toast = useCallback<ToastFn>((msg, err = false) => {
    const id = ++seq;
    setItems((xs) => [...xs, { id, msg, err }]);
    setTimeout(() => setItems((xs) => xs.filter((t) => t.id !== id)), err ? 6000 : 2600);
  }, []);
  return (
    <ToastContext value={toast}>
      {children}
      <div id="toast" role="status" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={t.err ? "err" : undefined}>
            {t.msg}
          </div>
        ))}
      </div>
    </ToastContext>
  );
}

export const useToast = (): ToastFn => useContext(ToastContext);

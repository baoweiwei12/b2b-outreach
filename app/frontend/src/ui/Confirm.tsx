import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { cx } from "../lib/format";

export type ConfirmOptions = {
  message: string;
  items?: ReactNode[];
  note?: string;
  ok?: string;
  cancel?: string;
  /** Put the keyboard focus on 取消 rather than on the confirm button. */
  focusCancel?: boolean;
  /** A step that cannot easily be taken back (closing a lead): red confirm button. */
  danger?: boolean;
};
type Ask = (o: ConfirmOptions) => Promise<boolean>;
type Pending = ConfirmOptions & { resolve: (ok: boolean) => void };

const ConfirmContext = createContext<Ask>(async () => false);

/**
 * An in-page replacement for window.confirm: a modal <dialog> (focus stays inside, Escape cancels,
 * focus goes back where it was on close).
 */
export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [req, setReq] = useState<Pending | null>(null);
  const ref = useRef<HTMLDialogElement>(null);

  const ask = useCallback<Ask>(
    (o) =>
      new Promise<boolean>((resolve) => {
        setReq((prev) => {
          prev?.resolve(false);
          return { ...o, resolve };
        });
      }),
    [],
  );

  useEffect(() => {
    const d = ref.current;
    if (!req || !d) return;
    if (!d.open) d.showModal();
    d.querySelector<HTMLButtonElement>(req.focusCancel ? "[data-cancel]" : "[data-ok]")?.focus();
  }, [req]);

  const finish = (ok: boolean) => {
    req?.resolve(ok);
    setReq(null);
    ref.current?.close();
  };

  return (
    <ConfirmContext value={ask}>
      {children}
      <dialog
        ref={ref}
        className="dialog"
        aria-labelledby="confirm-msg"
        onCancel={(e) => {
          e.preventDefault();
          finish(false);
        }}
      >
        {req && (
          <>
            <div className="d-body">
              <h2 id="confirm-msg">{req.message}</h2>
              {req.items && req.items.length > 0 && (
                <ul className="d-list">
                  {req.items.map((x, i) => (
                    <li key={i}>{x}</li>
                  ))}
                </ul>
              )}
              {req.note && <p>{req.note}</p>}
            </div>
            <div className="d-foot">
              <button type="button" className="btn btn-ghost" data-cancel onClick={() => finish(false)}>
                {req.cancel ?? "取消"}
              </button>
              <button
                type="button"
                className={cx("btn", req.danger ? "btn-danger" : "btn-primary")}
                data-ok
                onClick={() => finish(true)}
              >
                {req.ok ?? "继续"}
              </button>
            </div>
          </>
        )}
      </dialog>
    </ConfirmContext>
  );
}

export const useConfirm = (): Ask => useContext(ConfirmContext);

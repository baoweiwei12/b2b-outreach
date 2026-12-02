/**
 * Which editors hold unsaved changes: draft cards, the doc editor, lead notes.
 * Keys look like "draft:<campaign>:<id>", "doc:<campaign>:<name>", "notes:<campaign>:<lead>".
 * The layout reads it to block navigation and page unload while anything is unsaved.
 */
import { useEffect } from "react";

const keys = new Set<string>();

export const dirty = {
  set(key: string, on: boolean): void {
    if (on) keys.add(key);
    else keys.delete(key);
  },
  has: (key: string): boolean => keys.has(key),
  any: (): boolean => keys.size > 0,
  list: (): string[] => [...keys],
};

/** Report this editor's unsaved state; it is cleared when the editor goes away. */
export function useDirtyFlag(key: string, on: boolean): void {
  useEffect(() => {
    dirty.set(key, on);
  }, [key, on]);
  useEffect(
    () => () => {
      dirty.set(key, false);
    },
    [key],
  );
}

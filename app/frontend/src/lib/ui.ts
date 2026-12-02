/** Small browser helpers: media queries and keyboard checks. */
import { useSyncExternalStore, type KeyboardEvent as ReactKeyboardEvent } from "react";

/** The width at which 待批准 shows list and detail side by side. */
export const DESKTOP = "(min-width: 1024px)";

export function useMedia(query: string): boolean {
  return useSyncExternalStore(
    (onChange) => {
      const m = window.matchMedia(query);
      m.addEventListener("change", onChange);
      return () => m.removeEventListener("change", onChange);
    },
    () => window.matchMedia(query).matches,
    () => false,
  );
}

/** The user is typing somewhere: single-key shortcuts must leave the key alone. */
export function isTyping(t: EventTarget | null): boolean {
  return (
    t instanceof HTMLElement &&
    (t.isContentEditable || t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT")
  );
}

/** A modal (confirm or command menu) is open and owns the keyboard. */
export const modalOpen = (): boolean => document.querySelector("dialog[open]") !== null;

export const plainKey = (e: KeyboardEvent | ReactKeyboardEvent): boolean => !e.metaKey && !e.ctrlKey && !e.altKey;

export const IS_MAC = /Mac|iPhone|iPad|iPod/.test(navigator.userAgent);
/** The modifier key as printed on this keyboard. */
export const MOD = IS_MAC ? "⌘" : "Ctrl";

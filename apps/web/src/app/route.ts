// The two paths the app knows. shortcut: no router library, add one when routes have parameters
// beyond one id or need nesting.
import { useSyncExternalStore } from "react";

const subscribe = (onChange: () => void) => {
  window.addEventListener("popstate", onChange);
  return () => window.removeEventListener("popstate", onChange);
};

export const usePath = () => useSyncExternalStore(subscribe, () => window.location.pathname);

export function navigate(path: string) {
  window.history.pushState(null, "", path);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

/** The concept id of /concepts/:conceptId, or null for any other path. */
export function conceptRoute(path: string): string | null {
  const match = path.match(/^\/concepts\/([^/]+)\/?$/);
  return match?.[1] ? decodeURIComponent(match[1]) : null;
}

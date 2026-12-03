/**
 * Speaker notes, written in the presenter view and saved to `notes.json` next to
 * `index.html` (through tools/serve.py). Without a server (exported page), they are read
 * from the export and edits stay in the browser.
 *
 * A note's key is the slide function's name and its occurrence (`planRecap#2`), so it
 * follows its slide when other slides are inserted before it.
 *
 * The same file keeps the hidden slides (eye icon of the overview, `g` key) under `hidden`,
 * with the same keys: navigation skips them, the overview can still open them.
 */
import { t } from "./i18n.js";
import { exported } from "./ui.js";

const SAVE_DELAY = 500;

export function noteKeys(names) {
  const seen = {};
  return names.map((name, i) => {
    if (!name) return `slide-${i + 1}`;
    seen[name] = (seen[name] ?? 0) + 1;
    return `${name}#${seen[name]}`;
  });
}

export function createNotes(keys) {
  const url = new URL("__notes", location.href);
  const localKey = `deck-notes:${url.pathname}`;
  const served = !exported() && location.protocol.startsWith("http");
  let notes = {};
  let hidden = new Set();
  let timer = null;
  const listeners = new Set();

  const ready = (async () => {
    try {
      if (served) {
        const response = await fetch(url, { cache: "no-store" });
        if (response.ok) {
          const data = await response.json();
          notes = data.notes ?? {};
          hidden = new Set(data.hidden ?? []);
        }
      } else {
        notes = { ...(window.__DECK_NOTES__ ?? {}) };
        hidden = new Set(window.__DECK_HIDDEN__ ?? []);
      }
    } catch {}
    try {
      const local = JSON.parse(localStorage.getItem(localKey)) ?? {};
      // Older local copies hold the notes only, newer ones { notes, hidden }.
      if (local.notes) {
        Object.assign(notes, local.notes);
        if (local.hidden) hidden = new Set(local.hidden);
      } else Object.assign(notes, local);
    } catch {}
    listeners.forEach((fn) => fn());
  })();

  async function flush(onStatus) {
    timer = null;
    const body = JSON.stringify({ version: 1, notes, hidden: [...hidden], updated: new Date().toISOString() }, null, 2);
    try {
      if (!served) throw new Error("no server");
      const response = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body });
      if (!response.ok) throw new Error(response.statusText);
      localStorage.removeItem(localKey);
      onStatus?.(t("notes.saved"));
    } catch {
      try {
        localStorage.setItem(localKey, JSON.stringify({ notes, hidden: [...hidden] }));
      } catch {}
      onStatus?.(t("notes.local"));
    }
  }

  return {
    ready,
    onLoad: (fn) => listeners.add(fn),
    get: (index) => notes[keys[index]] ?? "",
    set(index, text, onStatus) {
      if (text.trim()) notes[keys[index]] = text;
      else delete notes[keys[index]];
      clearTimeout(timer);
      onStatus?.(t("notes.saving"));
      timer = setTimeout(() => flush(onStatus), SAVE_DELAY);
    },
    all: () => ({ ...notes }),
    isHidden: (index) => hidden.has(keys[index]),
    /** Hides or shows a slide and saves it (no save when `save` is false: received change). */
    setHidden(index, on, save = true) {
      if (on) hidden.add(keys[index]);
      else hidden.delete(keys[index]);
      if (!save) return;
      clearTimeout(timer);
      timer = setTimeout(() => flush(), SAVE_DELAY);
    },
    /** Hidden slides, as keys (sent to the other window, embedded in an export). */
    hiddenKeys: () => [...hidden],
    setHiddenKeys: (list) => (hidden = new Set(list)),
  };
}

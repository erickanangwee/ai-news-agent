// Unit tests: parsing and merging are pure. Storage is a small fake because a
// real browser store cannot be made "full" or "disabled" on demand.
import { describe, expect, it } from "vitest";
import {
  EMPTY,
  loadState,
  mergeStates,
  parseState,
  STORAGE_KEY,
  updateState,
  withBookmark,
  withRead,
} from "./readingState";
import { story } from "./testStories";

const A = story({ url: "https://example.com/a" });
const B = story({ url: "https://example.com/b" });
const file = (bookmark: unknown, read: unknown = []) =>
  JSON.stringify({ read, bookmarks: [bookmark] });

function fakeStorage(initial: Record<string, string> = {}): Storage {
  const items = new Map(Object.entries(initial));
  return {
    getItem: (k: string) => items.get(k) ?? null,
    setItem: (k: string, v: string) => void items.set(k, v),
  } as Storage;
}

describe("parseState", () => {
  it("round-trips what we export", () => {
    const state = { read: [A.article.url], bookmarks: [B] };
    expect(parseState(JSON.stringify(state))).toEqual(state);
  });

  it("rejects text that is not JSON", () => {
    expect(() => parseState("not json")).toThrow(/not valid JSON/);
    expect(() => parseState("")).toThrow(/not valid JSON/);
  });

  it.each([
    ["null", "null"],
    ["an array", "[]"],
    ["missing lists", "{}"],
    ["read is not a list", '{"read":"x","bookmarks":[]}'],
    ["bookmark is null", file(null)],
    ["bookmark without an article", file({ edition_date: "2026-12-31" })],
    ["headline is not text", file(story({ headline: { a: 1 } as unknown as string }))],
    ["significance is not a number", file(story({ significance: "8" as unknown as number }))],
    ["edition date is not a date", file({ ...A, edition_date: "../x" })],
  ])("rejects the wrong shape: %s", (_name, text) => {
    expect(() => parseState(text)).toThrow(/not an AI Times reading file/);
  });

  it.each(["javascript:alert(1)", "JaVaScRiPt:alert(1)", " javascript:alert(1)", "java\nscript:alert(1)",
    "data:text/html,x", "/relative", ""])("rejects the link %j", (url) => {
    expect(() => parseState(file(story({ url })))).toThrow(/unsafe link/);
    expect(() => parseState(JSON.stringify({ read: [url], bookmarks: [] }))).toThrow(/unsafe link/);
  });

  it("drops fields it does not know", () => {
    const extra = { ...A, junk: 1, article: { ...A.article, junk: 1 } };
    expect(parseState(file(extra)).bookmarks).toEqual([A]);
  });
});

describe("changes", () => {
  it("marks read once, and does not change the input", () => {
    const once = withRead(EMPTY, "https://example.com/a");
    expect(withRead(once, "https://example.com/a").read).toEqual(["https://example.com/a"]);
    expect(EMPTY.read).toEqual([]);
  });

  it("adds newest first and removes by link", () => {
    const both = withBookmark(withBookmark(EMPTY, A, true), B, true);
    expect(both.bookmarks).toEqual([B, A]);
    expect(withBookmark(both, B, true).bookmarks).toEqual([B, A]); // no duplicate
    expect(withBookmark(both, B, false).bookmarks).toEqual([A]);
  });

  it("merges an import without losing or duplicating anything", () => {
    const mine = { read: ["https://example.com/a"], bookmarks: [A] };
    const imported = { read: ["https://example.com/a", "https://example.com/b"], bookmarks: [B, A, B] };
    const merged = mergeStates(mine, imported);
    expect(merged.read).toEqual(["https://example.com/a", "https://example.com/b"]);
    expect(merged.bookmarks).toEqual([A, B]);
  });
});

describe("storage", () => {
  it("starts empty, then remembers changes under a prefixed key", () => {
    const storage = fakeStorage();
    expect(loadState(() => storage)).toEqual(EMPTY);
    const saved = updateState((s) => withBookmark(s, A, true), () => storage);
    expect(saved.bookmarks).toEqual([A]);
    expect(loadState(() => storage)).toEqual(saved);
    expect(STORAGE_KEY).toMatch(/^ai-times:/);
  });

  it("builds on what another tab saved, not on a stale copy", () => {
    const storage = fakeStorage();
    updateState((s) => withBookmark(s, A, true), () => storage); // tab 1
    const tab2 = updateState((s) => withBookmark(s, B, true), () => storage);
    expect(tab2.bookmarks).toEqual([B, A]);
  });

  it("raises when storage is full, keeping the old data", () => {
    const storage = fakeStorage();
    updateState((s) => withBookmark(s, A, true), () => storage);
    storage.setItem = () => {
      throw new DOMException("full", "QuotaExceededError");
    };
    expect(() => updateState((s) => withBookmark(s, B, true), () => storage)).toThrow(/full/);
    expect(loadState(() => storage).bookmarks).toEqual([A]);
  });

  it("raises when storage is disabled", () => {
    // Browsers throw on reading window.localStorage itself, hence the function.
    const disabled = () => {
      throw new DOMException("denied", "SecurityError");
    };
    expect(() => loadState(disabled)).toThrow(/denied/);
    expect(() => updateState((s) => s, disabled)).toThrow(/denied/);
  });

  it("raises on damaged saved data and does not overwrite it", () => {
    const storage = fakeStorage({ [STORAGE_KEY]: "{oops" });
    expect(() => updateState((s) => withBookmark(s, A, true), () => storage)).toThrow(/not valid JSON/);
    expect(storage.getItem(STORAGE_KEY)).toBe("{oops");
  });
});

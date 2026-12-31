// Read marks and bookmarks, kept in this browser's localStorage.
//
// Keyed by article URL, not DB id: ids could be reused if the DB were rebuilt.
// Each bookmark holds the whole story, so the Bookmarks page needs no lookup.
// The saved text and the export file have the same format, so one validator
// (parseState) guards both.

import type { Article, SearchResult } from "./api";

export interface ReadingState {
  read: string[];
  bookmarks: SearchResult[];
}

export const EMPTY: ReadingState = { read: [], bookmarks: [] };

// All your GitHub Pages projects share one localStorage, hence the prefix.
export const STORAGE_KEY = "ai-times:reading-state";

// ── Validation ────────────────────────────────────────────────────────────

const isString = (v: unknown) => typeof v === "string";
const isNumber = (v: unknown) => typeof v === "number";
const isStringOrNull = (v: unknown) => v === null || isString(v);

// `Record<keyof Article, …>` makes the build fail if Article gains a field that
// is not listed here.
const ARTICLE_FIELDS: Record<keyof Article, (v: unknown) => boolean> = {
  id: isNumber,
  url: isString,
  source: isString,
  region: isStringOrNull,
  published_at: isStringOrNull,
  headline: isString,
  summary: isString,
  category: isString,
  category_label: isString,
  rank: isNumber,
  significance: isNumber,
};

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null;

function requireShape(ok: boolean, detail: string): asserts ok {
  if (!ok) throw new TypeError(`This is not an AI Times reading file (${detail}).`);
}

/** These links become clickable, and `javascript:` ones would run code here.
 *  URL() reads them the way the browser will (case, spaces, line breaks). */
function requireWebUrl(url: string): string {
  if (!URL.canParse(url) || !["http:", "https:"].includes(new URL(url).protocol)) {
    throw new TypeError(`The file has an unsafe link: ${JSON.stringify(url)}`);
  }
  return url;
}

function parseBookmark(value: unknown): SearchResult {
  requireShape(isObject(value) && isObject(value.article), "a bookmark has no story");
  const { article, edition_date } = value as { article: Record<string, unknown>; edition_date: unknown };
  requireShape(
    typeof edition_date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(edition_date),
    "a bookmark has no edition date",
  );
  // Copy only the fields we know, so nothing unexpected is stored.
  const known = Object.entries(ARTICLE_FIELDS).map(([field, isValid]) => {
    requireShape(isValid(article[field]), `a bookmark has a bad "${field}"`);
    return [field, article[field]];
  });
  const story = Object.fromEntries(known) as Article;
  requireWebUrl(story.url);
  return { article: story, edition_date };
}

/** Parse saved or imported text. Throws, with a message fit to show, on anything wrong. */
export function parseState(text: string): ReadingState {
  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch {
    throw new SyntaxError("The reading data is not valid JSON.");
  }
  requireShape(
    isObject(data) && Array.isArray(data.read) && Array.isArray(data.bookmarks),
    "it needs a read list and a bookmarks list",
  );
  const { read, bookmarks } = data as { read: unknown[]; bookmarks: unknown[] };
  return {
    read: read.map((url) => {
      requireShape(typeof url === "string", "a read mark is not a link");
      return requireWebUrl(url);
    }),
    bookmarks: bookmarks.map(parseBookmark),
  };
}

// ── Changes (pure: each returns a new state) ──────────────────────────────

export function withRead(state: ReadingState, url: string): ReadingState {
  return state.read.includes(url) ? state : { ...state, read: [...state.read, url] };
}

/** Takes the wanted result rather than toggling, so a click does what the
 *  button showed even if another tab has changed it since. */
export function withBookmark(state: ReadingState, story: SearchResult, on: boolean): ReadingState {
  const isSaved = state.bookmarks.some((b) => b.article.url === story.article.url);
  if (on === isSaved) return state;
  return {
    ...state,
    bookmarks: on
      ? [story, ...state.bookmarks]
      : state.bookmarks.filter((b) => b.article.url !== story.article.url),
  };
}

/** Combine rather than replace, so importing can never lose a bookmark. */
export function mergeStates(mine: ReadingState, imported: ReadingState): ReadingState {
  // Map keeps the first position of a key, so mine stay first, in order.
  const byUrl = new Map(
    [...mine.bookmarks, ...imported.bookmarks].map((b) => [b.article.url, b]),
  );
  return {
    read: [...new Set([...mine.read, ...imported.read])],
    bookmarks: [...byUrl.values()],
  };
}

// ── Storage ───────────────────────────────────────────────────────────────

// A function, because browsers that block storage throw on merely reading
// `window.localStorage`. The caller must be able to catch that.
const browserStorage = () => window.localStorage;

export function loadState(storage: () => Storage = browserStorage): ReadingState {
  const text = storage().getItem(STORAGE_KEY);
  return text === null ? EMPTY : parseState(text);
}

/** Apply a change to what is saved now, not to a copy in memory, so two open
 *  tabs do not overwrite each other. Throws if it could not be saved. */
export function updateState(
  change: (state: ReadingState) => ReadingState,
  storage: () => Storage = browserStorage,
): ReadingState {
  const next = change(loadState(storage));
  storage().setItem(STORAGE_KEY, JSON.stringify(next));
  return next;
}

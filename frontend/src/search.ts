import type { SearchResult } from "./api";

// A match must start a word: "agent" finds "agents", but "ai" does not find
// "said". \b is not used because it only understands ASCII letters.
const WORD_START = "(?<![\\p{L}\\p{N}])";

const escapeRegex = (s: string) => s.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&");

/** Split a query into words, dropping punctuation around them ("eu act" → eu, act)
 *  but keeping it where it carries meaning (c++, gpt-5.5). */
export function searchTerms(query: string): string[] {
  return query
    .split(/\s+/)
    .map((w) => w.replace(/^[^\p{L}\p{N}]+/u, "").replace(/["'“”’,.;:!?)]+$/, ""))
    .filter((w) => w !== "");
}

/** Stories containing every term, in the order given (the file is newest first). */
export function searchStories(stories: SearchResult[], terms: string[]): SearchResult[] {
  if (terms.length === 0) return []; // every() is true for an empty list
  const patterns = terms.map((t) => new RegExp(WORD_START + escapeRegex(t), "iu"));
  return stories.filter(({ article: a }) => {
    const text = `${a.headline}\n${a.summary}\n${a.source}`;
    return patterns.every((p) => p.test(text));
  });
}

/** Cut text into matching and non-matching pieces. The page renders them as React
 *  text, which is always escaped, so a story can never inject markup. */
export function splitMatches(text: string, terms: string[]): { text: string; match: boolean }[] {
  if (terms.length === 0) return [{ text, match: false }];
  // Longest first, so "agents" wins over "agent" when both were searched.
  const words = [...terms].sort((a, b) => b.length - a.length).map(escapeRegex);
  // split() with one capture group alternates: odd positions are the matches.
  return text
    .split(new RegExp(`${WORD_START}(${words.join("|")})`, "iu"))
    .map((piece, i) => ({ text: piece, match: i % 2 === 1 }))
    .filter((piece) => piece.text !== "");
}

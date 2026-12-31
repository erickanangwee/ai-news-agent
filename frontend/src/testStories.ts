import type { SearchResult } from "./api";

/** One printed story, for tests. Override only the fields a test is about. */
export function story(
  overrides: Partial<SearchResult["article"]> = {},
  edition_date = "2026-12-31",
): SearchResult {
  return {
    edition_date,
    article: {
      id: 1,
      url: "https://example.com/a",
      source: "Example",
      region: "Global",
      published_at: "2026-12-31T06:00:00+00:00",
      headline: "A headline",
      summary: "A summary.",
      category: "labs",
      category_label: "AI Labs & Companies",
      rank: 1,
      significance: 8,
      ...overrides,
    },
  };
}

export interface Article {
  id: number;
  url: string;
  source: string;
  region: string | null;
  published_at: string | null;
  headline: string;
  summary: string;
  category: string;
  category_label: string;
  rank: number;
  significance: number;
}

export interface Section {
  category: string;
  label: string;
  articles: Article[];
}

export interface Edition {
  id: number;
  date: string;
  number: number;
  briefing: string | null;
  article_count: number;
  sections: Section[];
}

export interface EditionSummary {
  id: number;
  date: string;
  number: number;
  article_count: number;
}

export interface SearchResult {
  article: Article;
  edition_date: string;
}

// The files app.export writes. The path is relative, so it works both at
// localhost:3000/ and under /ai-news-agent/ on GitHub Pages.
async function get<T>(file: string): Promise<T> {
  // no-cache = ask whether the file changed before reusing it, so a new edition
  // shows up right away. Unchanged files are not downloaded again.
  const res = await fetch(`data/${file}`, { cache: "no-cache" });
  if (!res.ok) throw new Error(`Could not load ${file}: ${res.status} ${res.statusText}`);
  return res.json();
}

const editions = () => get<EditionSummary[]>("index.json"); // newest first
// Encoded because the date comes from the address bar: "../x" must stay a file name.
const edition = (date: string) => get<Edition>(`editions/${encodeURIComponent(date)}.json`);

export const api = {
  editions,
  edition,
  latestEdition: async (): Promise<Edition | null> => {
    const [latest] = await editions();
    return latest ? edition(latest.date) : null;
  },
  allStories: () => get<SearchResult[]>("search.json"),
};

export function formatDate(iso: string): string {
  return new Date(iso + "T12:00:00").toLocaleDateString("en-US", {
    weekday: "long",
    year: "numeric",
    month: "long",
    day: "numeric",
  });
}

export function formatTime(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  const now = Date.now();
  const hours = Math.round((now - d.getTime()) / 3_600_000);
  if (hours < 1) return "just in";
  if (hours < 24) return `${hours}h ago`;
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

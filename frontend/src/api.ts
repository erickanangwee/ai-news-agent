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
  read: boolean;
  bookmarked: boolean;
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

export interface GenerateStatus {
  running: boolean;
  stage: string | null;
  detail: string | null;
  error: string | null;
  edition_date: string | null;
}

export interface SearchResult {
  article: Article;
  edition_date: string;
  snippet: string;
}

async function get<T>(path: string): Promise<T> {
  const res = await fetch(path);
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json();
}

async function post<T>(path: string): Promise<T> {
  const res = await fetch(path, { method: "POST" });
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json();
}

export const api = {
  latestEdition: () => get<Edition | null>("/api/editions/latest"),
  edition: (date: string) => get<Edition>(`/api/editions/${date}`),
  editions: () => get<EditionSummary[]>("/api/editions"),
  generate: () => post<GenerateStatus>("/api/generate"),
  generateStatus: () => get<GenerateStatus>("/api/generate/status"),
  markRead: (id: number) => post<{ ok: boolean }>(`/api/articles/${id}/read`),
  toggleBookmark: (id: number) =>
    post<{ bookmarked: boolean }>(`/api/articles/${id}/bookmark`),
  bookmarks: () => get<SearchResult[]>("/api/bookmarks"),
  search: (q: string) => get<SearchResult[]>(`/api/search?q=${encodeURIComponent(q)}`),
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

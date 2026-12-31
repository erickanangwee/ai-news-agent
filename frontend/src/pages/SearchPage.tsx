import { FormEvent, useEffect, useState } from "react";
import { api, SearchResult } from "../api";
import ArticleCard from "../components/ArticleCard";
import { searchStories, searchTerms } from "../search";

const MAX_SHOWN = 50; // a common word can match thousands of cards

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [submitted, setSubmitted] = useState("");
  // Every printed story. Loaded here only, because it is the largest file.
  const [stories, setStories] = useState<SearchResult[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.allStories().then(setStories).catch((e) => setError(String(e)));
  }, []);

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    setSubmitted(query.trim());
  };

  const terms = searchTerms(submitted);
  const results = stories ? searchStories(stories, terms) : [];

  return (
    <main>
      <h2 className="page-title">Search the Archives</h2>
      <form className="search-bar" onSubmit={onSubmit}>
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="e.g. mixture of experts, EU AI Act, DeepSeek…"
          autoFocus
        />
        <button type="submit">Search</button>
      </form>
      {error && <p className="error-note">{error}</p>}
      {submitted && !stories && !error && <p className="result-count">Loading stories…</p>}
      {submitted && stories && results.length === 0 && (
        <div className="empty-state">
          <p>No stories matched “{submitted}”.</p>
        </div>
      )}
      {results.length > MAX_SHOWN && (
        <p className="result-count">
          Showing the newest {MAX_SHOWN} of {results.length} matches. Add a word to narrow it down.
        </p>
      )}
      <div className="result-list">
        {results.slice(0, MAX_SHOWN).map((r) => (
          <div key={`${r.edition_date}-${r.article.id}`}>
            <span className="edition-chip">Edition of {r.edition_date}</span>
            <ArticleCard story={r} terms={terms} />
          </div>
        ))}
      </div>
    </main>
  );
}

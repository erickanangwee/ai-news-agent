import { FormEvent, useState } from "react";
import { api, SearchResult } from "../api";
import ArticleCard from "../components/ArticleCard";

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [searched, setSearched] = useState(false);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (query.trim().length < 2) return;
    const res = await api.search(query.trim());
    setResults(res);
    setSearched(true);
  };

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
      {searched && results.length === 0 && (
        <div className="empty-state">
          <p>No stories matched “{query}”.</p>
        </div>
      )}
      <div className="result-list">
        {results.map((r) => (
          <div key={`${r.edition_date}-${r.article.id}`}>
            <span className="edition-chip">Edition of {r.edition_date}</span>
            <ArticleCard article={r.article} />
            {r.snippet && (
              <p
                className="result-snippet"
                dangerouslySetInnerHTML={{ __html: r.snippet }}
              />
            )}
          </div>
        ))}
      </div>
    </main>
  );
}

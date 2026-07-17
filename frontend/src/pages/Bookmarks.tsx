import { useEffect, useState } from "react";
import { api, SearchResult } from "../api";
import ArticleCard from "../components/ArticleCard";

export default function Bookmarks() {
  const [items, setItems] = useState<SearchResult[]>([]);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    api.bookmarks().then(setItems).finally(() => setLoaded(true));
  }, []);

  return (
    <main>
      <h2 className="page-title">Reading List</h2>
      {loaded && items.length === 0 && (
        <div className="empty-state">
          <p>Nothing bookmarked yet. Star a story with ☆ to save it here.</p>
        </div>
      )}
      <div className="result-list">
        {items.map((r) => (
          <div key={`${r.edition_date}-${r.article.id}`}>
            <span className="edition-chip">Edition of {r.edition_date}</span>
            <ArticleCard article={r.article} />
          </div>
        ))}
      </div>
    </main>
  );
}

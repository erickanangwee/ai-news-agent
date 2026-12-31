import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, EditionSummary, formatDate } from "../api";

export default function Archive() {
  const [editions, setEditions] = useState<EditionSummary[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .editions()
      .then(setEditions)
      .catch((e) => setError(String(e)))
      .finally(() => setLoaded(true));
  }, []);

  return (
    <main>
      <h2 className="page-title">Past Editions</h2>
      {error && <p className="error-note">{error}</p>}
      {loaded && !error && editions.length === 0 && (
        <div className="empty-state">
          <p>No editions printed yet.</p>
        </div>
      )}
      <ul className="edition-list">
        {editions.map((e) => (
          <li key={e.id}>
            <Link to={`/edition/${e.date}`}>{formatDate(e.date)}</Link>
            <span className="meta">
              Edition No. {e.number} · {e.article_count} stories
            </span>
          </li>
        ))}
      </ul>
    </main>
  );
}

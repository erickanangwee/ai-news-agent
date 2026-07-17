import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, EditionSummary, formatDate } from "../api";

export default function Archive() {
  const [editions, setEditions] = useState<EditionSummary[]>([]);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    api.editions().then(setEditions).finally(() => setLoaded(true));
  }, []);

  return (
    <main>
      <h2 className="page-title">Past Editions</h2>
      {loaded && editions.length === 0 && (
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

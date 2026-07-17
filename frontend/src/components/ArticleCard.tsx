import { useState } from "react";
import { api, Article, formatTime } from "../api";

export default function ArticleCard({ article }: { article: Article }) {
  const [read, setRead] = useState(article.read);
  const [bookmarked, setBookmarked] = useState(article.bookmarked);

  const onOpen = () => {
    if (!read) {
      setRead(true);
      api.markRead(article.id).catch(() => setRead(false));
    }
  };

  const onBookmark = async () => {
    setBookmarked(!bookmarked);
    try {
      const res = await api.toggleBookmark(article.id);
      setBookmarked(res.bookmarked);
    } catch {
      setBookmarked(bookmarked);
    }
  };

  return (
    <article className={`article-card${read ? " read" : ""}`}>
      <div className="article-meta">
        <span className="source">{article.source}</span>
        {article.region && <span className="region-tag">{article.region}</span>}
        {article.published_at && <span>{formatTime(article.published_at)}</span>}
      </div>
      <h3 className="headline">
        <a href={article.url} target="_blank" rel="noreferrer" onClick={onOpen}>
          {article.headline}
        </a>
      </h3>
      <p className="summary">{article.summary}</p>
      <div className="article-actions">
        <button className={`bookmark-btn${bookmarked ? " on" : ""}`} onClick={onBookmark}>
          {bookmarked ? "★ Bookmarked" : "☆ Bookmark"}
        </button>
      </div>
    </article>
  );
}

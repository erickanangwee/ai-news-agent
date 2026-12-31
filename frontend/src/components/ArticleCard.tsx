import { formatTime, SearchResult } from "../api";
import { withBookmark, withRead } from "../readingState";
import { useReadingState } from "../ReadingStateContext";
import Highlight from "./Highlight";

export default function ArticleCard({
  story,
  terms = [],
}: {
  story: SearchResult;
  /** Searched words to highlight. */
  terms?: string[];
}) {
  const { article } = story;
  const { state, update } = useReadingState();
  const read = state.read.includes(article.url);
  const bookmarked = state.bookmarks.some((b) => b.article.url === article.url);

  return (
    <article className={`article-card${read ? " read" : ""}`}>
      <div className="article-meta">
        <span className="source">{article.source}</span>
        {article.region && <span className="region-tag">{article.region}</span>}
        {article.published_at && <span>{formatTime(article.published_at)}</span>}
      </div>
      <h3 className="headline">
        <a
          href={article.url}
          target="_blank"
          rel="noreferrer"
          onClick={() => update((s) => withRead(s, article.url))}
        >
          <Highlight text={article.headline} terms={terms} />
        </a>
      </h3>
      <p className="summary">
        <Highlight text={article.summary} terms={terms} />
      </p>
      <div className="article-actions">
        <button
          className={`bookmark-btn${bookmarked ? " on" : ""}`}
          onClick={() => update((s) => withBookmark(s, story, !bookmarked))}
        >
          {bookmarked ? "★ Bookmarked" : "☆ Bookmark"}
        </button>
      </div>
    </article>
  );
}

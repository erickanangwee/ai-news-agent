import { ChangeEvent, useRef, useState } from "react";
import ArticleCard from "../components/ArticleCard";
import { mergeStates, parseState, ReadingState } from "../readingState";
import { useReadingState } from "../ReadingStateContext";

function download(state: ReadingState) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(state, null, 2)], { type: "application/json" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = "ai-times-reading.json";
  link.click();
  URL.revokeObjectURL(url);
}

export default function Bookmarks() {
  const { state, update } = useReadingState();
  const fileInput = useRef<HTMLInputElement>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const onImport = async (e: ChangeEvent<HTMLInputElement>) => {
    const input = e.target;
    const file = input.files?.[0];
    if (!file) return;
    setMessage(null);
    setError(null);
    try {
      const imported = parseState(await file.text()); // all or nothing
      update((mine) => mergeStates(mine, imported));
      setMessage(
        `Read ${file.name}: ${imported.bookmarks.length} bookmarks, ${imported.read.length} read marks.`,
      );
    } catch (err) {
      setError(`Nothing was imported. ${err instanceof Error ? err.message : err}`);
    }
    input.value = ""; // otherwise picking the same file again does nothing
  };

  return (
    <main>
      <h2 className="page-title">Reading List</h2>
      <div className="reading-file">
        <span>Saved in this browser only.</span>
        <button onClick={() => download(state)}>Export</button>
        <button onClick={() => fileInput.current?.click()}>Import</button>
        <input ref={fileInput} type="file" accept=".json,application/json" hidden onChange={onImport} />
        {message && <span role="status">{message}</span>}
      </div>
      {error && <p className="error-note" role="alert">{error}</p>}
      {state.bookmarks.length === 0 && (
        <div className="empty-state">
          <p>Nothing bookmarked yet. Star a story with ☆ to save it here.</p>
        </div>
      )}
      <div className="result-list">
        {state.bookmarks.map((b) => (
          <div key={b.article.url}>
            <span className="edition-chip">Edition of {b.edition_date}</span>
            <ArticleCard story={b} />
          </div>
        ))}
      </div>
    </main>
  );
}

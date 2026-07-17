import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api, Edition, formatDate } from "../api";

import SectionBlock from "../components/SectionBlock";

export default function EditionPage() {
  const { date } = useParams();
  const [edition, setEdition] = useState<Edition | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoaded(false);
    setError(null);
    const load = date ? api.edition(date) : api.latestEdition();
    load
      .then((e) => setEdition(e))
      .catch((e) => setError(String(e)))
      .finally(() => setLoaded(true));
  }, [date]);

  if (!loaded) return <div className="empty-state"><p>Loading the paper…</p></div>;

  if (error || !edition) {
    return (
      <div className="empty-state">
        <h2>No edition yet</h2>
        <p>
          {date
            ? `There is no edition for ${date}.`
            : "Your first edition hasn't been printed. Press “Generate Edition” above — the agents will collect, rank, and summarize today's AI news (takes a minute or two)."}
        </p>
        {error && date && <p className="error-note">{error}</p>}
      </div>
    );
  }

  return (
    <main>
      <div
        className="masthead-topline"
        style={{ border: "none", marginTop: 18, justifyContent: "center", gap: 20 }}
      >
        <span>
          {formatDate(edition.date)} · Edition No. {edition.number} ·{" "}
          {edition.article_count} stories
        </span>
      </div>

      {edition.briefing && (
        <section className="briefing">
          <div className="briefing-kicker">The Morning Briefing</div>
          {edition.briefing.split(/\n\n+/).map((p, i) => (
            <p key={i}>{p}</p>
          ))}
        </section>
      )}

      {edition.sections.map((s, i) => (
        <SectionBlock key={s.category} section={s} lead={i === 0} />
      ))}
    </main>
  );
}

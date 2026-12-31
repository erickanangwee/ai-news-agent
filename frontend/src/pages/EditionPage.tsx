import { useEffect, useState } from "react";
import { useParams } from "react-router";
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
        <h2>{error ? "Could not load this edition" : "No edition yet"}</h2>
        <p>
          {error
            ? `${date ? `There may be no edition for ${date}` : "The paper did not load"}. Try again, or look in the Archive.`
            : "The first edition hasn't been printed. Start the Publish workflow on GitHub to print one."}
        </p>
        {error && <p className="error-note">{error}</p>}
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
        <SectionBlock key={s.category} section={s} editionDate={edition.date} lead={i === 0} />
      ))}
    </main>
  );
}

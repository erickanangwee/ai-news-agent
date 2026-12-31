import { Section } from "../api";
import ArticleCard from "./ArticleCard";

export default function SectionBlock({
  section,
  editionDate,
  lead = false,
}: {
  section: Section;
  editionDate: string;
  lead?: boolean;
}) {
  return (
    <section className={`section${lead ? " lead" : ""}`}>
      <div className="section-header">
        <h2>{section.label}</h2>
        <span className="count">
          {section.articles.length} {section.articles.length === 1 ? "story" : "stories"}
        </span>
      </div>
      <div className="section-grid">
        {section.articles.map((a) => (
          <ArticleCard key={a.id} story={{ article: a, edition_date: editionDate }} />
        ))}
      </div>
    </section>
  );
}

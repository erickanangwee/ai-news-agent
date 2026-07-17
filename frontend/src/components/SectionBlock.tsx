import { Section } from "../api";
import ArticleCard from "./ArticleCard";

export default function SectionBlock({
  section,
  lead = false,
}: {
  section: Section;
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
          <ArticleCard key={a.id} article={a} />
        ))}
      </div>
    </section>
  );
}

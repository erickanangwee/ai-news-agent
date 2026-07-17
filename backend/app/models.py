"""Pydantic models: agent structured outputs and API responses."""

from typing import Literal, Optional

from pydantic import BaseModel, Field

Category = Literal[
    "research",
    "labs",
    "industry",
    "policy",
    "events",
    "open_source",
    "general",
]

CATEGORY_LABELS: dict[str, str] = {
    "research": "Research",
    "labs": "AI Labs & Companies",
    "industry": "Industry & Business",
    "policy": "Policy & Society",
    "events": "Conferences & Events",
    "open_source": "Open Source & Tools",
    "general": "General AI News",
}

# Display order of sections on the front page
CATEGORY_ORDER = [
    "labs",
    "research",
    "industry",
    "open_source",
    "policy",
    "events",
    "general",
]


# ── Agent structured outputs ──────────────────────────────────────────────


class ClassifiedArticle(BaseModel):
    id: int = Field(description="The article id exactly as given in the input")
    is_ai_relevant: bool = Field(
        description="True only if the article is substantively about AI/ML"
    )
    category: Category


class ClassificationBatch(BaseModel):
    items: list[ClassifiedArticle]


class RankedArticle(BaseModel):
    id: int = Field(description="The article id exactly as given in the input")
    significance: int = Field(
        description="1-10 editorial significance to the AI field today"
    )
    rationale: str = Field(description="One short sentence on why it matters (or doesn't)")


class RankingResult(BaseModel):
    items: list[RankedArticle]


class SummarizedArticle(BaseModel):
    id: int = Field(description="The article id exactly as given in the input")
    headline: str = Field(description="Clear newspaper headline, max ~12 words")
    summary: str = Field(
        description="2-3 sentences: what happened, and why it matters"
    )


class SummaryBatch(BaseModel):
    items: list[SummarizedArticle]


class Briefing(BaseModel):
    body: str = Field(
        description="The editor's morning briefing, ~200 words of flowing prose"
    )


# ── API responses ─────────────────────────────────────────────────────────


class ArticleOut(BaseModel):
    id: int
    url: str
    source: str
    region: Optional[str] = None
    published_at: Optional[str] = None
    headline: str
    summary: str
    category: str
    category_label: str
    rank: int
    significance: int
    read: bool = False
    bookmarked: bool = False


class SectionOut(BaseModel):
    category: str
    label: str
    articles: list[ArticleOut]


class EditionOut(BaseModel):
    id: int
    date: str
    number: int
    briefing: Optional[str] = None
    article_count: int
    sections: list[SectionOut]


class EditionSummaryOut(BaseModel):
    id: int
    date: str
    number: int
    article_count: int


class GenerateStatus(BaseModel):
    running: bool
    stage: Optional[str] = None
    detail: Optional[str] = None
    error: Optional[str] = None
    edition_date: Optional[str] = None


class SearchResultOut(BaseModel):
    article: ArticleOut
    edition_date: str
    snippet: str

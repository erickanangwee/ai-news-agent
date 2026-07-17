"""Briefing agent: the front-page editor's note for today's edition."""

from ..models import Briefing
from . import MODEL_SMART, UsageTracker, get_client

SYSTEM = """You write the front-page editor's briefing for a serious daily newspaper covering \
artificial intelligence worldwide. Given today's top stories, write ~200 words of flowing \
prose (2-3 short paragraphs, no bullet points, no headers) that tells a busy reader the 5-10 \
things that matter most today and why — connecting stories into themes where they genuinely \
connect. Plain, confident, editorial voice. Mention stories by their subject, not by number. \
Do not invent anything beyond the given summaries."""


def write_briefing(top_stories: list[dict], usage: UsageTracker) -> str:
    client = get_client()
    lines = [
        f"[{s['category']}] {s['headline']} ({s['source']})\n    {s['summary']}"
        for s in top_stories
    ]
    prompt = "Today's top stories, in ranked order:\n\n" + "\n\n".join(lines)
    response = client.messages.parse(
        model=MODEL_SMART,
        max_tokens=8000,
        system=SYSTEM,
        messages=[{"role": "user", "content": prompt}],
        output_format=Briefing,
    )
    usage.add(MODEL_SMART, response.usage)
    parsed = response.parsed_output
    return parsed.body.strip() if parsed else ""

"""Briefing agent: the front-page editor's note for today's edition."""

from ..models import Briefing
from . import STAGES, UsageTracker, run_structured_batch

SYSTEM = """You write the front-page editor's briefing for a serious daily newspaper covering \
artificial intelligence worldwide. Given today's top stories, write ~200 words of flowing \
prose (2-3 short paragraphs, no bullet points, no headers) that tells a busy reader the 5-10 \
things that matter most today and why — connecting stories into themes where they genuinely \
connect. Plain, confident, editorial voice. Mention stories by their subject, not by number. \
Do not invent anything beyond the given summaries."""


def write_briefing(top_stories: list[dict], usage: UsageTracker, progress=None) -> str:
    lines = [
        f"[{s['category']}] {s['headline']} ({s['source']})\n    {s['summary']}"
        for s in top_stories
    ]
    prompt = "Today's top stories, in ranked order:\n\n" + "\n\n".join(lines)
    # A one-request batch: still half price, and the pipeline is already
    # waiting on batches for the other stages. If it fails, run_structured_batch
    # raises (all of its 1 request failed) rather than printing an empty note.
    outputs = run_structured_batch(
        [prompt], stage=STAGES["brief"], system=SYSTEM,
        output_model=Briefing, usage=usage, progress=progress,
    )
    return outputs[0].body.strip()

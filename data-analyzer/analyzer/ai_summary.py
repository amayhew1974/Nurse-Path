"""Optional: ask Claude to write the executive summary and recommendations.

Only the computed figures (totals, trend table, breakdown tables and rule-based findings) are
sent, never the raw or cleaned rows. If no API key is configured, or anything goes wrong,
the rule-based text is kept and the run carries on.
"""

from __future__ import annotations

import json
import os

from .analysis import Analysis
from .formatting import full

MODEL = os.environ.get("ANALYZER_CLAUDE_MODEL", "claude-opus-5-5")

SCHEMA = {
    "type": "object",
    "properties": {
        "executive_summary": {"type": "array", "items": {"type": "string"}},
        "recommendations": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["executive_summary", "recommendations"],
    "additionalProperties": False,
}

SYSTEM = (
    "You are a data analyst writing for busy managers. You receive figures that were already computed "
    "from a cleaned dataset. Write an executive summary of 3 to 5 points, each one sentence of at most "
    "20 words that states a finding with its number, and 3 to 5 recommendations, each one actionable "
    "sentence of at most 30 words. Use only the figures given; do not invent numbers, causes or context. "
    "Where the data cannot explain why something happened, recommend finding out rather than guessing."
)


def _facts(a: Analysis) -> str:
    lines = ["KEY FIGURES"]
    lines += [f"- {k.label}: {full(k.value, k.format)}"
              + (f" (change vs prior {a.time_grain}: {k.change * 100:+.1f}%)" if k.change is not None else "")
              for k in a.kpis]
    if a.trend is not None:
        m = a.primary
        lines.append(f"\n{m.label.upper()} BY {a.time_grain.upper()}")
        lines += [f"- {r['label']}{' (incomplete)' if r['partial'] else ''}: {full(r[m.key], m.format)}"
                  for _, r in a.trend.iterrows()]
    for d, b in a.breakdowns.items():
        lines.append(f"\n{a.primary.label.upper()} BY {d.upper()}")
        lines += [f"- {r[d]}: {full(r[a.primary.key], a.primary.format)}"
                  + (f" ({r['share'] * 100:.1f}%)" if "share" in b.columns else "") for _, r in b.iterrows()]
    lines.append("\nFINDINGS FROM RULES")
    lines += [f"- {f.headline}. {f.detail}" for f in a.findings]
    return "\n".join(lines)


def ai_available() -> bool:
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                or os.environ.get("ANTHROPIC_PROFILE"))


def enhance_with_claude(a: Analysis, report_name: str) -> str:
    """Replace the summary and recommendations with Claude's. Returns a status message."""
    try:
        import anthropic
    except ImportError:
        return "Claude summary skipped: run 'pip install anthropic' to enable it."

    try:
        client = anthropic.Anthropic()
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=4000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
            system=SYSTEM,
            messages=[{"role": "user", "content": f"Report: {report_name}\n\n{_facts(a)}"}],
        )
    except anthropic.AuthenticationError:
        return "Claude summary skipped: the API key was rejected. Using the built-in summary."
    except anthropic.RateLimitError:
        return "Claude summary skipped: rate limited. Using the built-in summary."
    except anthropic.APIStatusError as exc:
        return f"Claude summary skipped (API error {exc.status_code}). Using the built-in summary."
    except anthropic.APIConnectionError:
        return "Claude summary skipped: couldn't reach the API. Using the built-in summary."
    except Exception as exc:  # noqa: BLE001 - never let the optional step break a run
        return f"Claude summary skipped ({exc.__class__.__name__}). Using the built-in summary."

    if response.stop_reason != "end_turn":
        return f"Claude summary skipped (stopped: {response.stop_reason}). Using the built-in summary."
    text = next((b.text for b in response.content if b.type == "text"), "")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return "Claude summary skipped: reply wasn't valid JSON. Using the built-in summary."
    summary = [s.strip() for s in data.get("executive_summary", []) if s.strip()][:5]
    recs = [r.strip() for r in data.get("recommendations", []) if r.strip()][:5]
    if not summary or not recs:
        return "Claude summary skipped: reply was empty. Using the built-in summary."
    a.executive_summary, a.recommendations, a.narrative_source = summary, recs, "claude"
    return "Executive summary and recommendations written with Claude."

"""External published SWE-bench numbers for sanity-check comparison (not our results)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PublishedReference:
    """One published baseline figure for context only."""

    system: str
    model_class: str
    dataset: str
    resolve_rate: str
    source: str
    notes: str


# Literature / leaderboard references. These are NOT regenerated from our DB.
# Update only when citing a new public source; never invent rates.
PUBLISHED_REFERENCES: tuple[PublishedReference, ...] = (
    PublishedReference(
        system="SWE-agent",
        model_class="GPT-4 Turbo class",
        dataset="SWE-bench Lite",
        resolve_rate="~18% (early reports; check paper for exact split)",
        source="Yang et al., SWE-agent (arXiv:2405.15793)",
        notes="Agent scaffolding differs; not a like-for-like control.",
    ),
    PublishedReference(
        system="Agentless",
        model_class="GPT-4o class",
        dataset="SWE-bench Lite",
        resolve_rate="see paper table for exact %",
        source="Xia et al., Agentless (arXiv:2407.01489)",
        notes="Localization+repair pipeline; different tools/budget.",
    ),
    PublishedReference(
        system="OpenHands / CodeAct-style agents",
        model_class="various proprietary + open weights",
        dataset="SWE-bench Verified / Lite",
        resolve_rate="see current public leaderboard",
        source="SWE-bench leaderboard (https://www.swebench.com/)",
        notes="Leaderboard numbers move; cite snapshot date if comparing.",
    ),
)


def render_published_section() -> str:
    """Markdown section with caveats; contains no numbers from our runs."""
    lines = [
        "## Comparison to published numbers (sanity check)",
        "",
        "The figures below are **external references**, not outputs of this platform.",
        "They are included only as a rough sanity check for model class / dataset.",
        "Do not treat them as a controlled comparison: tools, budgets, prompts,",
        "harness versions, and subset freezes differ.",
        "",
        "| System | Model class | Dataset | Reported resolve rate | Source | Notes |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for ref in PUBLISHED_REFERENCES:
        lines.append(
            f"| {ref.system} | {ref.model_class} | {ref.dataset} | "
            f"{ref.resolve_rate} | {ref.source} | {ref.notes} |"
        )
    lines.extend(
        [
            "",
            "**Caveats for this repo's offline pilot:** FakeLLM + UnlabeledHarness",
            "leave resolve labels unset (`resolved=None`); they are not SWE-bench",
            "resolve rates. Live runs (`MODE=live` + official harness) are required",
            "before any comparison to the table above.",
            "",
        ]
    )
    return "\n".join(lines)

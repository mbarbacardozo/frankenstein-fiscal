"""The stitched parts of the Platform and the data that flows between them (pure, no Streamlit).
MODULE: stitches
PURPOSE: One definition of the parts (NLP semantic match, EVM engine, visual inspection, LLM reports, data store,
         files, Streamlit UI), the arrows between them and the technology badge of every page. The Stitches page,
         the badges and the tests all read it, so the diagram can never state a technology that is not configured.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from src import config
from src.i18n import t


@dataclass(frozen=True)
class Part:
    key: str          # i18n: stitch.part.<key>.name / .desc
    tech_key: str     # i18n: stitch.tech.<tech_key>
    page_key: str     # nav key of the page where the part can be seen


@dataclass(frozen=True)
class Flow:
    src: str
    dst: str
    label_key: str    # i18n: stitch.flow.<label_key>, the data on the arrow


PARTS: tuple[Part, ...] = (
    Part("inputs", "files", "project_upload"),
    Part("data_store", "sqlite", "dashboard"),
    Part("nlp_match", "nlp", "semantic_match"),
    Part("evm_engine", "evm", "evm_control"),
    Part("vision", "vision", "visual_inspection"),
    Part("llm_reports", "llm", "site_report"),
    Part("agent_board", "llm", "deviation_board"),
    Part("streamlit_ui", "streamlit", "welcome"),
)

FLOWS: tuple[Flow, ...] = (
    Flow("inputs", "data_store", "files_to_store"),
    Flow("data_store", "nlp_match", "store_to_nlp"),
    Flow("nlp_match", "data_store", "nlp_to_store"),
    Flow("data_store", "evm_engine", "store_to_evm"),
    Flow("inputs", "vision", "photos_to_vision"),
    Flow("vision", "llm_reports", "vision_to_reports"),
    Flow("evm_engine", "llm_reports", "evm_to_reports"),
    Flow("evm_engine", "streamlit_ui", "evm_to_ui"),
    Flow("llm_reports", "streamlit_ui", "reports_to_ui"),
    Flow("evm_engine", "agent_board", "evm_to_board"),
    Flow("vision", "agent_board", "vision_to_board"),
    Flow("agent_board", "streamlit_ui", "board_to_ui"),
)

# Nav key of a page -> technology keys of its badge (Req 37.5).
PAGE_TECH: dict[str, tuple[str, ...]] = {
    "welcome": ("streamlit", "sqlite"),
    "judges": ("evm", "llm"),
    "dashboard": ("evm", "streamlit"),
    "project_upload": ("files", "sqlite"),
    "semantic_match": ("nlp",),
    "evm_control": ("evm", "llm"),
    "visual_inspection": ("vision",),
    "progress_report": ("sqlite", "vision"),
    "site_report": ("llm",),
    "evm_guide": ("evm",),
    "stitches": ("streamlit", "graphviz"),
    "deviation_board": ("evm", "llm"),
    "user_guide": ("streamlit",),
}

NODE_FONT_PT = 18       # large enough to read on a laptop; the diagram runs top to bottom, so it stays narrow
EDGE_FONT_PT = 15
_PROVIDER_NAMES = {"gemini": "Gemini", "bedrock": "Amazon Bedrock"}


def provider_name() -> str:
    """Display name of the LLM provider configured in src/config.py."""
    return _PROVIDER_NAMES.get(config.LLM_PROVIDER, config.LLM_PROVIDER)


def _models() -> tuple[str, str]:
    if config.LLM_PROVIDER == "bedrock":
        return config.BEDROCK_TEXT_MODEL_ID, config.BEDROCK_VISION_MODEL_ID
    return config.GEMINI_TEXT_MODEL_ID, config.GEMINI_VISION_MODEL_ID


def technology_names() -> dict[str, str]:
    """Names that depend on the configuration: provider, text model and vision model."""
    text_model, vision_model = _models()
    return {"provider": provider_name(), "text_model": text_model, "vision_model": vision_model,
            "embedding_model": config.EMBEDDING_MODEL_NAME}


def tech_label(tech_key: str, lang: str = "en") -> str:
    """Full technology text of a part (may name the model): used on the Stitches page and in the diagram."""
    return t(f"stitch.tech.{tech_key}", lang, **technology_names())


def badge_label(tech_key: str, lang: str = "en") -> str:
    """Short pill text for the page badge. It never contains a number (Req 37.6)."""
    return t(f"badge.{tech_key}", lang, **technology_names())


def page_badges(page_key: str, lang: str = "en") -> list[str]:
    return [badge_label(k, lang) for k in PAGE_TECH.get(page_key, ())]


def part_name(key: str, lang: str = "en") -> str:
    return t(f"stitch.part.{key}.name", lang)


def part_description(key: str, lang: str = "en") -> str:
    return t(f"stitch.part.{key}.desc", lang)


def flow_label(flow: Flow, lang: str = "en") -> str:
    return t(f"stitch.flow.{flow.label_key}", lang)


def _wrap(text: str, width: int = 30) -> str:
    """Break a long technology text into short lines (joined with the DOT line break)."""
    import textwrap
    return "\\n".join(_q(line) for line in textwrap.wrap(text, width=width, break_long_words=False)) or _q(text)


def _q(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def to_dot(lang: str, colors: Mapping[str, str]) -> str:
    """Graphviz DOT text of the diagram. `colors` comes from the app layer (the Palette): surface, border, text,
    accent and background. Every part and every arrow label is written in the selected language."""
    lines = [
        "digraph stitches {",
        f'  graph [rankdir=TB, bgcolor="transparent", pad="0.3", nodesep="0.7", ranksep="0.9"];',
        f'  node [shape=box, style="rounded,filled", fillcolor="{colors["surface"]}", color="{colors["border"]}", '
        f'fontcolor="{colors["text"]}", fontname="Helvetica", fontsize="{NODE_FONT_PT}", penwidth="1.8", margin="0.3,0.18"];',
        f'  edge [color="{colors["accent"]}", fontcolor="{colors["text"]}", fontname="Helvetica", fontsize="{EDGE_FONT_PT}", '
        f'penwidth="1.4"];',
    ]
    for part in PARTS:
        label = f"{_q(part_name(part.key, lang))}\\n{_wrap(tech_label(part.tech_key, lang))}"
        lines.append(f'  {part.key} [label="{label}"];')
    for flow in FLOWS:
        lines.append(f'  {flow.src} -> {flow.dst} [label="{_q(flow_label(flow, lang))}"];')
    lines.append("}")
    return "\n".join(lines)

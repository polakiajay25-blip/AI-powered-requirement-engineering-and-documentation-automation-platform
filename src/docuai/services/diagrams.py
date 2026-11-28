"""Graphviz DOT diagram builders derived from generated project artifacts."""

from __future__ import annotations

import re

from docuai.config.settings import DiagramSettings

_FR_LINE = re.compile(r"^\s*(?:[-*]\s*)?\**(FR-\d+)\**\s*[:\-]\s*(.+)$", re.IGNORECASE)
_ACTOR_HEADER = re.compile(r"\b(?:SYSTEM\s+)?ACTORS\b", re.IGNORECASE)
_DATA_HEADER = re.compile(
    r"DATA REQUIREMENTS|DATABASE ARCHITECTURE|CORE ENTITIES|DATA ENTITIES", re.IGNORECASE
)
_SECTION_BREAK = re.compile(r"^(?:#{1,6}\s+|\d+\.\s+[A-Z][A-Z /&-]{2,})")
_LIST_PREFIX = re.compile(r"^[\s\-*•\d.)]+")
_NON_WORD = re.compile(r"[^\w ]+")
_MIN_ITEM_LENGTH = 3


def _escape(text: str, max_len: int) -> str:
    """Collapse whitespace, truncate, and escape for a quoted DOT label."""
    clean = " ".join(text.split())
    if len(clean) > max_len:
        clean = clean[: max_len - 3].rstrip() + "..."
    return clean.replace("\\", "\\\\").replace('"', '\\"')


def _section_items(text: str, header: re.Pattern[str], limit: int) -> list[str]:
    """Collect list items that follow the first line matching ``header``."""
    items: list[str] = []
    capturing = False
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if not capturing:
            capturing = bool(header.search(line))
            continue
        if _SECTION_BREAK.match(line):
            break
        item = _LIST_PREFIX.sub("", line).split(":", 1)[0].strip(" *_`")
        if len(item) >= _MIN_ITEM_LENGTH:
            items.append(item)
        if len(items) >= limit:
            break
    return items


class DiagramBuilder:
    """Builds themed DOT diagrams from configuration."""

    def __init__(self, cfg: DiagramSettings) -> None:
        self._cfg = cfg
        self._t = cfg.theme

    def _header(
        self,
        node_color: str,
        node_shape: str = "box",
        node_style: str = "filled",
        edge_color: str = "",
    ) -> list[str]:
        t = self._t
        return [
            "digraph {",
            f'  bgcolor="{t.background}"',
            "  rankdir=LR",
            f'  node [color="{node_color}" fontcolor="{t.font_color}" style="{node_style}" '
            f'shape={node_shape} fillcolor="{t.node_fill}" fontname="{t.font_name}"]',
            f'  edge [color="{edge_color or t.edge_color}" arrowhead=vee]',
        ]

    def platform_architecture(self, project_name: str = "") -> str:
        """The DocuAI multi-agent pipeline itself."""
        t = self._t
        title = _escape(project_name or "Project", self._cfg.label_max_length)
        lines = self._header(t.pipeline_node)
        lines += [
            f'  Input [label="Project Idea\\n({title})"]',
            '  Service [label="Service Layer"]',
            '  Graph [label="Multi-Agent Workflow"]',
            '  Analyst [label="Analyst Agent"]',
            '  Req [label="Requirement Agent"]',
            '  SRS [label="SRS Agent"]',
            '  Arch [label="Architecture Agent"]',
            '  QA [label="QA Agent"]',
            f'  RAG [label="FAISS RAG Store" color="{t.rag_node}"]',
            f'  LLM [label="LLM Runtime" color="{t.llm_node}"]',
            f'  DB [label="Project Repository" color="{t.db_node}"]',
            "  Input -> Service -> Graph",
            "  Graph -> Analyst -> Req -> SRS -> Arch -> QA",
            "  Req -> RAG",
            "  LLM -> Graph",
            "  Service -> DB",
            "}",
        ]
        return "\n".join(lines)

    def use_case(self, requirements_text: str, project_name: str = "") -> str:
        """Actors and functional requirements extracted from the requirements document."""
        cfg, t = self._cfg, self._t
        actors = _section_items(requirements_text, _ACTOR_HEADER, cfg.max_actors)
        actors = actors or list(cfg.fallback_actors[: cfg.max_actors])
        use_cases = []
        for raw in (requirements_text or "").splitlines():
            match = _FR_LINE.match(raw)
            if match:
                use_cases.append(f"{match.group(1).upper()}: {match.group(2).strip(' *')}")
                if len(use_cases) >= cfg.max_use_cases:
                    break
        if not use_cases:
            use_cases = [f"Core Workflow ({project_name or 'Project'})"]

        lines = self._header(t.use_case_node, node_shape="ellipse")
        lines += [
            f'  actor_{i} [label="{_escape(a, cfg.label_max_length)}" shape=box '
            f'color="{t.actor_node}"]'
            for i, a in enumerate(actors)
        ]
        lines += [
            f'  uc_{i} [label="{_escape(u, cfg.label_max_length)}"]'
            for i, u in enumerate(use_cases)
        ]
        # Distribute use cases across actors round-robin for a readable layout.
        lines += [f"  actor_{i % len(actors)} -> uc_{i}" for i in range(len(use_cases))]
        lines.append("}")
        return "\n".join(lines)

    def entity_relationship(self, requirements_text: str, architecture_text: str) -> str:
        """Entities extracted from the data sections, linked to the primary entity."""
        cfg, t = self._cfg, self._t
        entities = _section_items(requirements_text, _DATA_HEADER, cfg.max_entities) or (
            _section_items(architecture_text, _DATA_HEADER, cfg.max_entities)
        )
        entities = entities or list(cfg.fallback_entities[: cfg.max_entities])

        lines = self._header(t.entity_node, node_style="rounded,filled", edge_color=t.entity_edge)
        for i, entity in enumerate(entities):
            name = _NON_WORD.sub(" ", entity).strip() or f"Entity {i + 1}"
            lines.append(f'  entity_{i} [label="{_escape(name, cfg.label_max_length)}"]')
        lines += [f"  entity_0 -> entity_{i}" for i in range(1, len(entities))]
        lines.append("}")
        return "\n".join(lines)

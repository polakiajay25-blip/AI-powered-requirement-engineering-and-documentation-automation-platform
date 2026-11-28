"""In-memory TXT, DOCX, and PDF rendering of generated documentation."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from io import BytesIO
from xml.sax.saxutils import escape

from docuai.config.settings import ExportSettings, Settings
from docuai.core.exceptions import ExportError
from docuai.core.logging import get_logger
from docuai.domain.models import ArtifactKind, ExportFormat, ProjectArtifacts

logger = get_logger(__name__)

_MEDIA_TYPES: Mapping[ExportFormat, str] = {
    ExportFormat.TXT: "text/plain; charset=utf-8",
    ExportFormat.DOCX: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ExportFormat.PDF: "application/pdf",
}
_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_BULLET = re.compile(r"^[-*•]\s+(.*)$")
_SLUG_INVALID = re.compile(r"[^a-z0-9]+")
_SLUG_MAX_LENGTH = 48
_TXT_RULE_WIDTH = 60


@dataclass(frozen=True)
class ExportedDocument:
    """Rendered export ready to be streamed to a client."""

    content: bytes
    media_type: str
    filename: str


def slugify(text: str, max_length: int = _SLUG_MAX_LENGTH) -> str:
    """ASCII, filesystem- and header-safe slug."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = _SLUG_INVALID.sub("-", ascii_text.lower()).strip("-")
    return slug[:max_length].rstrip("-")


class ExportService:
    """Renders project artifacts into downloadable documents."""

    def __init__(self, settings: Settings) -> None:
        self._cfg: ExportSettings = settings.export
        self._titles = settings.artifact_titles()
        self._renderers: Mapping[ExportFormat, Callable[[str, ProjectArtifacts], bytes]] = {
            ExportFormat.TXT: self.to_txt,
            ExportFormat.DOCX: self.to_docx,
            ExportFormat.PDF: self.to_pdf,
        }

    # -- public API -------------------------------------------------------------------
    def export(
        self,
        fmt: ExportFormat,
        project_name: str,
        artifacts: ProjectArtifacts,
        project_id: int | None = None,
    ) -> ExportedDocument:
        """Render ``artifacts`` in ``fmt`` and build a safe download filename."""
        try:
            content = self._renderers[fmt](project_name, artifacts)
        except ExportError:
            raise
        except Exception as exc:
            logger.exception("Export to %s failed", fmt.value)
            raise ExportError(f"Failed to generate {fmt.value.upper()} export: {exc}") from exc
        return ExportedDocument(
            content=content,
            media_type=_MEDIA_TYPES[fmt],
            filename=self.filename(fmt, project_name, project_id),
        )

    def filename(self, fmt: ExportFormat, project_name: str, project_id: int | None = None) -> str:
        parts = [self._cfg.filename_prefix, slugify(project_name)]
        if project_id is not None:
            parts.append(str(project_id))
        return f"{'_'.join(p for p in parts if p)}.{fmt.value}"

    # -- renderers --------------------------------------------------------------------
    def _sections(self, artifacts: ProjectArtifacts) -> list[tuple[str, str]]:
        return [
            (self._titles[kind], artifacts.get(kind).strip() or self._cfg.empty_section_text)
            for kind in ArtifactKind
        ]

    def to_txt(self, project_name: str, artifacts: ProjectArtifacts) -> bytes:
        lines = [self._cfg.report_title]
        if project_name.strip():
            lines.append(f"Project: {project_name.strip()}")
        lines.append("=" * _TXT_RULE_WIDTH)
        for title, body in self._sections(artifacts):
            lines.extend(["", title.upper(), "-" * len(title), body])
        return ("\n".join(lines).strip() + "\n").encode("utf-8")

    def to_docx(self, project_name: str, artifacts: ProjectArtifacts) -> bytes:
        from docx import Document

        doc = Document()
        doc.add_heading(self._cfg.report_title, level=0)
        if project_name.strip():
            doc.add_paragraph(f"Project: {project_name.strip()}")
        for title, body in self._sections(artifacts):
            doc.add_heading(title, level=1)
            for raw in body.splitlines():
                line = raw.strip()
                if not line:
                    continue
                heading = _HEADING.match(line)
                bullet = _BULLET.match(line)
                if heading:
                    doc.add_heading(
                        heading.group(2).strip(), level=min(len(heading.group(1)) + 1, 9)
                    )
                elif bullet:
                    doc.add_paragraph(bullet.group(1).strip(), style="List Bullet")
                else:
                    doc.add_paragraph(line)
        buffer = BytesIO()
        doc.save(buffer)
        return buffer.getvalue()

    def to_pdf(self, project_name: str, artifacts: ProjectArtifacts) -> bytes:
        from reportlab.lib.pagesizes import LETTER
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

        cfg = self._cfg
        buffer = BytesIO()
        margin = cfg.pdf_page_margin_points
        doc = SimpleDocTemplate(
            buffer,
            pagesize=LETTER,
            leftMargin=margin,
            rightMargin=margin,
            topMargin=margin,
            bottomMargin=margin,
            title=cfg.report_title,
        )
        base = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "DocuAITitle",
            parent=base["Title"],
            fontSize=cfg.pdf_title_font_size,
            leading=cfg.pdf_title_font_size + 4,
        )
        heading_style = ParagraphStyle(
            "DocuAIHeading",
            parent=base["Heading2"],
            fontSize=cfg.pdf_heading_font_size,
            leading=cfg.pdf_heading_font_size + 4,
            spaceBefore=10,
            spaceAfter=4,
        )
        body_style = ParagraphStyle(
            "DocuAIBody",
            parent=base["BodyText"],
            fontSize=cfg.pdf_body_font_size,
            leading=cfg.pdf_leading,
            spaceAfter=3,
        )

        story: list[object] = [Paragraph(escape(cfg.report_title), title_style), Spacer(1, 8)]
        if project_name.strip():
            story += [
                Paragraph(escape(f"Project: {project_name.strip()}"), body_style),
                Spacer(1, 10),
            ]
        for title, body in self._sections(artifacts):
            story.append(Paragraph(escape(title), heading_style))
            for raw in body.splitlines():
                line = raw.strip()
                if not line:
                    story.append(Spacer(1, 4))
                    continue
                heading = _HEADING.match(line)
                if heading:
                    story.append(Paragraph(escape(heading.group(2).strip()), heading_style))
                else:
                    story.append(Paragraph(escape(line), body_style))
            story.append(Spacer(1, 8))
        doc.build(story)
        return buffer.getvalue()

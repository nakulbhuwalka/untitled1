import logging
import os
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from processor.content_processor import ProcessedPage

logger = logging.getLogger(__name__)


class WikiGenerator:
    """Writes processed pages to a Karpathy-style LLM wiki directory."""

    def __init__(self, output_dir: str, title: str, description: str):
        self.output_dir = Path(output_dir)
        self.title = title
        self.description = description

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(self, pages: list[ProcessedPage]) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)

        by_topic: dict[str, list[ProcessedPage]] = defaultdict(list)
        for page in pages:
            by_topic[page.topic].append(page)

        for topic, topic_pages in by_topic.items():
            topic_pages.sort(key=lambda p: p.title.lower())
            topic_dir = self.output_dir / self._slug(topic)
            topic_dir.mkdir(exist_ok=True)
            for page in topic_pages:
                self._write_page(topic_dir, page)
            self._write_topic_index(topic_dir, topic, topic_pages)

        self._write_root_index(by_topic)
        logger.info(
            "Wiki written to '%s': %d pages across %d topics",
            self.output_dir,
            len(pages),
            len(by_topic),
        )

    # ------------------------------------------------------------------
    # File writers
    # ------------------------------------------------------------------

    def _write_page(self, topic_dir: Path, page: ProcessedPage) -> None:
        filename = self._slug(page.title) + ".md"
        path = topic_dir / filename

        header = self._page_header(page)
        content = header + "\n\n" + page.markdown
        path.write_text(content, encoding="utf-8")

    def _write_topic_index(
        self, topic_dir: Path, topic: str, pages: list[ProcessedPage]
    ) -> None:
        lines = [f"# {topic}\n"]
        lines.append(f"*{len(pages)} article{'s' if len(pages) != 1 else ''}*\n")
        lines.append("---\n")
        for page in pages:
            slug = self._slug(page.title)
            summary_text = f" — {page.summary}" if page.summary else ""
            lines.append(f"- [{page.title}]({slug}.md){summary_text}")
        (topic_dir / "README.md").write_text("\n".join(lines), encoding="utf-8")

    def _write_root_index(self, by_topic: dict[str, list[ProcessedPage]]) -> None:
        now = datetime.utcnow().strftime("%Y-%m-%d")
        total = sum(len(v) for v in by_topic.values())

        lines = [
            f"# {self.title}",
            "",
            f"> {self.description}",
            "",
            f"*Generated on {now} · {total} articles across {len(by_topic)} topics*",
            "",
            "---",
            "",
            "## Topics",
            "",
        ]

        for topic in sorted(by_topic):
            pages = by_topic[topic]
            slug = self._slug(topic)
            lines.append(f"### [{topic}]({slug}/README.md) `{len(pages)} articles`")
            lines.append("")
            # Show up to 5 preview entries per topic
            for page in pages[:5]:
                page_slug = self._slug(page.title)
                summary_text = f": {page.summary}" if page.summary else ""
                lines.append(f"- [{page.title}]({slug}/{page_slug}.md){summary_text}")
            if len(pages) > 5:
                lines.append(f"- *… and {len(pages) - 5} more*")
            lines.append("")

        lines += [
            "---",
            "",
            "## How to navigate",
            "",
            "Each topic folder contains an index (`README.md`) and individual article files.",
            "Articles are sourced from internal Confluence and converted to Markdown.",
            "",
            "```",
            "wiki_output/",
            "├── README.md            ← you are here",
            "├── foundations/",
            "│   ├── README.md",
            "│   └── backpropagation.md",
            "├── architectures/",
            "│   ├── README.md",
            "│   └── transformer-overview.md",
            "└── ...",
            "```",
        ]

        (self.output_dir / "README.md").write_text("\n".join(lines), encoding="utf-8")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _slug(text: str) -> str:
        text = text.lower()
        text = re.sub(r"[^\w\s-]", "", text)
        text = re.sub(r"[\s_]+", "-", text)
        text = re.sub(r"-+", "-", text)
        return text.strip("-")[:80]

    @staticmethod
    def _page_header(page: ProcessedPage) -> str:
        lines = [f"# {page.title}", ""]
        meta: list[str] = []
        if page.author:
            meta.append(f"**Author:** {page.author}")
        if page.updated_date:
            date = page.updated_date[:10]
            meta.append(f"**Updated:** {date}")
        if page.space_name:
            meta.append(f"**Space:** {page.space_name}")
        if page.labels:
            meta.append(f"**Labels:** {', '.join(page.labels)}")
        meta.append(f"**Source:** [{page.url}]({page.url})")
        if page.ancestors:
            breadcrumb = " › ".join(page.ancestors + [page.title])
            meta.append(f"**Path:** {breadcrumb}")
        if meta:
            lines += meta + ["", "---", ""]
        return "\n".join(lines)

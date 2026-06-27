import re
import logging
from dataclasses import dataclass, field
from typing import Optional

from bs4 import BeautifulSoup, Tag
import markdownify

from confluence.models import ConfluencePage

logger = logging.getLogger(__name__)

# Confluence storage-format macro tags to remove entirely
_STRIP_TAGS = {
    "ac:structured-macro",
    "ac:parameter",
    "ac:rich-text-body",
    "ac:plain-text-body",
}

# Confluence macro names whose *content* we still want to keep
_KEEP_CONTENT_MACROS = {"code", "noformat"}


@dataclass
class ProcessedPage:
    id: str
    title: str
    space_key: str
    space_name: str
    url: str
    markdown: str
    topic: str = "Uncategorized"
    summary: str = ""
    author: str = ""
    updated_date: str = ""
    labels: list[str] = field(default_factory=list)
    ancestors: list[str] = field(default_factory=list)
    word_count: int = 0


class ContentProcessor:
    """Converts raw Confluence HTML/storage-format into clean Markdown."""

    def __init__(self, topics: list[dict], strip_macros: bool = True, max_length: int = 0):
        self.topics = topics
        self.strip_macros = strip_macros
        self.max_length = max_length

    def process(self, page: ConfluencePage) -> Optional[ProcessedPage]:
        try:
            html = self._preprocess_html(page.body_html)
            markdown = self._html_to_markdown(html)
            markdown = self._clean_markdown(markdown)

            if self.max_length and len(markdown) > self.max_length:
                markdown = markdown[: self.max_length] + "\n\n*(content truncated)*"

            topic = self._classify_topic(page.title, markdown, page.labels)
            summary = self._extract_summary(markdown)

            return ProcessedPage(
                id=page.id,
                title=page.title,
                space_key=page.space_key,
                space_name=page.space_name,
                url=page.url,
                markdown=markdown,
                topic=topic,
                summary=summary,
                author=page.author,
                updated_date=page.updated_date,
                labels=page.labels,
                ancestors=page.ancestors,
                word_count=len(markdown.split()),
            )
        except Exception:
            logger.exception("Failed to process page '%s'", page.title)
            return None

    # ------------------------------------------------------------------
    # HTML preprocessing
    # ------------------------------------------------------------------

    def _preprocess_html(self, html: str) -> str:
        soup = BeautifulSoup(html, "html.parser")

        # Convert Confluence code macros to <pre><code> blocks
        for macro in soup.find_all("ac:structured-macro"):
            macro_name = macro.get("ac:name", "")
            if macro_name in ("code", "noformat"):
                lang = ""
                for param in macro.find_all("ac:parameter"):
                    if param.get("ac:name") == "language":
                        lang = param.get_text()
                body = macro.find("ac:plain-text-body") or macro.find("ac:rich-text-body")
                code_text = body.get_text() if body else ""
                new_tag = soup.new_tag("pre")
                code_tag = soup.new_tag("code", **{"class": f"language-{lang}"} if lang else {})
                code_tag.string = code_text
                new_tag.append(code_tag)
                macro.replace_with(new_tag)
            elif self.strip_macros:
                macro.decompose()

        # Remove Confluence-specific tags that bleed through
        for tag_name in _STRIP_TAGS:
            for el in soup.find_all(tag_name):
                el.decompose()

        # Unwrap <ac:link> → keep inner text
        for link in soup.find_all("ac:link"):
            link.unwrap()

        # Replace <ac:image> with alt text placeholder
        for img in soup.find_all("ac:image"):
            ri_attachment = img.find("ri:attachment")
            name = ri_attachment.get("ri:filename", "image") if ri_attachment else "image"
            placeholder = soup.new_string(f"[image: {name}]")
            img.replace_with(placeholder)

        return str(soup)

    # ------------------------------------------------------------------
    # Markdown conversion
    # ------------------------------------------------------------------

    @staticmethod
    def _html_to_markdown(html: str) -> str:
        return markdownify.markdownify(
            html,
            heading_style="ATX",
            bullets="-",
            code_language_callback=lambda el: el.get("class", [""])[0].replace("language-", ""),
        )

    @staticmethod
    def _clean_markdown(md: str) -> str:
        # Collapse 3+ blank lines
        md = re.sub(r"\n{3,}", "\n\n", md)
        # Remove zero-width spaces
        md = md.replace("​", "")
        # Strip trailing whitespace on each line
        md = "\n".join(line.rstrip() for line in md.splitlines())
        return md.strip()

    # ------------------------------------------------------------------
    # Classification
    # ------------------------------------------------------------------

    def _classify_topic(self, title: str, markdown: str, labels: list[str]) -> str:
        combined = (title + " " + " ".join(labels) + " " + markdown[:2000]).lower()
        best_topic = "Uncategorized"
        best_score = 0
        for topic in self.topics:
            score = sum(1 for kw in topic["keywords"] if kw in combined)
            if score > best_score:
                best_score = score
                best_topic = topic["name"]
        return best_topic

    # ------------------------------------------------------------------
    # Summary extraction
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_summary(markdown: str, max_chars: int = 300) -> str:
        for line in markdown.splitlines():
            line = line.strip()
            # Skip headings and empty lines
            if line and not line.startswith("#") and not line.startswith("```"):
                return line[:max_chars] + ("…" if len(line) > max_chars else "")
        return ""

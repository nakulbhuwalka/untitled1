from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ConfluenceSpace:
    key: str
    name: str
    url: str
    description: str = ""


@dataclass
class ConfluencePage:
    id: str
    title: str
    space_key: str
    space_name: str
    body_html: str
    url: str
    author: str = ""
    created_date: str = ""
    updated_date: str = ""
    labels: list[str] = field(default_factory=list)
    parent_title: Optional[str] = None
    ancestors: list[str] = field(default_factory=list)

    def has_keyword(self, keywords: list[str]) -> bool:
        text = (self.title + " " + " ".join(self.labels)).lower()
        return any(kw.lower() in text for kw in keywords)

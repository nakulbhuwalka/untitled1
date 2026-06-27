import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from processor.content_processor import ProcessedPage
from generator.wiki_generator import WikiGenerator


def _make_processed(**kwargs) -> ProcessedPage:
    defaults = dict(
        id="1",
        title="Attention Is All You Need",
        space_key="ML",
        space_name="Machine Learning",
        url="https://example.atlassian.net/wiki/pages/1",
        markdown="## Overview\n\nThe transformer uses self-attention.\n",
        topic="Architectures",
        summary="The transformer uses self-attention.",
        author="Jane Doe",
        updated_date="2024-01-15T10:00:00Z",
        labels=["transformer", "attention"],
        ancestors=["ML Home", "Architectures"],
        word_count=50,
    )
    defaults.update(kwargs)
    return ProcessedPage(**defaults)


def test_generates_files():
    with tempfile.TemporaryDirectory() as tmpdir:
        gen = WikiGenerator(tmpdir, "Test Wiki", "A test wiki.")
        pages = [
            _make_processed(),
            _make_processed(id="2", title="BERT Overview", topic="Architectures", summary="BERT intro."),
            _make_processed(id="3", title="Fine-Tuning with LoRA", topic="Fine-Tuning", summary="LoRA intro."),
        ]
        gen.generate(pages)

        out = Path(tmpdir)
        assert (out / "README.md").exists()
        assert (out / "architectures" / "README.md").exists()
        assert (out / "architectures" / "attention-is-all-you-need.md").exists()
        assert (out / "architectures" / "bert-overview.md").exists()
        assert (out / "fine-tuning" / "fine-tuning-with-lora.md").exists()


def test_root_index_content():
    with tempfile.TemporaryDirectory() as tmpdir:
        gen = WikiGenerator(tmpdir, "LLM Wiki", "A wiki about LLMs.")
        pages = [_make_processed(), _make_processed(id="2", title="GPT Architecture", topic="Architectures")]
        gen.generate(pages)

        readme = (Path(tmpdir) / "README.md").read_text()
        assert "LLM Wiki" in readme
        assert "Architectures" in readme
        assert "Attention Is All You Need" in readme


def test_page_header_metadata():
    with tempfile.TemporaryDirectory() as tmpdir:
        gen = WikiGenerator(tmpdir, "Wiki", "desc")
        page = _make_processed(author="Alice", updated_date="2024-03-01", labels=["llm"])
        gen.generate([page])

        md = (Path(tmpdir) / "architectures" / "attention-is-all-you-need.md").read_text()
        assert "Alice" in md
        assert "2024-03-01" in md
        assert "llm" in md


def test_slug_generation():
    assert WikiGenerator._slug("Attention Is All You Need") == "attention-is-all-you-need"
    assert WikiGenerator._slug("GPT-4 & Friends!") == "gpt-4-friends"
    assert WikiGenerator._slug("  Spaced   Title  ") == "spaced-title"

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from confluence.models import ConfluencePage
from processor.content_processor import ContentProcessor

TOPICS = [
    {"name": "Architectures", "keywords": ["transformer", "attention", "gpt"]},
    {"name": "Training", "keywords": ["training", "gradient", "optimizer"]},
    {"name": "RAG & Retrieval", "keywords": ["rag", "retrieval", "embedding"]},
]


def _make_page(**kwargs) -> ConfluencePage:
    defaults = dict(
        id="1",
        title="Test Page",
        space_key="ENG",
        space_name="Engineering",
        body_html="<p>Some content about transformers.</p>",
        url="https://example.atlassian.net/wiki/pages/1",
        labels=[],
        ancestors=[],
    )
    defaults.update(kwargs)
    return ConfluencePage(**defaults)


def test_basic_processing():
    proc = ContentProcessor(topics=TOPICS)
    page = _make_page(body_html="<h2>Overview</h2><p>The transformer architecture uses attention.</p>")
    result = proc.process(page)
    assert result is not None
    assert "transformer" in result.markdown.lower()
    assert result.topic == "Architectures"


def test_code_block_preserved():
    proc = ContentProcessor(topics=TOPICS)
    html = """
    <ac:structured-macro ac:name="code">
      <ac:parameter ac:name="language">python</ac:parameter>
      <ac:plain-text-body>x = torch.nn.Transformer()</ac:plain-text-body>
    </ac:structured-macro>
    """
    page = _make_page(body_html=html)
    result = proc.process(page)
    assert result is not None
    assert "Transformer" in result.markdown


def test_topic_classification_by_label():
    proc = ContentProcessor(topics=TOPICS)
    page = _make_page(
        title="Internal Notes",
        body_html="<p>Nothing useful here.</p>",
        labels=["rag", "vector-store"],
    )
    result = proc.process(page)
    assert result is not None
    assert result.topic == "RAG & Retrieval"


def test_summary_extraction():
    proc = ContentProcessor(topics=TOPICS)
    page = _make_page(
        body_html="<h1>Header</h1><p>This is the first real paragraph about gradient descent.</p>"
    )
    result = proc.process(page)
    assert result is not None
    assert "gradient" in result.summary.lower()


def test_max_length_truncation():
    proc = ContentProcessor(topics=TOPICS, max_length=50)
    page = _make_page(body_html="<p>" + "word " * 200 + "</p>")
    result = proc.process(page)
    assert result is not None
    assert len(result.markdown) <= 80  # truncated + "*(content truncated)*"
    assert "truncated" in result.markdown


def test_macro_stripped():
    proc = ContentProcessor(topics=TOPICS, strip_macros=True)
    html = """
    <p>Good content here.</p>
    <ac:structured-macro ac:name="jira">
      <ac:parameter ac:name="key">ENG-123</ac:parameter>
    </ac:structured-macro>
    <p>More good content.</p>
    """
    page = _make_page(body_html=html)
    result = proc.process(page)
    assert result is not None
    assert "ENG-123" not in result.markdown
    assert "Good content" in result.markdown

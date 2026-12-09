import pytest

from stack_trends.text import html_to_text


@pytest.mark.parametrize(
    ("html", "text"),
    [
        ("", ""),
        ("<p>One</p><p>Two</p>", "One\n\nTwo"),
        ("<p>Fish &amp; chips</p>", "Fish & chips"),
        ("<p>  lots   of\n spaces </p>", "lots of spaces"),
        ("<ul><li>One</li><li>Two</li></ul>", "- One\n- Two"),
        ("<p>Use <strong>Python</strong> daily</p>", "Use Python daily"),
        # An escaped tag in real HTML is text, not markup.
        ("<p>Write &lt;div&gt; by hand</p>", "Write <div> by hand"),
    ],
)
def test_html_to_text(html: str, text: str) -> None:
    assert html_to_text(html) == text

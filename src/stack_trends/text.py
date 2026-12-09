"""HTML to plain text for posting descriptions, shared by the collectors."""

import re
from html.parser import HTMLParser

_BLOCK_TAGS = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr"}
_BLANK_LINES = re.compile(r"\n{3,}")
_WHITESPACE = re.compile(r"\s+")


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _BLOCK_TAGS:
            self.parts.append("\n")
        if tag == "li":
            self.parts.append("- ")

    def handle_endtag(self, tag: str) -> None:
        # Items already start on a new line, so closing them adds nothing and
        # a list stays one item per line, without blank lines between them.
        if tag in _BLOCK_TAGS and tag != "li":
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        # In HTML a newline in the source is just a space. Line breaks come only
        # from block tags, so collapse whitespace here and keep single spaces
        # at the edges ("in <strong>Python</strong>" must not become "inPython").
        self.parts.append(_WHITESPACE.sub(" ", data))


def html_to_text(html: str) -> str:
    """Plain text from an HTML fragment, keeping paragraphs and list items.

    Plain text costs fewer LLM tokens, and the content hash stays the same
    when only the markup changes. The input must be real HTML: a source that
    escapes its HTML has to unescape it first.
    """
    parser = _TextExtractor()
    parser.feed(html)
    parser.close()
    lines = (" ".join(line.split()) for line in "".join(parser.parts).splitlines())
    return _BLANK_LINES.sub("\n\n", "\n".join(lines)).strip()

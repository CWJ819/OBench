"""Read static HTML and extract text or rendered pages from PDF bytes."""

from html.parser import HTMLParser
import re

import pymupdf


# HTMLParser tolerates broken start tags. Validate their original spelling
# before using its recovered tree for text extraction.
_START_TAG = re.compile(
    r"""<[a-zA-Z][a-zA-Z0-9_.:-]*(?:\s+[^\s"'<>/=`]+"""
    r"""(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'=<>`]+))?)*\s*/?>"""
)


class _HtmlSyntaxCheck(HTMLParser):
    _explicit_tags = {"html", "head", "body", "script", "style", "title", "textarea", "template"}

    def __init__(self):
        super().__init__()
        self.open_tags = []

    def handle_starttag(self, tag, attrs):
        if not _START_TAG.fullmatch(self.get_starttag_text()):
            raise ValueError(f"Malformed HTML start tag <{tag}> at line {self.getpos()[0]}")
        if tag in self._explicit_tags:
            # HTML permits omitted head/body end tags.
            if tag == "body" and self.open_tags and self.open_tags[-1] == "head":
                self.open_tags.pop()
            self.open_tags.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag in self._explicit_tags:
            raise ValueError(f"Unexpected self-closing HTML tag <{tag}/>")

    def handle_endtag(self, tag):
        if tag not in self._explicit_tags:
            return
        if tag == "html" and self.open_tags and self.open_tags[-1] in {"head", "body"}:
            self.open_tags.pop()
        if not self.open_tags or self.open_tags[-1] != tag:
            raise ValueError(f"Unexpected HTML end tag </{tag}> at line {self.getpos()[0]}")
        self.open_tags.pop()

    def close(self):
        super().close()
        if any(tag not in {"html", "head", "body"} for tag in self.open_tags):
            raise ValueError("Unclosed HTML element")


def pdf_text(data):
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        return "\n".join(page.get_text(sort=True) for page in doc)


def render_pdf_page(data, index=0, *, dpi=144):
    """Return one page as PNG bytes, including raster and vector marks."""
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        return doc[index].get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False).tobytes("png")


def html_text(data):
    """Extract static body text, excluding explicitly hidden elements."""
    from bs4 import BeautifulSoup

    source = data.decode("utf-8-sig")
    syntax = _HtmlSyntaxCheck()
    syntax.feed(source)
    syntax.close()
    soup = BeautifulSoup(source, "html.parser")
    if soup.find() is None:
        raise ValueError("Expected HTML markup")
    body = soup.body.extract() if soup.body is not None else soup
    for node in body.select("head, script, style, template, [hidden]"):
        if node.parent is not None:
            node.decompose()
    if body.has_attr("hidden"):
        return ""
    return body.get_text(" ", strip=True)


def pdf_tables(data):
    """Extract candidate tables in page order, retaining their page indices."""
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        return [
            (page.number, table.extract())
            for page in doc
            for table in page.find_tables().tables
        ]

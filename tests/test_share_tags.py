"""Every page carries a link preview, and a shared label keeps its address."""
from __future__ import annotations

import pathlib
import re

DOCS = pathlib.Path(__file__).resolve().parent.parent / "docs"
SITE = "https://housinglabel.dev/"


def test_every_page_has_a_preview_and_is_in_the_sitemap():
    sitemap = (DOCS / "sitemap.xml").read_text()
    for page in DOCS.glob("*.html"):
        text = page.read_text(encoding="utf-8")
        for tag in ("og:title", "og:description", "og:image"):
            assert f'property="{tag}" content="' in text, (page.name, tag)
        image = re.search(r'og:image" content="([^"]+)"', text)[1]
        assert (DOCS / image.removeprefix(SITE)).is_file(), (page.name, image)
        url = SITE + ("" if page.name == "index.html" else page.name)
        assert f"<loc>{url}</loc>" in sitemap, page.name
        assert f'rel="canonical" href="{url}"' in text, page.name
        # og:url tells an app to share that URL instead of the link it was given,
        # which on the label page would drop the address the reader meant to share.
        assert 'property="og:url"' not in text, page.name

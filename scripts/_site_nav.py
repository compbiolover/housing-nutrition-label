"""The website's menu, in one place. ``sync_docs.py`` writes it into the hand-written
pages; ``build_coverage.py`` and ``measure_accuracy.py`` put it in theirs."""
from __future__ import annotations

NAV = [("label.html", "Score a home"),
       ("methodology.html", "How it works"),
       ("examples.html", "Examples"),
       ("accuracy.html", "Accuracy"),
       ("coverage.html", "Coverage"),
       ("setup.html", "Setup"),
       ("reference.html", "Reference"),
       ("https://github.com/compbiolover/housing-nutrition-label", "GitHub")]

PREFETCH = '{"prefetch": [{"where": {"href_matches": "/*"}, "eagerness": "moderate"}]}'


def nav_html(page: str) -> str:
    """The ``<nav>`` for ``page``, with its own link marked as the current one."""
    current = ' class="active" aria-current="page"'
    links = "\n".join(f'    <li><a href="{href}"{current if href == page else ""}>{text}</a></li>'
                      for href, text in NAV)
    return f"""<nav aria-label="Main">
  <a href="index.html" class="logo">HousingLabel.dev</a>
  <button class="hamburger" aria-label="Menu"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M3 12h18M3 18h18"/></svg></button>
  <ul>
{links}
  </ul>
</nav>
<!-- Fetches a page when its link is hovered or pressed, so it opens at once. -->
<script type="speculationrules">{PREFETCH}</script>"""

"""Parser HelloWork (https://www.hellowork.com/fr-fr/emplois/<id>.html)."""
from __future__ import annotations

from html.parser import HTMLParser

from .base import JobInfo, JobParser, clean_text, job_posting_info


class _HeaderParser(HTMLParser):
    """Lit l'en-tête de l'annonce :

    <h1><span data-cy="jobTitle">Intitulé</span>
        <a href="/fr-fr/entreprises/…">Entreprise</a></h1>
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._h1_depth = 0
        self._capture: tuple[str, str] | None = None  # (champ, balise fermante)
        self.parts: dict[str, list[str]] = {"title": [], "company": []}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "h1":
            self._h1_depth += 1
        if self._capture:
            return
        if attrs.get("data-cy") == "jobTitle" and not self.parts["title"]:
            self._capture = ("title", tag)
        elif (self._h1_depth and tag == "a" and not self.parts["company"]
              and "/entreprises/" in (attrs.get("href") or "")):
            self._capture = ("company", tag)

    def handle_endtag(self, tag):
        if self._capture and tag == self._capture[1]:
            self._capture = None
        if tag == "h1":
            self._h1_depth = max(0, self._h1_depth - 1)

    def handle_data(self, data):
        if self._capture:
            self.parts[self._capture[0]].append(data)


class HelloWorkParser(JobParser):
    name = "HelloWork"
    domains = ("hellowork.com",)

    def parse(self, html: str, url: str) -> JobInfo:
        # 1. Données structurées JobPosting (les plus fiables).
        info = job_posting_info(html)
        if info.title and info.company:
            return info
        # 2. Repli : en-tête <h1> de la page.
        header = _HeaderParser()
        try:
            header.feed(html)
            header.close()
        except Exception:  # noqa: BLE001 - HTML arbitraire : on garde ce qui a été lu
            pass
        return JobInfo(
            info.title or clean_text("".join(header.parts["title"])),
            info.company or clean_text("".join(header.parts["company"])),
        )

"""Import de l'intitulé du poste et de l'entreprise depuis l'URL d'une annonce.

Chaque site d'emploi a son parser (voir `base.JobParser`) ; celui à utiliser est
choisi d'après le domaine de l'URL. Pour prendre en charge un nouveau site : écrire
une sous-classe de `JobParser` et l'ajouter à `PARSERS`.

`import_job_info()` ne lève pas d'exception : le résultat porte un message lisible.
"""
from __future__ import annotations

from typing import NamedTuple
from urllib.parse import urlparse

from .. import scraper
from .base import JobInfo, JobParser
from .hellowork import HelloWorkParser

PARSERS: list[JobParser] = [
    HelloWorkParser(),
]


class ImportResult(NamedTuple):
    ok: bool
    info: JobInfo
    message: str


def get_parser(url: str | None) -> JobParser | None:
    """Parser adapté à `url`, ou None si le site n'est pas pris en charge."""
    if not scraper.is_http_url(url):
        return None
    return next((p for p in PARSERS if p.matches(url.strip())), None)


def supported_sites() -> str:
    return ", ".join(p.name for p in PARSERS)


def _fail(message: str) -> ImportResult:
    return ImportResult(False, JobInfo(), message)


def import_job_info(url: str | None) -> ImportResult:
    """Télécharge l'annonce et en extrait l'intitulé du poste et l'entreprise."""
    url = (url or "").strip()
    if not scraper.is_http_url(url):
        return _fail("Saisissez d'abord l'URL http(s) de l'annonce.")
    parser = get_parser(url)
    if parser is None:
        host = urlparse(url).hostname or url
        return _fail(f"Import non disponible pour {host} "
                     f"(sites pris en charge : {supported_sites()}).")

    errors: list[str] = []
    # HTTP simple d'abord, puis navigateur headless si la page est vide ou bloquée.
    for fetch in (scraper._fetch_http, scraper._fetch_browser):
        page, error = fetch(url)
        if page is None:
            errors.append(error)
            continue
        if page.http_status in (404, 410):
            return _fail(f"Annonce introuvable ou expirée (HTTP {page.http_status}).")
        try:
            info = parser.parse(page.html, page.url)
        except Exception:  # noqa: BLE001 - un parser ne doit pas casser l'interface
            info = JobInfo()
        if info.found:
            missing = [label for label, value in
                       (("l'intitulé", info.title), ("l'entreprise", info.company))
                       if not value]
            message = f"Informations importées depuis {parser.name}."
            if missing:
                message += f" Introuvable : {' et '.join(missing)}."
            return ImportResult(True, info, message)
        errors.append(f"informations absentes de la page (via {page.via})")

    return _fail(f"Import impossible : {' ; '.join(errors)}.")


__all__ = ["HelloWorkParser", "ImportResult", "JobInfo", "JobParser", "PARSERS", "get_parser",
           "import_job_info", "supported_sites"]

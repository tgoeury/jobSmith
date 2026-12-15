"""Tests de l'import intitulé / entreprise depuis l'URL d'une annonce (sans réseau)."""
from __future__ import annotations

import pytest

from assistant_emploi import parsers, scraper
from assistant_emploi.parsers import HelloWorkParser, get_parser, import_job_info

HW_URL = "https://www.hellowork.com/fr-fr/emplois/81534707.html"

# Extraits fidèles à la page HelloWork réelle : attribut `type` encodé en entités,
# accents encodés dans le HTML mais pas dans le JSON-LD.
HW_JSON_LD = (
    '<script type="application/ld&#x2B;json">'
    '{"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":'
    '[{"@type":"ListItem","name":"Senior Data Scientist - IA G\\u00E9n\\u00E9rative H/F",'
    '"position":6}]}</script>'
    '<script type="application/ld&#x2B;json">'
    '{"@context":"https://schema.org","@type":"JobPosting",'
    '"title":"Senior Data Scientist - IA Générative H/F",'
    '"description":"<h2>Les missions du poste</h2><p>…</p>",'
    '"hiringOrganization":{"@type":"Organization","name":"Devoteam France",'
    '"sameAs":"https://www.hellowork.com/fr-fr/entreprises/devoteam-france-92453.html"}}'
    "</script>"
)
HW_HEADER = (
    '<h1 id="main-content" class="inline">'
    '<span class="block typo-xl" data-cy="jobTitle">'
    "Senior Data Scientist - IA G&#xE9;n&#xE9;rative H/F</span>\n"
    '    <a href="/fr-fr/entreprises/devoteam-france-92453.html" '
    'class="typo-s link-underline" title="Devoteam France recrutement">'
    "Devoteam France</a></h1>"
)


def _html(head: str = "", body: str = "") -> str:
    return f"<html><head><title>Offre | Hellowork</title>{head}</head><body>{body}</body></html>"


# ---------------------------------------------------------------------------
# Choix du parser selon l'URL
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "url,expected",
    [
        (HW_URL, HelloWorkParser),
        ("https://hellowork.com/fr-fr/emplois/1.html", HelloWorkParser),
        ("  " + HW_URL + "  ", HelloWorkParser),
        ("https://www.apec.fr/offre/123", None),
        ("https://evilhellowork.com/fr-fr/emplois/1.html", None),
        ("Candidatures FT", None),
        (None, None),
    ],
)
def test_get_parser(url, expected):
    parser = get_parser(url)
    if expected is None:
        assert parser is None
    else:
        assert isinstance(parser, expected)


# ---------------------------------------------------------------------------
# Parser HelloWork
# ---------------------------------------------------------------------------

def test_hellowork_from_json_ld():
    info = HelloWorkParser().parse(_html(head=HW_JSON_LD), HW_URL)
    assert info.title == "Senior Data Scientist - IA Générative H/F"
    assert info.company == "Devoteam France"


def test_hellowork_from_header_without_json_ld():
    info = HelloWorkParser().parse(_html(body=HW_HEADER), HW_URL)
    assert info.title == "Senior Data Scientist - IA Générative H/F"
    assert info.company == "Devoteam France"


def test_hellowork_full_page():
    info = HelloWorkParser().parse(_html(head=HW_JSON_LD, body=HW_HEADER), HW_URL)
    assert info == ("Senior Data Scientist - IA Générative H/F", "Devoteam France")


def test_hellowork_unrelated_page_finds_nothing():
    info = HelloWorkParser().parse(_html(body="<h1>Toutes nos offres</h1>"), HW_URL)
    assert not info.found


# ---------------------------------------------------------------------------
# import_job_info : récupération + parsing (réseau simulé)
# ---------------------------------------------------------------------------

@pytest.fixture
def fetchers(monkeypatch):
    calls = {"http": 0, "browser": 0}
    pages = {"http": (None, "échec"), "browser": (None, "indisponible")}

    def fake_http(_url):
        calls["http"] += 1
        return pages["http"]

    def fake_browser(_url):
        calls["browser"] += 1
        return pages["browser"]

    monkeypatch.setattr(scraper, "_fetch_http", fake_http)
    monkeypatch.setattr(scraper, "_fetch_browser", fake_browser)
    return pages, calls


def _page(html: str, status: int = 200, via: str = "http") -> scraper._Page:
    return scraper._Page(html, HW_URL, status, via)


def test_import_success_over_http(fetchers):
    pages, calls = fetchers
    pages["http"] = (_page(_html(head=HW_JSON_LD, body=HW_HEADER)), "")
    result = import_job_info(HW_URL)
    assert result.ok
    assert result.info == ("Senior Data Scientist - IA Générative H/F", "Devoteam France")
    assert "HelloWork" in result.message
    assert calls["browser"] == 0


def test_import_falls_back_to_browser(fetchers):
    pages, calls = fetchers
    pages["http"] = (_page("Just a moment...", status=403), "")
    pages["browser"] = (_page(_html(body=HW_HEADER), via="navigateur"), "")
    result = import_job_info(HW_URL)
    assert result.ok and result.info.company == "Devoteam France"
    assert calls["browser"] == 1


def test_import_reports_missing_field(fetchers):
    pages, _calls = fetchers
    pages["http"] = (_page(_html(body='<span data-cy="jobTitle">Data Engineer</span>')), "")
    result = import_job_info(HW_URL)
    assert result.ok
    assert result.info == ("Data Engineer", None)
    assert "l'entreprise" in result.message


def test_import_expired_ad(fetchers):
    pages, calls = fetchers
    pages["http"] = (_page("Offre introuvable", status=404), "")
    result = import_job_info(HW_URL)
    assert not result.ok and "404" in result.message
    assert calls["browser"] == 0


def test_import_nothing_found(fetchers):
    pages, _calls = fetchers
    pages["http"] = (_page(_html(body="<p>vide</p>")), "")
    result = import_job_info(HW_URL)
    assert not result.ok
    assert result.info == (None, None)


def test_import_unsupported_site_does_not_fetch(fetchers):
    _pages, calls = fetchers
    result = import_job_info("https://www.apec.fr/offre/123")
    assert not result.ok
    assert "www.apec.fr" in result.message and "HelloWork" in result.message
    assert calls == {"http": 0, "browser": 0}


@pytest.mark.parametrize("value", ["", None, "Candidatures FT"])
def test_import_requires_http_url(fetchers, value):
    _pages, calls = fetchers
    assert not import_job_info(value).ok
    assert calls["http"] == 0


def test_parser_exception_is_contained(fetchers, monkeypatch):
    pages, _calls = fetchers
    pages["http"] = (_page(_html(head=HW_JSON_LD)), "")

    def boom(self, html, url):
        raise RuntimeError("bug")

    monkeypatch.setattr(parsers.HelloWorkParser, "parse", boom)
    assert not import_job_info(HW_URL).ok

"""Socle commun des parsers d'annonces (un parser par site d'emploi)."""
from __future__ import annotations

import html as html_lib
import json
import re
from typing import NamedTuple
from urllib.parse import urlparse

from .. import scraper


class JobInfo(NamedTuple):
    """Informations extraites d'une annonce (None si introuvable)."""

    title: str | None = None
    company: str | None = None

    @property
    def found(self) -> bool:
        return bool(self.title or self.company)


class JobParser:
    """Parser d'un site d'emploi.

    Une sous-classe déclare les domaines qu'elle prend en charge (`domains`, les
    sous-domaines sont acceptés) et implémente `parse()`.
    """

    name: str = ""
    domains: tuple[str, ...] = ()

    def matches(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return any(host == d or host.endswith("." + d) for d in self.domains)

    def parse(self, html: str, url: str) -> JobInfo:
        raise NotImplementedError


def clean_text(value) -> str | None:
    """Décode les entités HTML, compacte les espaces ; None si vide."""
    if value is None:
        return None
    text = re.sub(r"\s+", " ", html_lib.unescape(str(value))).strip()
    return text or None


def job_posting_info(html: str) -> JobInfo:
    """Intitulé et entreprise du premier JobPosting schema.org (JSON-LD) de la page."""
    for block in scraper._parse(html).ld_blocks:
        try:
            data = json.loads(block.strip(), strict=False)
        except ValueError:
            continue
        for obj in scraper._iter_ld_objects(data):
            kind = obj.get("@type")
            kinds = kind if isinstance(kind, list) else [kind]
            if "JobPosting" in kinds:
                return JobInfo(
                    clean_text(scraper._ld_text(obj.get("title"))),
                    clean_text(scraper._ld_text(obj.get("hiringOrganization"))),
                )
    return JobInfo()

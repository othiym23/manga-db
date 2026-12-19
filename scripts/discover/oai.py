"""NDL OAI-PMH ListRecords pages (design D1).

Reply shape (recorded 2026-12-13, tests/discover/fixtures/): an OAI-PMH
envelope with responseDate and a ListRecords of records. A live record's
metadata is rdf:RDF holding one dcndl:BibResource that carries the bibliographic
fields as direct children: dcterms:title (plain text; nested dcterms:title
inside tableOfContents are chapters), dcterms:identifier typed .../ISBN,
dcterms:publisher/foaf:Agent/foaf:name (often repeated verbatim),
dcndl:volume/rdf:Description/rdf:value, dcndl:edition (plain text) and
dcterms:issued. A deleted record is a header with status="deleted" and no
metadata. The last page of a list has an empty resumptionToken that still
carries completeListSize.
"""

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime

import isbn as isbn_mod
from ndl import Candidate

ENDPOINT = "https://ndlsearch.ndl.go.jp/api/oaipmh"
SET = "jpro-book"
PREFIX = "dcndl"

_NS = {
    "oai": "http://www.openarchives.org/OAI/2.0/",
    "dcterms": "http://purl.org/dc/terms/",
    "dcndl": "http://ndl.go.jp/dcndl/terms/",
    "foaf": "http://xmlns.com/foaf/0.1/",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
}
_ISBN_TYPE = "http://ndl.go.jp/dcndl/terms/ISBN"
_DATATYPE = "{" + _NS["rdf"] + "}datatype"
_STAMP = "%Y-%m-%dT%H:%M:%SZ"


class OaiError(Exception):
    """An OAI-PMH <error> reply (badResumptionToken, badArgument, ...)."""

    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Record(Candidate):
    """A Candidate from OAI-PMH; issued is dcterms:issued, W3CDTF ("2027-01-10")."""


@dataclass(frozen=True)
class OaiPage:
    records: list[Record]
    token: str | None  # None on the last page (empty or absent token)
    complete_list_size: int | None
    response_date: datetime  # NDL's clock, timezone-aware UTC


def _text(el: ET.Element | None) -> str | None:
    return None if el is None or el.text is None else el.text.strip() or None


def _record(rec: ET.Element) -> Record | None:
    header = rec.find("oai:header", _NS)
    if header is not None and header.get("status") == "deleted":
        return None
    res = next(
        (
            r
            for r in rec.iterfind(".//dcndl:BibResource", _NS)
            if r.find("dcterms:title", _NS) is not None
        ),
        None,
    )
    if res is None:
        return None
    isbns = {
        n
        for ident in res.findall("dcterms:identifier", _NS)
        if ident.get(_DATATYPE) == _ISBN_TYPE and ident.text
        if (n := isbn_mod.normalize(ident.text)) is not None
    }
    names = dict.fromkeys(
        t
        for name in res.findall("dcterms:publisher/foaf:Agent/foaf:name", _NS)
        if (t := _text(name))
    )
    return Record(
        _text(res.find("dcterms:title", _NS)) or "",
        _text(res.find("dcndl:volume/rdf:Description/rdf:value", _NS)),
        " / ".join(names),
        frozenset(isbns),
        _text(res.find("dcndl:edition", _NS)),
        issued=_text(res.find("dcterms:issued", _NS)),
        record_id=_text(header.find("oai:identifier", _NS))
        if header is not None
        else None,
    )


def parse_oai(xml: bytes) -> OaiPage:
    """One ListRecords page; deleted records are dropped."""
    root = ET.fromstring(xml)
    stamp = _text(root.find("oai:responseDate", _NS))
    if stamp is None:
        raise ValueError("OAI-PMH reply has no responseDate")
    response_date = datetime.strptime(stamp, _STAMP).replace(tzinfo=UTC)
    error = root.find("oai:error", _NS)
    if error is not None:
        code = error.get("code") or ""
        if code != "noRecordsMatch":
            raise OaiError(code, (error.text or "").strip())
        return OaiPage([], None, 0, response_date)  # a legitimately empty window
    records = [
        r
        for rec in root.iterfind(".//oai:ListRecords/oai:record", _NS)
        if (r := _record(rec)) is not None
    ]
    tok = root.find(".//oai:ListRecords/oai:resumptionToken", _NS)
    size = tok.get("completeListSize") if tok is not None else None
    return OaiPage(
        records,
        _text(tok),
        int(size) if size else None,
        response_date,
    )


def _fmt(t: datetime) -> str:
    return t.astimezone(UTC).strftime(_STAMP)


def list_params(start: datetime, until: datetime | None) -> dict[str, str]:
    params = {
        "verb": "ListRecords",
        "metadataPrefix": PREFIX,
        "set": SET,
        "from": _fmt(start),
    }
    if until is not None:
        params["until"] = _fmt(until)
    return params


def resume_params(token: str) -> dict[str, str]:
    return {"verb": "ListRecords", "resumptionToken": token}

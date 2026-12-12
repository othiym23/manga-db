"""NDL SRU lookup of creators' 典拠ID by ISBN: transport constants and parser.

Reply shape (captured live, read-only, 2026-12-11; one GET; fixture
tests/load/fixtures/sru_isbn_9784591151662.xml, the whole reply):
    https://ndlsearch.ndl.go.jp/api/sru
    operation=searchRetrieve  version=1.2  recordSchema=dcndl
    recordPacking=xml  query=isbn=9784591151662 AND dpid=iss-ndl-opac
    User-Agent: manga-db-loader/0.1   -> HTTP 200, numberOfRecords 1.
The combined isbn= AND dpid= query is accepted. The reply is an SRW
searchRetrieveResponse (default namespace http://www.loc.gov/zing/srw/); each
records/record/recordData holds an rdf:RDF with a dcndl:BibResource, whose
dcterms:creator children each wrap one foaf:Agent: rdf:about is the authority
URI (http://id.ndl.go.jp/auth/entity/<id>), foaf:name is the "姓, 名" form and
dcndl:transcription its reading. Publishers and libraries are foaf:Agent too,
but outside dcterms:creator and without rdf:about. The record's own
recordSchema says info:srw/schema/1/dc-v1.1 although dcndl was requested.
"""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

SRU = "https://ndlsearch.ndl.go.jp/api/sru"

_NS = {
    "srw": "http://www.loc.gov/zing/srw/",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "dcterms": "http://purl.org/dc/terms/",
    "dcndl": "http://ndl.go.jp/dcndl/terms/",
    "foaf": "http://xmlns.com/foaf/0.1/",
}
_ABOUT = "{" + _NS["rdf"] + "}about"
_AUTH = re.compile(r"^http://id\.ndl\.go\.jp/auth/entity/([0-9]+)$")
_DATE = re.compile(r", (\d{4}-(?:\d{4})?)$")


@dataclass(frozen=True)
class Agent:
    id: str
    name: str
    reading: str | None


def _text(agent: ET.Element, tag: str) -> str | None:
    found = agent.find(tag, _NS)
    text = None if found is None or found.text is None else found.text.strip()
    return text or None


def parse(xml: bytes) -> list[list[Agent]]:
    """The creators of each record, in reply order; an agent counts only with
    an NDL authority URI in rdf:about."""
    out = []
    for record in ET.fromstring(xml).iter("{" + _NS["srw"] + "}record"):
        agents = []
        for agent in record.findall(".//dcterms:creator/foaf:Agent", _NS):
            found = _AUTH.match(agent.get(_ABOUT, ""))
            name = _text(agent, "foaf:name")
            if found and name:
                agents.append(
                    Agent(found.group(1), name, _text(agent, "dcndl:transcription"))
                )
        out.append(agents)
    return out


def strip_date(text: str) -> tuple[str, str | None]:
    """Split a trailing date qualifier (", 1982-", ", 1982-2020") from a name."""
    found = _DATE.search(text)
    return (text[: found.start()], found.group(1)) if found else (text, None)

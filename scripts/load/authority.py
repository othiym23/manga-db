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

decide and run follow design.md, "load:authority" (ADR-009 §6): the 典拠ID is
set only on a sure match, every other outcome is listed for review, names and
readings are never changed, and NDL trouble never fails the caller.

What run reads from each successful reply (its records and their creators,
not the document) is kept in authority_reply and authority_reply_creator, and
used in place of a request for ndl.RETRY_AFTER (30 days), for every 個人
credited on the ISBN: a failed or interrupted lookup resumes from the replies
already kept (#237). The decision rules of ADR-009 §6 are unchanged: a 個人 is
decided only from a reply for every one of their ISBNs.
"""

import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import psycopg
from psycopg import sql

import db
import ndl
from report import Kind, Report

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
# NDL's trailing date qualifier: a year, or a year with month and day
# ("1982.5", "1982.5.3"), each marked uncertain by a trailing "?", before and
# after a hyphen with at least one side present: "1982-", "1982-2020",
# "-1920" (death only), "1982.5.3-". Forms not seen in NDL data ("ca.", "fl.",
# a year with no hyphen) are left in the name (issue #169).
_DATE_PART = r"\d{4}(?:\.\d{1,2}){0,2}\??"
_DATE = re.compile(rf", ((?:{_DATE_PART}-(?:{_DATE_PART})?)|(?:-{_DATE_PART}))$")
_VALID_ID = re.compile(r"^[0-9]{8,9}$")  # 個人_典拠ID_check
PERSON = "個人"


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
    """Split a trailing date qualifier (", 1982-", ", 1982-2020", ", -1920",
    ", 1982.5.3-") from a name."""
    found = _DATE.search(text)
    return (text[: found.start()], found.group(1)) if found else (text, None)


def _key(name: str) -> str:
    """A name for matching: NFKC, no spaces or commas, casefolded."""
    return re.sub(r"[\s,]", "", unicodedata.normalize("NFKC", name)).casefold()


def _matching(person_name: str, books: list[list[list[Agent]]]) -> list[Agent]:
    """The distinct creators, in reply order, whose name without NDL's date
    qualifier matches person_name."""
    want = _key(person_name)
    return list(
        dict.fromkeys(
            agent
            for book in books
            for record in book
            for agent in record
            if _key(strip_date(agent.name)[0]) == want
        )
    )


def _books_of(
    agent: Agent, books: list[list[list[Agent]]], isbns: Sequence[str] | None
) -> list[str]:
    """The ISBNs of the books whose records carry this creator."""
    if isbns is None or len(isbns) != len(books):
        return []
    return [
        isbn
        for isbn, book in zip(isbns, books, strict=True)
        if any(agent in record for record in book)
    ]


def _describe(agent: Agent, isbns: Sequence[str] = ()) -> str:
    text = f"{agent.id} {agent.name} ({agent.reading or 'no reading'})"
    return f"{text} [ISBN {', '.join(isbns)}]" if isbns else text


def _differences(agent: Agent, person_name: str, reading: str | None) -> list[str]:
    """NDL's name and reading against ours, after the date qualifier; a date
    alone is no difference, but is shown beside one."""
    name, date = strip_date(agent.name)
    ndl_reading = strip_date(agent.reading)[0] if agent.reading else None
    lines = []
    if name != person_name:
        lines.append(f"name: NDL {name}, ours {person_name}")
    if ndl_reading is not None and reading is not None and ndl_reading != reading:
        lines.append(f"reading: NDL {ndl_reading}, ours {reading}")
    if lines and date:
        lines.append(f"NDL date qualifier {date}")
    return lines


def decide(
    person_name: str,
    books: list[list[list[Agent]]],
    ids_in_use: set[str],
    reading: str | None = None,
    isbns: Sequence[str] | None = None,
) -> tuple[str | None, list[str]]:
    """(典拠ID to set, review lines) from the replies of a person's books.

    A creator matches when its name, without NDL's date qualifier, equals
    person_name under _key. The ID is set only when every matching creator in
    every book carries the same ID, it fits the column, and no other 個人
    holds it (ids_in_use). With an ID, the lines list name and reading
    differences (never applied); without one, they say what was found. isbns,
    one per book, pairs each 典拠ID in a review line with the ISBNs whose
    records carried it (issue #165)."""
    matches = _matching(person_name, books)
    if not matches:
        records = sum(len(book) for book in books)
        if not records:
            return None, ["no NDL record for the ISBNs looked up"]
        return None, [f"no creator named {person_name} in {records} NDL record(s)"]
    found = sorted({agent.id for agent in matches})
    seen = "; ".join(
        _describe(agent, _books_of(agent, books, isbns)) for agent in matches
    )
    if len(found) > 1:
        return None, [f"different 典拠ID for {person_name}: {seen}"]
    (only,) = found
    if not _VALID_ID.match(only):
        return None, [f"典拠ID {only} is not 8 or 9 digits: {seen}"]
    if only in ids_in_use:
        return None, [f"典拠ID {only} is already on another 個人: {seen}"]
    lines = [
        line for agent in matches for line in _differences(agent, person_name, reading)
    ]
    return only, list(dict.fromkeys(lines))


def query(isbn: str) -> dict[str, str]:
    """SRU parameters for one ISBN, NDL's own catalogue only."""
    return {
        "operation": "searchRetrieve",
        "version": "1.2",
        "recordSchema": "dcndl",
        "recordPacking": "xml",
        "query": f"isbn={isbn} AND dpid=iss-ndl-opac",
    }


_CANDIDATES = """
SELECT id, "優先名称" FROM "個人" WHERE "典拠ID" IS NULL ORDER BY id
"""

_ISBNS = """
SELECT t.isbn FROM "体現形" AS t
WHERE t.isbn IS NOT NULL AND EXISTS (
    SELECT 1 FROM "体現形_関連" AS r
    WHERE r."体現形_id" = t.id AND r."個人_id" = %s
)
ORDER BY t.publication_date NULLS LAST, t.id
"""

_DELETE_CREATORS = "DELETE FROM authority_reply_creator WHERE isbn = %s"

_UPSERT_REPLY = """
INSERT INTO authority_reply (isbn, fetched_at, record_count)
VALUES (%s, now(), %s)
ON CONFLICT (isbn) DO UPDATE
SET fetched_at = EXCLUDED.fetched_at, record_count = EXCLUDED.record_count
"""

_INSERT_CREATOR = """
INSERT INTO authority_reply_creator
    (isbn, record_no, position, authority_id, name, reading)
VALUES (%s, %s, %s, %s, %s, %s)
"""

_KEPT = """
SELECT r.isbn, r.record_count, c.record_no, c.authority_id, c.name, c.reading
FROM authority_reply AS r
LEFT JOIN authority_reply_creator AS c ON c.isbn = r.isbn
WHERE r.isbn = ANY(%s) AND r.fetched_at > now() - %s
ORDER BY r.isbn, c.record_no, c.position
"""


def store_reply(conn: psycopg.Connection, isbn: str, books: list[list[Agent]]) -> None:
    """Keep what was read from an ISBN's reply, replacing any kept before: one
    committed transaction, retried on a serialization failure (ADR-007)."""

    def work() -> None:
        # First statement of the transaction: a SERIALIZABLE one (ADR-007).
        conn.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
        conn.execute(_DELETE_CREATORS, (isbn,))
        conn.execute(_UPSERT_REPLY, (isbn, len(books)))
        with conn.cursor() as cur:
            cur.executemany(
                _INSERT_CREATOR,
                [
                    (isbn, record_no, position, a.id, a.name, a.reading)
                    for record_no, record in enumerate(books)
                    for position, a in enumerate(record)
                ],
            )
        conn.commit()

    db.retry_serializable(work, on_retry=conn.rollback)


def kept_replies(
    conn: psycopg.Connection, isbns: list[str], within: timedelta = ndl.RETRY_AFTER
) -> dict[str, list[list[Agent]]]:
    """The kept replies for these ISBNs fetched within `within`, rebuilt as
    parse gave them: records in reply order, a record without creators as
    []. The caller ends the transaction."""
    out: dict[str, list[list[Agent]]] = {}
    for isbn, count, record_no, agent_id, name, reading in conn.execute(
        _KEPT, (isbns, within)
    ):
        books = out.setdefault(isbn, [[] for _ in range(count)])
        if agent_id is not None:
            books[record_no].append(Agent(agent_id, name, reading))
    return out


_FAILED = object()  # a lookup that failed: cached so it is not repeated


class _Lookup:
    """SRU replies for the run: from the run's cache, else (use_kept) from a
    kept reply under ndl.RETRY_AFTER old, else one request. A reply read is
    kept (store_reply) before it is returned. The client counts a request
    that failed; a 200 is reported to it as read or not
    (ndl.Client.succeeded/failed)."""

    def __init__(self, client: Any, conn: psycopg.Connection, *, use_kept: bool):
        self.client = client
        self.conn = conn
        self.use_kept = use_kept
        self.cache: dict[str, Any] = {}

    def get(self, isbn: str) -> list[list[Agent]] | None:
        if isbn not in self.cache and self.use_kept:
            kept = kept_replies(self.conn, [isbn])
            self.conn.commit()
            if isbn in kept:
                self.cache[isbn] = kept[isbn]  # no request, so no turn
        if isbn not in self.cache:
            body = self.client.get(SRU, query(isbn))
            books: Any = _FAILED
            if body is not None:
                try:
                    books = parse(body)
                except ET.ParseError:
                    self.client.failed()  # a 200 that cannot be read failed
                else:
                    store_reply(self.conn, isbn, books)
                    self.client.succeeded()
            self.cache[isbn] = books
        found = self.cache[isbn]
        return None if found is _FAILED else found


def _source_of(conn: psycopg.Connection, row_id: int) -> tuple[str, str]:
    found = conn.execute(
        "SELECT source_table, source_record FROM ingest.load_source "
        "WHERE target_table = %s AND target_key = jsonb_build_object('id', %s::int) "
        "ORDER BY source_table, source_record LIMIT 1",
        (PERSON, row_id),
    ).fetchone()
    return found if found else (PERSON, str(row_id))


def _label(row_id: int) -> str:
    return f'{PERSON} {{"id": {row_id}}}'


_ATTEMPTS = """
SELECT 個人_id, outcome, isbns, attempted_at > now() - %s AS recent
FROM authority_lookup_attempt
"""

_RECORD = """
INSERT INTO authority_lookup_attempt (個人_id, attempted_at, outcome, isbns)
VALUES (%s, now(), %s, %s)
ON CONFLICT (個人_id) DO UPDATE
SET attempted_at = EXCLUDED.attempted_at,
    outcome = EXCLUDED.outcome,
    isbns = EXCLUDED.isbns
"""


def record_attempt(
    conn: psycopg.Connection, row_id: int, outcome: str, isbns: list[str]
) -> None:
    """Remember this lookup of a 個人 (design D3): an upsert; the caller commits."""
    conn.execute(_RECORD, (row_id, outcome, isbns))


def _skippable(attempt: tuple[str, list[str], bool] | None, isbns: list[str]) -> bool:
    """A recent lookup that did not fail and covered every current ISBN
    (design D2). A removed ISBN does not matter, a new one does."""
    if attempt is None:
        return False
    outcome, covered, recent = attempt
    return recent and outcome != "failed" and set(isbns) <= set(covered)


def _decide_one(
    conn: psycopg.Connection,
    row_id: int,
    books: list[list[list[Agent]]],
    isbns: list[str],
) -> tuple[str | None, list[str]] | None:
    """One decision, in one transaction; the caller commits. None: the 個人
    is gone or has a 典拠ID now."""
    # First statement of the transaction: a SERIALIZABLE one (ADR-007).
    conn.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
    current = conn.execute(
        'SELECT "優先名称", "優先名称の読み"::text, "典拠ID" FROM "個人" WHERE id = %s',
        (row_id,),
    ).fetchone()
    if current is None or current[2] is not None:
        return None  # never replace a 典拠ID
    name, reading, _ = current
    wanted = sorted({a.id for book in books for record in book for a in record})
    in_use = {
        r[0]
        for r in conn.execute(
            'SELECT "典拠ID" FROM "個人" WHERE "典拠ID" = ANY(%s)', (wanted,)
        )
    }
    found, lines = decide(name, books, in_use, reading, isbns)
    if found is not None:
        try:
            # A savepoint: another writer may take the ID after in_use was read
            # (design D4). A 40001 is not caught here; retry_serializable runs
            # the whole decision again, which then sees the ID in use.
            with conn.transaction():
                conn.execute(
                    'UPDATE "個人" SET "典拠ID" = %s WHERE id = %s AND "典拠ID" IS NULL',
                    (found, row_id),
                )
        except psycopg.errors.UniqueViolation:
            found, lines = decide(name, books, in_use | {found}, reading, isbns)
    record_attempt(conn, row_id, "set" if found is not None else "review", isbns)
    return found, lines


_COUNTERS = frozenset(
    {
        "people_skipped",
        "people_looked_up",
        "people_set",
        "people_set_with_differences",
        "people_review",
        "people_no_isbn",
        "people_failed",
        "review_lines",
    }
)

_SUMMARY = """
SELECT people_looked_up, people_set, people_set_with_differences, people_review,
    people_no_isbn, people_failed, people_skipped, review_lines
FROM authority_run WHERE run_id = %s
"""


def start_run(conn: psycopg.Connection, run_id: int) -> None:
    """Record the authority counts of the ndl_run run_id, all 0 (design D9);
    committed."""
    conn.execute("INSERT INTO authority_run (run_id) VALUES (%s)", (run_id,))
    conn.commit()


def _count(conn: psycopg.Connection, run_id: int | None, **add: int) -> None:
    """Add to the run's counters in authority_run, in the caller's transaction
    (design D8); nothing without a run."""
    if run_id is None:
        return
    assert set(add) <= _COUNTERS, add
    columns = sql.SQL(", ").join(
        sql.SQL("{c} = {c} + {n}").format(c=sql.Identifier(c), n=sql.Placeholder(c))
        for c in add
    )
    conn.execute(
        sql.SQL("UPDATE authority_run SET {} WHERE run_id = {}").format(
            columns, sql.Placeholder("run_id")
        ),
        add | {"run_id": run_id},
    )


def summary(conn: psycopg.Connection, run_id: int) -> str:
    """The run's summary line, from its authority_run counts (#187): 個人 by
    outcome, with the review lines counted apart. The caller ends the
    transaction."""
    row = conn.execute(_SUMMARY, (run_id,)).fetchone()
    assert row is not None, run_id
    looked, set_, differ, review, no_isbn, failed, skipped, lines = row
    return (
        f"authority: {looked} people looked up: {set_} set ({differ} with "
        f"differences), {review} for review, {no_isbn} without an ISBN, "
        f"{failed} failed; {skipped} skipped (looked up recently); "
        f"{lines} review lines"
    )


def run(
    conn: psycopg.Connection,
    client: Any,
    report: Report,
    limit: int | None,
    *,
    all_people: bool = False,
    progress: Any = None,
    run_id: int | None = None,
) -> None:
    """Look up the 典拠ID of every 個人 without one, in id order.

    A 個人 looked up recently is skipped unless all_people (design D2); limit
    counts the people looked up (with an outcome: set, review, no ISBN or
    failed; the summary's "looked up" counts the same), not those skipped. A
    kept reply under ndl.RETRY_AFTER (30 days) old answers an ISBN without a
    request, for every 個人 credited on it, unless all_people, which requests
    every ISBN again (#237). A 個人 is decided only once each ISBN has a reply, as
    ADR-009 §6 says; a failed lookup is listed for review with how many of
    the 個人's ISBNs have a kept reply, and resumes from them next run.

    client is an ndl.Client: get(endpoint, params), succeeded(), failed(),
    gave_up. progress, when given, has its `done` set to the number of people
    finished as the run goes (#190). The client's gate decides when each
    request goes: a 個人's ISBNs may be split between turns at the NDL lock,
    and an ISBN already fetched this run, or kept, sends nothing and takes no
    turn (#237, design D3).

    With a run_id (start_run), the run's authority_run counts are kept: the
    people found, then each 個人's outcome, in the transaction of its decision
    or attempt row (a small one of its own for a skipped 個人), so the counts
    and the attempts agree and an interrupted 個人 counts nothing (design D8).
    """
    people = conn.execute(_CANDIDATES).fetchall()
    if run_id is not None:
        conn.execute(
            "UPDATE authority_run SET people_found = %s WHERE run_id = %s",
            (len(people), run_id),
        )
    conn.commit()
    history = {
        r[0]: (r[1], r[2], r[3]) for r in conn.execute(_ATTEMPTS, (ndl.RETRY_AFTER,))
    }
    conn.commit()
    lookup = _Lookup(client, conn, use_kept=not all_people)
    failed_count = looked_up = 0
    for row_id, _name in people:
        isbns = list(dict.fromkeys(r[0] for r in conn.execute(_ISBNS, (row_id,))))
        conn.commit()
        if limit is not None and looked_up >= limit:
            break
        if not all_people and _skippable(history.get(row_id), isbns):
            _count(conn, run_id, people_skipped=1)
            conn.commit()
            continue
        looked_up += 1
        if progress is not None:
            progress.done = looked_up - 1
        detail, failed = None, None
        books: list[list[list[Agent]]] = []
        looked: list[str] = []
        # Every book of the person: a conflicting ID in any of them must be
        # seen (owner, 2026-12-12). Each ISBN is requested once per run.
        for number in isbns:
            book = lookup.get(number)
            if book is None:
                failed = number
                break
            looked.append(number)
            books.append(book)
        if failed is not None:
            record_attempt(conn, row_id, "failed", looked)
            _count(conn, run_id, people_looked_up=1, people_failed=1, review_lines=1)
            conn.commit()
            # Kept or new, as authority_person_progress counts them.
            answered = len(kept_replies(conn, isbns))
            conn.commit()
            failed_count += 1
            detail = (
                f"NDL lookup failed with {answered} of {len(isbns)} ISBNs "
                "answered; left for the next run"
            )
            looked.append(failed)
        elif not isbns:
            record_attempt(conn, row_id, "no-isbn", [])
            _count(conn, run_id, people_looked_up=1, people_no_isbn=1, review_lines=1)
            conn.commit()
            detail = "no ISBN to look up"
        else:

            def work(row_id=row_id, books=books, isbns=isbns):
                result = _decide_one(conn, row_id, books, isbns)
                if result is not None:
                    found, lines = result
                    if found is None:  # every review outcome has a line
                        _count(
                            conn,
                            run_id,
                            people_looked_up=1,
                            people_review=1,
                            review_lines=1,
                        )
                    else:
                        _count(
                            conn,
                            run_id,
                            people_looked_up=1,
                            people_set=1,
                            people_set_with_differences=int(bool(lines)),
                            review_lines=int(bool(lines)),
                        )
                conn.commit()
                return result

            decided = db.retry_serializable(work, on_retry=conn.rollback)
            if decided is None:
                continue
            found, lines = decided
            if found is not None:
                if not lines:
                    continue
                detail = f"set {found}; " + "; ".join(lines)
            else:
                detail = "; ".join(lines)
        table, record = _source_of(conn, row_id)
        conn.commit()
        report.add(
            Kind.AUTHORITY_REVIEW,
            table,
            record,
            target=_label(row_id),
            detail=detail,
            candidates=", ".join(f"ISBN {n}" for n in looked),
        )
        if failed is not None and client.gave_up:
            print(
                "NDL Search is not answering; stopping. The remaining "
                "people are left for the next run.",
                file=sys.stderr,
            )
            break
    if progress is not None:
        progress.done = looked_up
    if failed_count:
        print(
            f"NDL Search: lookups failed for {failed_count} people; they are "
            "left for the next run.",
            file=sys.stderr,
        )

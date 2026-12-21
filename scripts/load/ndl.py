"""NDL Search OpenSearch lookup: fill missing 体現形 ISBNs on a sure match.

Reply shape (recorded 2026-12-08, tests/load/fixtures/ndl/; first seen
2026-12-06): an RSS channel with openSearch:totalResults, then one item per
record with dc:title, dcndl:volume (sometimes), dc:publisher (sometimes
repeated), and dc:identifier typed dcndl:ISBN or dcndl:ISBN13, hyphenated or
plain. The volume is sometimes only in dc:title ("ダンダダン 27"), sometimes in
dcndl:volume with a bare title, sometimes bracketed ("[1]"). Spin-offs share
the title prefix (ダンダダンダイズカン). HTTP 429 carries an XML <error> body.

Matching and pacing follow design.md, "NDL lookup". run never commits outside
its own per-decision transactions and never fails the caller on NDL trouble.
"""

import re
import sys
import time
import unicodedata
import xml.etree.ElementTree as ET
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any, Literal

import psycopg
import requests

import db
import isbn as isbn_mod
import locks
from report import Kind, Report

ENDPOINT = "https://ndlsearch.ndl.go.jp/api/opensearch"
USER_AGENT = "manga-db/0.2 (+https://github.com/othiym23/manga-db)"
PAGE = 200
MANIFESTATION = "体現形"
RETRY_AFTER = timedelta(days=30)  # a scheduled run skips a volume tried this recently

_NS = {
    "dc": "http://purl.org/dc/elements/1.1/",
    "dcndl": "http://ndl.go.jp/dcndl/terms/",
    "dcterms": "http://purl.org/dc/terms/",
    "os": "http://a9.com/-/spec/opensearchrss/1.0/",
    "xsi": "http://www.w3.org/2001/XMLSchema-instance",
}
_XSI_TYPE = "{" + _NS["xsi"] + "}type"
_ISBN_TYPES = {"dcndl:ISBN", "dcndl:ISBN13"}


class Unreadable(Exception):
    """A 200 reply that is not an OpenSearch reply."""


@dataclass(frozen=True)
class Candidate:
    title: str
    volume: str | None
    publisher: str
    isbns: frozenset[str]
    edition: str | None = None  # dcndl:edition ("限定版"), absent for a plain one
    creators: tuple[str, ...] = ()  # dc:creator, in reply order
    title_reading: str | None = None  # dcndl:titleTranscription
    series_title: str | None = None  # dcndl:seriesTitle
    issued: str | None = None  # dcterms:issued
    record_id: str | None = (
        None  # the OpenSearch item's guid, the OAI header identifier
    )


def _text(item: ET.Element, tag: str) -> str | None:
    found = item.find(tag, _NS)
    return None if found is None or found.text is None else found.text.strip()


def parse(xml: bytes) -> list[Candidate]:
    """Every item of an OpenSearch reply; an error body or empty page gives []."""
    root = ET.fromstring(xml)
    out = []
    for item in root.iter("item"):
        isbns = {
            n
            for ident in item.findall("dc:identifier", _NS)
            if ident.get(_XSI_TYPE) in _ISBN_TYPES and ident.text
            if (n := isbn_mod.normalize(ident.text)) is not None
        }
        publishers = dict.fromkeys(
            p.text.strip() for p in item.findall("dc:publisher", _NS) if p.text
        )
        out.append(
            Candidate(
                _text(item, "dc:title") or "",
                _text(item, "dcndl:volume"),
                " / ".join(publishers),
                frozenset(isbns),
                _text(item, "dcndl:edition"),
                tuple(
                    c.text.strip() for c in item.findall("dc:creator", _NS) if c.text
                ),
                _text(item, "dcndl:titleTranscription"),
                _text(item, "dcndl:seriesTitle"),
                _text(item, "dcterms:issued"),
                _text(item, "guid"),
            )
        )
    return out


def total_results(xml: bytes) -> int:
    found = ET.fromstring(xml).find(".//os:totalResults", _NS)
    # A non-integer count raises ValueError; callers treat that as ParseError.
    # A reply with no count is not OpenSearch (an error page), not zero hits.
    if found is None or not found.text:
        raise ValueError("not an OpenSearch reply: no totalResults")
    return int(found.text)


def _norm(s: str) -> str:
    """NFKC with all white space removed."""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))


def _norm_volume(s: str) -> str:
    """A volume for comparison: NFKC, no spaces or brackets, no leading zeros."""
    v = re.sub(r"[\[\]()]", "", _norm(s))
    return v.lstrip("0") or "0" if v.isdigit() else v


def volume_of(c: Candidate, work_title: str) -> str | None:
    """The candidate's volume, or None when it is not this 著作's volume.

    The title proper after NFKC and space removal must be the 著作 title, alone or
    followed by digits only; anything else (ダンダダンダイズカン) is a
    different work. dcndl:volume wins over a number in the title."""
    proper, subtitle = _title_proper(unicodedata.normalize("NFKC", c.title))
    title, work = _norm(proper), _norm(work_title)
    if not work or not title.startswith(work) or _spinoff_subtitle(subtitle):
        return None
    rest = title[len(work) :]
    if rest and not rest.isdigit():
        return None
    if c.volume is not None and _norm(c.volume):
        return _norm_volume(c.volume)
    return _norm_volume(rest) if rest else None


EDITION_MARKERS = ("新装版", "文庫版", "完全版", "愛蔵版", "新版")
_VOLUME_FORM = re.compile(r"第?[(\[]?(\d+)[)\]]?巻?")
_PARTS = ("上", "中", "下", "前編", "後編", "完結編")


@dataclass(frozen=True)
class TitleMatch:
    """How a record's title relates to a 著作 title (design D2).

    volume: the 著作 title plus a number (volume set); unreadable: the 著作
    title alone or with 上/下-style parts, or a non-numeric dcndl:volume;
    other: a different work."""

    kind: Literal["volume", "unreadable", "other"]
    volume: str | None
    edition_marker: str | None
    # Set (with kind "unreadable") when the subtitle after the title proper
    # names a spin-off; the subtitle itself, for the review line.
    spinoff_subtitle: str | None = None


# Owner decision, 2026-12-13 (live check): NDL appends ISBD other-title
# information to the title (`天幕のジャードゥーガル : A Witch's Life in Mongol`),
# so matching uses the title proper, before the first " : " or " = ". A
# subtitle naming one of these sends the record to review instead.
SPINOFF_MARKERS = (
    "外伝",
    "番外編",
    "番外",
    "アンソロジー",
    "公式",
    "ファンブック",
    "画集",
    "イラスト集",
    "ガイド",
    "小説",
    "ノベライズ",
    "スピンオフ",
    "設定資料",
)
# After NFKC, full-width colons and equals signs and ideographic spaces are
# ASCII already, so one pattern covers both forms.
_ISBD_SEPARATOR = re.compile(r"\s[:=]\s")


def _title_proper(title: str) -> tuple[str, str | None]:
    """An NFKC title split at its first ISBD separator: (title proper, subtitle)."""
    found = _ISBD_SEPARATOR.search(title)
    if found is None:
        return title, None
    return title[: found.start()].strip(), title[found.end() :].strip()


def _spinoff_subtitle(subtitle: str | None) -> str | None:
    if subtitle and any(m in subtitle for m in SPINOFF_MARKERS):
        return subtitle
    return None


# A marker inside the title (#234): a whole token, after white space, followed
# only by a volume token or 上/下-style part, a subtitle, or both ("X 新装版 3",
# "X 新装版 : sub"). Titles are read in either width (the add processor skips
# NFKC); \s and \d cover the ideographic space and full-width digits. A
# marker followed by more title words ("X 完全版 Y") is left in the title.
_MID_MARKER = re.compile(
    r"(?P<head>.*?\S)\s+(?P<marker>"
    + "|".join(EDITION_MARKERS)
    + r")(?P<tail>\s*[:=：＝].*|\s+(?:第?[(\[（［]?\d+(?:\.\d+)?[)\]）］]?巻?|"
    + "|".join(_PARTS)
    + r")(?:\s*[:=：＝].*)?)"
)


def _strip_marker(title: str) -> tuple[str, str | None]:
    for marker in EDITION_MARKERS:
        if title.startswith(marker):
            return title[len(marker) :].strip(), marker
        if title.endswith(marker):
            return title[: -len(marker)].strip(), marker
    if found := _MID_MARKER.fullmatch(title):
        return found["head"] + found["tail"], found["marker"]
    return title, None


def bare_volume(s: str) -> str:
    """A 巻次 reduced to its number when it is one ("第8巻", "(08)" -> "8");
    other forms ("25.2", "別巻") compare as _norm_volume gives them."""
    found = _VOLUME_FORM.fullmatch(_norm(s))
    return _norm_volume(found[1] if found else s)


def _after_work(title: str, work: str) -> str | None:
    """The text of title after the 著作 title, with its spaces kept so that a
    sequel's number ("ガールズ2 3") stays apart from the volume; None when title does not start with the 著作 title (spaces inside
    it are ignored)."""
    pos = 0
    for ch in work:
        while pos < len(title) and title[pos].isspace():
            pos += 1
        if pos >= len(title) or title[pos] != ch:
            return None
        pos += 1
    return title[pos:]


def match_title(c: Candidate, work_title: str) -> TitleMatch:
    stripped, marker = _strip_marker(unicodedata.normalize("NFKC", c.title).strip())
    title, subtitle = _title_proper(stripped)
    work = _norm(work_title)
    remainder = _after_work(title, work) if work else None
    if remainder is None:
        return TitleMatch("other", None, marker)
    if (spinoff := _spinoff_subtitle(subtitle)) is not None:
        return TitleMatch("unreadable", None, marker, spinoff)
    # Exactly one volume token may follow, glued or after white space; a
    # second number ("ガールズ2 3") means another work.
    rest = remainder.strip()
    if rest and not _VOLUME_FORM.fullmatch(rest) and rest not in _PARTS:
        return TitleMatch("other", None, marker)
    field = _norm(c.volume) if c.volume is not None else ""
    if field:
        number = _VOLUME_FORM.fullmatch(field)
        if number:
            return TitleMatch("volume", _norm_volume(number[1]), marker)
        return TitleMatch("unreadable", None, marker)
    number = _VOLUME_FORM.fullmatch(rest)
    if number:
        return TitleMatch("volume", _norm_volume(number[1]), marker)
    return TitleMatch("unreadable", None, marker)


def _publisher_matches(candidate: str, publisher: str) -> bool:
    want = _norm(publisher)
    return bool(want) and want in _norm(candidate)


PLAIN = "通常版"


def _is_plain(c: Candidate) -> bool:
    return c.edition is None or _norm(c.edition) in ("", PLAIN)


def decide(
    candidates: list[Candidate],
    work_title: str,
    volume: str,
    publisher: str,
    isbns_in_use: set[str],
    edition: str,
) -> tuple[str | None, list[Candidate]]:
    """(isbn, review_candidates). isbn is set only when exactly one ISBN
    belongs to records matching title, 巻次 and 出版社, no other 体現形
    holds it, the 体現形's 版表示 is 通常版 and every matching record is
    plain (no dcndl:edition, or 通常版): NDL's special editions cannot be
    told from the plain one by title, so anything else is reviewed (the 体現形
    column is NOT NULL, 通常版 is its "no edition"). Otherwise the candidates matching title and 巻次 are returned
    for review. Candidates without an ISBN are dropped."""
    want = _norm_volume(volume)
    same_volume = [
        c for c in candidates if c.isbns and volume_of(c, work_title) == want
    ]
    sure = {
        n
        for c in same_volume
        if _publisher_matches(c.publisher, publisher)
        for n in c.isbns
    }
    sure_records = [
        c for c in same_volume if _publisher_matches(c.publisher, publisher)
    ]
    plain = _norm(edition) == PLAIN and all(_is_plain(c) for c in sure_records)
    if len(sure) == 1 and plain:
        (only,) = sure
        if only not in isbns_in_use:
            return only, []
    return None, same_volume


@dataclass(frozen=True)
class Refusal:
    """One reply that was not a 200 (status None: no reply, e.g. a timeout)."""

    status: int | None
    url: str
    retry_after: str | None


def _retry_after_seconds(
    value: str | None, now: Callable[[], datetime]
) -> float | None:
    """Seconds named by a Retry-After value (delta-seconds or HTTP-date), else None."""
    if value is None:
        return None
    value = value.strip()
    if value.isascii() and value.isdigit():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
    except TypeError, ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return max(0.0, (when - now()).total_seconds())


class Client:
    """One request at a time, min_interval after the previous one ended, each
    asked of a gate first; stops asking when NDL stays unwell or its wait is
    too long.

    The gate (#237, design D3) decides when a request may go: before each try
    get calls gate.before_request(self), which may wait for the NDL lock and
    for NDL's shared wait, and after each refusal gate.after_request, which
    returns the shared wait now in force. Without a gate the client has a
    locks.LocalGate: the same back-off, in memory, with backoff as its steps.
    get itself never sleeps a back-off, only the spacing from the previous
    request.

    get returns the body of a 200, else None. A 200 is judged by the caller,
    which calls succeeded() once the body is read and failed() when it cannot
    be (a 200 that cannot be read still failed: spec ingestion/discovery);
    that judgement reaches the gate as `ok` or `unreadable`, and a 200 left
    unjudged is reported `ok` at the next get, or when the gate asks
    (report_unjudged). failures counts consecutive failed requests: get counts
    one that used up its tries or was stopped. stopped is the LockWaitExpired
    or NdlWaitTooLong that stopped this client: NdlWaitTooLong when NDL's wait
    is longer than max_retry_after (None: no bound). gave_up turns True once
    stopped or after give_up_after failures. budget caps the HTTP requests sent
    (each retry counts); refusals keeps every non-200 reply, and on_refusal,
    when set, hears each one as it happens."""

    def __init__(
        self,
        session: Any,
        min_interval: float = 30.0,
        backoff: tuple[float, ...] = (60, 120, 240),
        give_up_after: int = 5,
        timeout: float = 60.0,
        max_retry_after: float | None = 3600.0,
        budget: int | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        gate: Any = None,
    ) -> None:
        self.session = session
        self.min_interval = min_interval
        self.backoff = backoff
        self.give_up_after = give_up_after
        self.timeout = timeout
        self.max_retry_after = max_retry_after
        self.budget = budget
        self._sleep = sleep
        self._clock = clock
        self._now = now
        self.gate: Any = gate if gate is not None else locks.LocalGate()
        self._last: float | None = None  # when the previous request ended
        self._unjudged = False  # a 200 returned and not yet reported to the gate
        self.failures = 0
        self.requests_made = 0
        self.refusals: list[Refusal] = []
        self.stopped: Exception | None = None
        # Called with each refusal and the seconds of shared wait before the
        # retry (None: no retry). Progress sets it to print warnings (#195).
        self.on_refusal: Callable[[Refusal, float | None], None] | None = None

    @property
    def gave_up(self) -> bool:
        return self.stopped is not None or self.failures >= self.give_up_after

    @property
    def budget_spent(self) -> bool:
        return self.budget is not None and self.requests_made >= self.budget

    def whole(self) -> AbstractContextManager[None]:
        """Keep the requests made inside in one turn (an OAI-PMH list)."""
        return self.gate.whole()

    def space_from_now(self) -> None:
        """Space the next request min_interval from now, as if a request had
        just ended: after taking the NDL lock, another client's request may
        have ended moments ago (#216, design D5)."""
        self._last = self._clock()

    def _judged(self, outcome: locks.Outcome) -> None:
        if self._unjudged:
            self._unjudged = False
            self.gate.after_request(self, outcome)

    def report_unjudged(self) -> None:
        """Report a 200 the caller has not judged as `ok`: get does this before
        its next request, and a gate before it ends a turn (#237)."""
        self._judged("ok")

    def succeeded(self) -> None:
        """The caller read the body of a 200: the failure streak ends."""
        self.failures = 0
        self._judged("ok")

    def failed(self) -> None:
        """The caller could not read the body of a 200: one more failure."""
        self.failures += 1
        self._judged("unreadable")

    def _send(
        self, endpoint: str, params: dict[str, Any]
    ) -> bytes | tuple[locks.Outcome, float | None]:
        """One HTTP request: the body of a 200, else the refusal's kind and
        the Retry-After seconds it named (None when none could be read)."""
        self.requests_made += 1
        try:
            reply = self.session.get(
                endpoint,
                params=params,
                headers={"User-Agent": USER_AGENT},
                timeout=self.timeout,
            )
        except requests.RequestException:
            self._last = self._clock()
            self.refusals.append(Refusal(None, endpoint, None))
            return "no-reply", None
        self._last = self._clock()
        if reply.status_code == 200:
            return reply.content
        header = reply.headers.get("Retry-After")
        self.refusals.append(Refusal(reply.status_code, endpoint, header))
        kind: locks.Outcome = "429" if reply.status_code == 429 else "status"
        return kind, _retry_after_seconds(header, self._now)

    def _space(self) -> None:
        if self._last is not None:
            wait = self.min_interval - (self._clock() - self._last)
            if wait > 0:
                self._sleep(wait)

    def get(self, endpoint: str, params: dict[str, Any]) -> bytes | None:
        """One paced GET, asked of the gate before each try; the body of a 200
        reply, else None."""
        self.report_unjudged()
        if self.gave_up or self.budget_spent:
            return None
        tries = len(self.backoff) + 1
        for tried in range(1, tries + 1):
            try:
                self.gate.before_request(self)
            except (locks.LockWaitExpired, locks.NdlWaitTooLong) as stop:
                self.stopped = stop
                return None
            self._space()
            result = self._send(endpoint, params)
            if isinstance(result, bytes):
                self._unjudged = True
                return result  # the caller judges the body: succeeded/failed
            kind, retry_after = result
            wait = self.gate.after_request(self, kind, retry_after)
            too_long = self.max_retry_after is not None and wait > self.max_retry_after
            if too_long:
                # Never sooner than named, and not this run.
                until = self._now() + timedelta(seconds=wait)
                self.stopped = locks.NdlWaitTooLong(until, wait)
            retry = tried < tries and not too_long and not self.budget_spent
            if self.on_refusal is not None:
                self.on_refusal(self.refusals[-1], wait if retry else None)
            if not retry:
                break
        self.failures += 1
        return None

    def search(self, title: str, publisher: str) -> list[Candidate] | None:
        found: list[Candidate] = []
        index = 1
        while True:
            body = self.get(
                ENDPOINT,
                {"title": title, "publisher": publisher, "cnt": PAGE, "idx": index},
            )
            if body is None:
                return None  # get counted the failure
            try:
                found += parse(body)
                total = total_results(body)
            except ET.ParseError, ValueError:
                self.failed()  # a 200 that cannot be read still failed
                return None
            self.succeeded()
            index += PAGE
            if index > total:
                return found

    def isbn_search(self, isbn: str) -> list[Candidate] | None:
        """The records NDL holds for one ISBN (one request); None when no
        reply, as get. A 200 that cannot be read counts as a failure and
        raises Unreadable."""
        body = self.get(ENDPOINT, {"isbn": isbn, "cnt": PAGE})
        if body is None:
            return None
        try:
            found = parse(body)
            total_results(body)
        except ET.ParseError, ValueError:
            self.failed()
            raise Unreadable(f"NDL's reply for {isbn} is not OpenSearch") from None
        self.succeeded()
        return found


# Not a magazine issue (edition_type 雑誌): its title search can't match a
# 月号, and it has no ISBN to find (shop-magazines D15).
_SELECT = """
SELECT t.id, w.title, k."巻次", p.native_name, t."版表示"
FROM "体現形" AS t
INNER JOIN "巻" AS k ON k.id = t."巻_id"
INNER JOIN "表現形" AS e ON e.id = k."表現形_id"
INNER JOIN "著作" AS w ON w.id = e."著作_id"
INNER JOIN "出版社" AS p ON p.id = t."出版社_id"
WHERE t.isbn IS NULL AND e.language = 'ja' AND t."キャリア種別" = '冊子'
    AND k.edition_type <> '雑誌'
{recent}
ORDER BY EXISTS (
    SELECT 1 FROM "個別資料" AS i
    WHERE i."体現形_id" = t.id AND i.status IN ('want', 'queued')
) DESC, t.id
"""


# With skip_recent: not a 体現形 whose last attempt is newer than RETRY_AFTER
# unless that attempt failed (spec ingestion/discovery; design D5).
_NOT_RECENT = """AND NOT EXISTS (
    SELECT 1 FROM isbn_lookup_attempt AS a
    WHERE a."体現形_id" = t.id AND a.outcome <> 'failed'
    AND a.attempted_at > now() - %(retry_after)s::interval
)"""


def _label(row_id: int) -> str:
    return f'{MANIFESTATION} {{"id": {row_id}}}'


def _source_of(conn: psycopg.Connection, row_id: int) -> tuple[str, str]:
    # The function returns no row for a 体現形 the loaders did not write.
    found = conn.execute(
        "SELECT source_table, source_record FROM ingest.source_of(%s, %s)",
        (MANIFESTATION, row_id),
    ).fetchone()
    return found if found else (MANIFESTATION, str(row_id))


def _describe(c: Candidate) -> str:
    edition = f" [{c.edition}]" if c.edition else ""
    return f"{c.title}{edition} / {c.publisher} / {', '.join(sorted(c.isbns))}"


def _decide_one(
    conn: psycopg.Connection,
    row: tuple[int, str, str, str, str],
    candidates: list[Candidate],
) -> tuple[str | None, list[Candidate]] | None:
    """One decision, in one transaction; the caller commits. None: the row is
    gone or has an ISBN now, nothing to decide."""
    # First statement of the transaction: a SERIALIZABLE one (ADR-007).
    conn.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
    row_id, title, volume, publisher, edition = row
    current = conn.execute(
        'SELECT isbn FROM "体現形" WHERE id = %s', (row_id,)
    ).fetchone()
    if current is None or current[0] is not None:
        return None  # never replace an ISBN
    wanted = {n for c in candidates for n in c.isbns}
    in_use = {
        r[0]
        for r in conn.execute(
            'SELECT isbn FROM "体現形" WHERE isbn = ANY(%s)', (sorted(wanted),)
        )
    }
    number, review = decide(candidates, title, volume, publisher, in_use, edition)
    if number is None:
        return None, review
    conn.execute('UPDATE "体現形" SET isbn = %s WHERE id = %s', (number, row_id))
    # The ledger's written snapshot learns the ISBN; from_source stays, so the
    # next load sees Airtable unchanged and the row unedited.
    conn.execute("SELECT ingest.note_isbn_set(%s, %s)", (row_id, number))
    return number, []


def _outcome(conn: psycopg.Connection, row_id: int, outcome: str) -> None:
    """Remember the attempt; the caller commits it with the lookup."""
    conn.execute(
        'INSERT INTO isbn_lookup_attempt ("体現形_id", attempted_at, outcome) '
        "VALUES (%s, now(), %s) "
        'ON CONFLICT ("体現形_id") DO UPDATE '
        "SET attempted_at = excluded.attempted_at, outcome = excluded.outcome",
        (row_id, outcome),
    )


def run(
    conn: psycopg.Connection,
    client: Client,
    report: Report,
    limit: int | None,
    skip_recent: bool = False,
    progress: Any = None,
) -> None:
    """Look up every 体現形 without an ISBN (want and queued first), noting each
    attempt in isbn_lookup_attempt. skip_recent leaves out those tried under
    RETRY_AFTER ago, unless that attempt failed. Once the client gave up or
    spent its budget no new search is made; volumes of series already searched
    are still decided.

    The client's gate decides when each request goes: a search's pages may be
    split between turns at the NDL lock (#237, design D3). progress, when
    given, has its total and done set in volumes."""
    query = _SELECT.format(recent=_NOT_RECENT if skip_recent else "")
    rows = conn.execute(query, {"retry_after": RETRY_AFTER}).fetchall()
    conn.commit()
    if limit is not None:
        rows = rows[:limit]
    if progress is not None:
        progress.total = len(rows)
    set_count = 0
    searched: dict[tuple[str, str], list[Candidate]] = {}  # one search a series
    for done, row in enumerate(rows):
        if progress is not None:
            progress.done = done
        row_id, title, volume, publisher, edition = row
        if (title, publisher) not in searched:
            # Only a new search needs the client; a volume of a series already
            # searched is still decided from the cached reply.
            if client.gave_up or client.budget_spent:
                continue
            found = client.search(title, publisher)
            if found is not None:
                searched[(title, publisher)] = found
        candidates = searched.get((title, publisher))
        if candidates is None:
            _outcome(conn, row_id, "failed")
            conn.commit()
            if client.gave_up and client.stopped is None:
                print(
                    "NDL Search is not answering; no further searches. The "
                    "remaining volumes are left for the next run.",
                    file=sys.stderr,
                )
            continue

        def work(row=row, candidates=candidates):
            result = _decide_one(conn, row, candidates)
            if result is not None:
                number, review = result
                _outcome(
                    conn,
                    row[0],
                    "set" if number else ("review" if review else "no-match"),
                )
            conn.commit()
            return result

        decided = db.retry_serializable(work, on_retry=conn.rollback)
        if decided is None:
            continue
        number, review = decided
        table, record = _source_of(conn, row_id)
        conn.commit()
        if number is not None:
            set_count += 1
            report.add(
                Kind.ISBN_SET, table, record, target=_label(row_id), detail=number
            )
            continue
        report.add(
            Kind.ISBN_REVIEW,
            table,
            record,
            target=_label(row_id),
            detail=f"{title} {volume} ({publisher}, 版表示 {edition}): "
            + ("candidates" if review else "no NDL match"),
            candidates="; ".join(_describe(c) for c in review),
        )
    if progress is not None:
        progress.done = len(rows)
    review_count = sum(1 for i in report.items if i.kind == Kind.ISBN_REVIEW)
    print(f"isbn: {set_count} set, {review_count} for review")

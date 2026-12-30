# Design: doujinshi-jan (stub)

Written in full after Gate 1 (docs/workflow.md, step 2).

## Already decided

- ガレット is a 同人誌, not a magazine (owner, 2026-12-19, #305).
- `record_doujinshi` takes new optional keys, so entries queued by the current
  app stay valid (`doujinshi-entry` D2).
- An ISBN in the frame wins over a 491 code, and either wins over a JAN. A 192
  price code is still never looked up.
- No outside source is asked for a title, unless Gate 1 says otherwise.

## Open

- A column on `同人誌` or a side table (ADR-006 §3).
- One function for giving and taking off a JAN, or two; how a stale write is
  refused; how it goes through the offline queue.
- Whether an online scan asks the server or reads the synced list, which already
  holds every 同人誌.
- How 「登録済みの同人誌に付ける」 searches, at 320 px.
- What #305's loader needs in order to match a hand-registered 同人誌 by JAN.

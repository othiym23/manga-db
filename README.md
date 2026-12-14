# 漫画女神

A manga collection manager, moving from Airtable to a self-hosted Supabase
(PostgreSQL) database. See `CLAUDE.md` for the project's rules and workflow, and
`docs/adrs/` for its architecture decisions.

## Triage page

A one-page app for triaging discovered new releases from an iPad or iPhone, at
`https://manga-megami.<tailnet>.ts.net/triage` on the tailnet (setup in
`deploy/README.md`, step 13). Add it to the Home Screen: Safari clears a
website's stored data after seven days without a visit, and Home Screen web apps
are exempt.

## Credits

Uses the NDL Search API (国立国会図書館サーチ). Forthcoming-book data from
出版情報登録センター (JPRO).

## License

The project's own code and documentation are licensed under the
[Parity Public License 7.0.0](LICENSE) (SPDX `Parity-7.0.0`): free to use,
change and share, provided software built on it is published under the same
terms. Quoted definitions, standards' terms, NDL Search data in test fixtures
and vendored files belong to their owners; see [NOTICE](NOTICE).

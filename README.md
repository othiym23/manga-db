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

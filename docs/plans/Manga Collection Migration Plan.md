# Airtable → Self-Hosted Supabase Migration Plan

## Overview

This migration has three phases: standing up Supabase, extracting everything
from Airtable via its API, and loading the data into Postgres with proper
relational structure. The critical complexity lives in phase 2 — Airtable's data
model doesn't export cleanly, and attachments require special handling because
their CDN URLs expire after ~2 hours.

---

## Phase 1: Stand up self-hosted Supabase in OrbStack

### 1.1 Clone and configure

```bash
git clone --depth 1 https://github.com/supabase/supabase
cd supabase/docker
cp .env.example .env
```

### 1.2 Generate secrets

You need four secrets. Generate a JWT secret (≥32 chars), then derive the two
API keys from it:

```bash
# Generate JWT secret
node -e "console.log(require('crypto').randomBytes(32).toString('hex'))"
```

Go to <https://supabase.com/docs/guides/self-hosting/docker#generate-api-keys>
and use the JWT tool to generate `ANON_KEY` and `SERVICE_ROLE_KEY` from your JWT
secret. Also generate a strong Postgres password.

### 1.3 Edit `.env`

Set these values (at minimum):

```text
POSTGRES_PASSWORD=<your-strong-password>
JWT_SECRET=<your-jwt-secret>
ANON_KEY=<generated-anon-key>
SERVICE_ROLE_KEY=<generated-service-role-key>
SITE_URL=http://localhost:3000
API_EXTERNAL_URL=http://localhost:8000
DASHBOARD_USERNAME=supabase
DASHBOARD_PASSWORD=<your-dashboard-password>
```

### 1.4 Persistent storage

The current docker-compose.yml persists Postgres data in a Docker volume by
default. If you want the data directory outside the repo (recommended for future
Supabase version upgrades), add an explicit bind mount under the `db` service's
`volumes`:

```yaml
volumes:
  - /path/to/your/postgres-data:/var/lib/postgresql/data
```

### 1.5 Trim unnecessary services

For a personal manga database, you likely don't need Logflare/Analytics,
Realtime, or Edge Functions. You _do_ want: `db` (Postgres), `rest` (PostgREST),
`storage` (for cover images), `imgproxy`, `meta` (pg-meta), `studio` (the web
UI), and `kong` (API gateway). Comment out or remove `realtime`,
`analytics`/`logflare`, and `functions` from docker-compose.yml and their
corresponding `depends_on` entries.

### 1.6 Launch

```bash
docker compose pull
docker compose up -d
```

Studio will be at `http://localhost:3000`. The API is at
`http://localhost:8000`. Direct Postgres access is at `localhost:5432` (user
`postgres`, your password).

---

## Phase 2: Extract everything from Airtable

This is where most of the work lives. **Do not use CSV export** — it loses
linked record structure (replacing record IDs with display values), doesn't
handle multi-select or attachment fields well, and attachment URLs in CSVs
expire. Use the Airtable REST API via `pyairtable`.

### 2.1 Install dependencies

```bash
pip install pyairtable requests psycopg2-binary
```

### 2.2 Export strategy: full schema + data dump to JSON

The migration script needs to:

1. **Enumerate all tables** in your base via the Airtable Metadata API
   (`base.schema().tables`). This returns every table's fields with their types,
   options (for selects), and linked table references.

2. **Download all records** from every table, preserving Airtable record IDs
   (`rec...` strings) as a temporary key for resolving links later. The API
   paginates at 100 records per request and rate-limits at 5 req/sec.

3. **Download all attachments immediately.** This is the time-critical step.
   Airtable attachment URLs expire ~2 hours after you retrieve them via API.
   Your script must fetch the attachment URL and download the binary within the
   same pipeline run. Save files locally with a naming convention that preserves
   the association: `{table_name}/{record_id}/{field_name}/{filename}`.

Here's the core extraction logic:

```python
from pyairtable import Api
from pyairtable.metadata import get_base_schema
import requests, json, os, time

AIRTABLE_TOKEN = "pat..."
BASE_ID = "app..."

api = Api(AIRTABLE_TOKEN)
base = api.base(BASE_ID)

# Step 1: Get schema
schema = base.schema()
tables_meta = {t.name: t for t in schema.tables}

# Step 2: Dump all records
dump = {}
for table in schema.tables:
    tbl = base.table(table.name)
    records = tbl.all()
    dump[table.name] = records
    print(f"  {table.name}: {len(records)} records")
    time.sleep(0.5)  # be kind to rate limits

# Step 3: Download attachments
ATTACH_DIR = "./airtable_attachments"
for table_name, records in dump.items():
    table_meta = tables_meta[table_name]
    attach_fields = [
        f.name for f in table_meta.fields
        if f.type == "multipleAttachments"
    ]
    for record in records:
        for field_name in attach_fields:
            attachments = record["fields"].get(field_name, [])
            for att in attachments:
                url = att.get("url")
                filename = att.get("filename", "unknown")
                rec_id = record["id"]
                dest_dir = os.path.join(
                    ATTACH_DIR, table_name, rec_id, field_name
                )
                os.makedirs(dest_dir, exist_ok=True)
                dest_path = os.path.join(dest_dir, filename)
                if not os.path.exists(dest_path):
                    resp = requests.get(url)
                    with open(dest_path, "wb") as f:
                        f.write(resp.content)

# Step 4: Save the full dump for the loading phase
# Serialize records (pyairtable returns dicts)
with open("airtable_dump.json", "w") as f:
    json.dump(
        {name: [r for r in recs] for name, recs in dump.items()},
        f, ensure_ascii=False, indent=2, default=str
    )

# Also save schema for reference
with open("airtable_schema.json", "w") as f:
    json.dump(
        {t.name: {
            "fields": [{
                "name": fld.name,
                "type": fld.type,
                "options": getattr(fld, 'options', None)
            } for fld in t.fields]
        } for t in schema.tables},
        f, ensure_ascii=False, indent=2, default=str
    )
```

### 2.3 What you'll have after extraction

- `airtable_schema.json`: Complete field definitions for all 20 tables,
  including field types, select options, and linked table references
- `airtable_dump.json`: All records with Airtable record IDs preserved, linked
  record fields as arrays of `rec...` IDs
- `airtable_attachments/`: Directory tree of all cover images and other files,
  organized by table/record/field

---

## Phase 3: Design the Postgres schema and load data

### 3.1 Map Airtable field types to Postgres types

| Airtable Type                                 | Postgres Type                | Notes                                                       |
| --------------------------------------------- | ---------------------------- | ----------------------------------------------------------- |
| `singleLineText`, `multilineText`, `richText` | `text`                       |                                                             |
| `number`                                      | `integer` or `numeric`       | Check if decimal in Airtable options                        |
| `currency`                                    | `numeric(10,2)`              |                                                             |
| `percent`                                     | `numeric(5,4)`               | Store as decimal, e.g. 0.45                                 |
| `singleSelect`                                | `text` or enum type          | Consider a lookup table if shared across tables             |
| `multipleSelects`                             | `text[]` (Postgres array)    |                                                             |
| `date`, `dateTime`                            | `date` or `timestamptz`      |                                                             |
| `checkbox`                                    | `boolean`                    |                                                             |
| `url`                                         | `text`                       |                                                             |
| `email`                                       | `text`                       |                                                             |
| `phone`                                       | `text`                       |                                                             |
| `barcode`                                     | `text`                       | For ISBNs/EANs                                              |
| `autoNumber`                                  | `serial` or `integer`        | May want to keep Airtable's values                          |
| `rating`                                      | `smallint`                   |                                                             |
| `duration`                                    | `interval`                   |                                                             |
| `multipleAttachments`                         | Separate `attachments` table | See 3.3                                                     |
| `multipleRecordLinks`                         | Foreign key or join table    | See 3.2                                                     |
| `formula`, `rollup`, `count`, `lookup`        | **Do not migrate**           | Recompute as views, generated columns, or application logic |

### 3.2 Convert Airtable linked records to proper foreign keys

This is the single hardest part of the migration. Airtable's linked record
fields are symmetric many-to-many by default (creating a link in table A
automatically creates the reverse link in table B). You need to analyze each
link field and determine whether the actual relationship is:

- **Many-to-one** (e.g., Volume → Series): Add a `series_id` foreign key column
  to the volumes table. Most of your links are probably this type.
- **Many-to-many** (e.g., Volume → Creators for anthologies): Create a join
  table like `volume_creators(volume_id, creator_id, role)`.
- **One-to-one** (rare): FK on either side with a unique constraint.

The analysis process:

1. List all `multipleRecordLinks` fields from your schema dump
2. For each, check: does the field typically contain one linked record or
   multiple? (Query your dump to check max cardinality)
3. Decide on FK vs. join table
4. Note: Airtable creates _two_ link fields per relationship (one on each side).
   You only need to migrate one direction — the one you designate as the FK
   owner or the join table.

### 3.3 Handle attachments via Supabase Storage

Supabase Storage is built on top of Postgres with an S3-compatible API. The
plan:

1. Create a storage bucket for cover images: via Studio UI or API call to
   `http://localhost:8000/storage/v1/bucket` with
   `{ "id": "covers", "name": "covers", "public": true }`
2. Upload each attachment file from `airtable_attachments/` to the bucket, using
   a path that encodes the table and record:
   `covers/{table_name}/{new_record_uuid}/{filename}`
3. Store the Supabase Storage path (not a full URL) in a `cover_image_path text`
   column. Construct the full URL at query time:
   `{SUPABASE_URL}/storage/v1/object/public/covers/{path}`

This gives you permanent, non-expiring URLs — a major upgrade from Airtable.

### 3.4 The loading script

The loading phase works in three passes:

**Pass 1: Create tables and insert records (without links):**

```python
import json, psycopg2, uuid

# Load the dumps
with open("airtable_dump.json") as f:
    dump = json.load(f)
with open("airtable_schema.json") as f:
    schema = json.load(f)

conn = psycopg2.connect(
    host="localhost", port=5432,
    dbname="postgres", user="postgres",
    password="<your-password>"
)

# Build a mapping from Airtable record IDs to new UUIDs
id_map = {}  # rec_xxx -> uuid

for table_name, records in dump.items():
    for record in records:
        new_id = str(uuid.uuid4())
        id_map[record["id"]] = new_id
```

For each table, generate a `CREATE TABLE` statement from the schema mapping
(3.1), inserting scalar fields only. Populate records using the new UUIDs as
primary keys.

**Pass 2: Resolve links:**

After all records exist with their new UUIDs, iterate through link fields. For
each linked record array, look up the target UUID in `id_map` and either set the
FK column or insert into the join table.

**Pass 3: Upload attachments:**

Iterate through `airtable_attachments/`, upload each file to Supabase Storage,
and update the corresponding record's image path column.

### 3.5 Handle computed fields

Airtable formula, rollup, count, and lookup fields should **not** be migrated as
stored data. Instead:

- **Lookups**: Replace with JOINs in your queries or create Postgres VIEWs
- **Rollups/Counts**: Replace with aggregate queries or materialized views
- **Formulas**: Implement as Postgres generated columns (if simple) or computed
  in application code

---

## Phase 4: Verify and cut over

### 4.1 Verification checklist

- [ ] Record counts match across all tables
- [ ] Spot-check 10-20 records per table for data integrity
- [ ] All linked records resolve correctly (no orphaned FKs)
- [ ] Cover images load from Supabase Storage URLs
- [ ] Multi-select arrays preserved correctly
- [ ] Japanese text (kanji, hiragana, katakana) renders correctly (Postgres uses
      UTF-8 by default, so this should be fine, but verify)
- [ ] Date fields haven't shifted timezone

### 4.2 Build your schema's quality-of-life features

Once the data is in Postgres, you gain capabilities Airtable couldn't provide:

- **Full-text search** in Japanese using `pg_bigm` or `pgroonga` extensions (far
  better than Airtable's search for CJK text)
- **Materialized views** for complex aggregations (e.g., "series with missing
  volumes")
- **Row-level security** if you ever want to expose the API
- **Triggers** for computed fields that need to update when dependencies change
- **JSONB columns** for semi-structured metadata that varies across records

### 4.3 Parallel run

Keep Airtable active for 2-4 weeks after migration. During this period, any new
data entry goes into Supabase, but you can reference Airtable if you discover
missing or corrupted records.

---

## Key risks and mitigations

| Risk                                              | Mitigation                                                                                                                                   |
| ------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| Attachment URLs expire before download completes  | Run extraction on a fast connection; parallelize downloads with asyncio/aiohttp; if a download fails, re-fetch the record to get a fresh URL |
| Airtable API rate limit (5 req/sec)               | Add `time.sleep(0.2)` between requests; for ~20 tables with thousands of records, expect extraction to take 15-30 minutes                    |
| Linked record analysis is wrong (FK vs. M2M)      | You know your data model best — review each link field manually before writing the schema DDL                                                |
| pyairtable schema API doesn't expose all metadata | Supplement with the REST API directly (`GET /v0/meta/bases/{baseId}/tables`) for full field option details                                   |
| Docker resource pressure on laptop                | Supabase's full stack uses ~2-4GB RAM; OrbStack is more efficient than Docker Desktop, so you should be fine on a modern Mac                 |

---

## Estimated timeline

| Step                                              | Time                                                       |
| ------------------------------------------------- | ---------------------------------------------------------- |
| Supabase setup + configuration                    | 1-2 hours                                                  |
| Write extraction script + test on one table       | 2-3 hours                                                  |
| Full extraction run (all tables + attachments)    | 30-60 minutes (automated)                                  |
| Design Postgres schema (analyze links, write DDL) | 4-8 hours (this is the most intellectually demanding part) |
| Write + test loading script                       | 4-6 hours                                                  |
| Upload attachments to Storage                     | 30-60 minutes (automated)                                  |
| Verification + cleanup                            | 2-4 hours                                                  |
| **Total**                                         | **~2-3 focused days**                                      |

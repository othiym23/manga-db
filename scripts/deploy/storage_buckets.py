"""The project's Storage buckets: one per table whose image_path points into
it, all private (design: Storage).

Each takes its table's English glossary name in snake_case (ADR-008's English
fallback): storage-api accepts only ASCII bucket names (v1.98.7,
src/storage/limits.ts VALID_BUCKET_NAME), and refused 書影 with
InvalidBucketName (checked 2026-12-06)."""

# table name -> bucket id
TABLE_BUCKET: dict[str, str] = {
    "書影": "cover_image",
    "同人誌_書影": "doujinshi_cover_image",
    "結合商標": "composite_mark",
}

BUCKETS: tuple[str, ...] = tuple(TABLE_BUCKET.values())

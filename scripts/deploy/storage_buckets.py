"""The project's Storage buckets: one per table whose image_path points into
it, named after that table (design: Storage). All private."""

# table name -> bucket id
TABLE_BUCKET: dict[str, str] = {
    "書影": "書影",
    "同人誌_書影": "同人誌_書影",
    "結合商標": "結合商標",
}

BUCKETS: tuple[str, ...] = tuple(TABLE_BUCKET.values())

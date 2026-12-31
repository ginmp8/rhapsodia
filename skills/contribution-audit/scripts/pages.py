"""Bound a provider adapter's read-only page callback without persisting cursors."""


def collect_pages(read_page, limit=5):
    """read_page(cursor) returns sanitized rows and next cursor, None at proven end."""
    if type(limit) is not int or limit < 1:
        raise ValueError("positive page limit required")
    cursor = None
    seen = set()
    rows = {}
    coverage = "truncated"
    for page in range(1, limit + 1):
        batch, cursor = read_page(cursor)
        for row in batch:
            key = row["id"]
            if key in rows and rows[key] != row:
                raise ValueError("conflicting snapshots for one immutable event")
            rows[key] = row
        if cursor is None:
            coverage = "complete"
            break
        if not cursor or cursor in seen:
            break
        seen.add(cursor)
    return {"pages": page, "limit": limit, "coverage": coverage,
            "rows": [rows[key] for key in sorted(rows)]}

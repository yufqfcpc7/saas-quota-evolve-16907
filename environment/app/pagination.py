"""Stable offset and cursor pagination for list responses.

Ordering is the caller responsibility. This module only slices a list
that is already in a deterministic order and reports whether another
page exists, so list endpoints stay consistent under retries.
"""

import base64
import json
from collections import namedtuple

from .validation import parse_limit

Page = namedtuple("Page", ["items", "total", "limit", "offset",
                           "next_cursor"])


def encode_cursor(offset):
    raw = json.dumps({"offset": int(offset)},
                     separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def decode_cursor(cursor):
    if not cursor:
        return 0
    try:
        raw = base64.urlsafe_b64decode(cursor.encode("ascii"))
        value = json.loads(raw.decode("utf-8"))
        return max(0, int(value.get("offset", 0)))
    except (ValueError, TypeError, AttributeError):
        return 0


def paginate(items, limit=None, offset=0, cursor=None):
    total = len(items)
    page_size = parse_limit(limit, default=total or 50,
                            maximum=10000)
    start = decode_cursor(cursor) if cursor else max(0, int(offset or 0))
    start = min(start, total)
    end = min(total, start + page_size)
    next_cursor = encode_cursor(end) if end < total else None
    return Page(list(items[start:end]), total, page_size, start,
                next_cursor)


def page_body(page, key):
    return {key: page.items, "count": page.total,
            "returned": len(page.items), "limit": page.limit,
            "offset": page.offset, "next_cursor": page.next_cursor}


def chunked(items, size):
    step = max(1, int(size))
    for index in range(0, len(items), step):
        yield list(items[index:index + step])

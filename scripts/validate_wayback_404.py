#!/usr/bin/env python3
"""Small, deterministic HTTP header parser used by historical 404 validation."""

def header_value(headers: str, name: str) -> str:
    """Return the first case-insensitive header value without regex escaping traps."""
    if not isinstance(headers, str) or not isinstance(name, str) or not name.strip():
        return ""
    wanted = name.strip().casefold()
    for line in headers.splitlines():
        key, separator, value = line.partition(":")
        if separator and key.strip().casefold() == wanted:
            return value.strip()
    return ""

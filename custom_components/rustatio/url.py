"""Validation shared by the config flow and device links."""

import re
from urllib.parse import urlsplit, urlunsplit


def normalize_base_url(value: object) -> str | None:
    """Validate an HTTP base URL and preserve its proxy path."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    if any(char.isspace() or ord(char) < 32 for char in value) or any(
        char in value for char in "?#\\"
    ):
        return None
    try:
        url = urlsplit(value)
        host = url.hostname
        port = url.port
    except ValueError:
        return None
    if (
        url.scheme not in ("http", "https")
        or not host
        or any(char in url.netloc for char in "@%")
        or url.netloc.endswith(":")
        or port == 0
    ):
        return None
    if ":" in host:
        suffix = url.netloc.partition("]")[2]
        if not url.netloc.startswith("[") or (suffix and not suffix.startswith(":")):
            return None
        authority = f"[{host}]"
    else:
        if "[" in url.netloc or not re.fullmatch(r"[\w.-]+", host):
            return None
        authority = host
    default_port = 80 if url.scheme == "http" else 443
    if port is not None and port != default_port:
        authority = f"{authority}:{port}"
    return urlunsplit((url.scheme, authority, url.path.rstrip("/"), "", ""))

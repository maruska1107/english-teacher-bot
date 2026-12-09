import re
from urllib.parse import parse_qs, urlparse


def extract_zoom_meeting_id(meeting_link: str) -> str | None:
    try:
        parsed = urlparse(meeting_link.strip())
        host = parsed.hostname or ""
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https", "zoommtg"} or parsed.username is not None:
        return None
    if host not in {"zoom.us", "zoom.com"} and not host.endswith((".zoom.us", ".zoom.com")):
        return None

    query = parse_qs(parsed.query)
    for key in ("confno", "meeting_id"):
        if key in query:
            digits = re.sub(r"\D", "", query[key][0])
            return digits if 6 <= len(digits) <= 64 else None

    match = re.search(r"/(?:j|s|wc/join)/(\d{6,64})(?:/|$)", parsed.path)
    return match.group(1) if match else None

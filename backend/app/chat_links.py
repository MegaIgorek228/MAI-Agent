"""Render public admissions links without model-generated URL components."""

import re
from urllib.parse import urlsplit

_PUBLIC_PATHS = {
    "mai.ru": {"/"},
    "priem.mai.ru": {
        "/",
        "/base/score/",
        "/base/offers/",
        "/base/tuition-fees/",
        "/orders/deadlines/",
        "/calendar/",
    },
}
_URL = re.compile(
    r"https?://[^\s<>\"']+|(?<![\w.@/])(?:www\.|priem\.mai\.ru\b|mai\.ru\b)[^\s<>\"']*",
    re.IGNORECASE,
)


def public_chat_links(text: str) -> str:
    def replace(match: re.Match[str]) -> str:
        original = match.group()
        url = original.rstrip(".,;!?)]")
        suffix = original[len(url) :]
        try:
            parts = urlsplit(url if "://" in url else "https://" + url)
            host = parts.hostname
            path = parts.path.rstrip("/") + "/"
            canonical_host = "mai.ru" if host == "www.mai.ru" else host
            if parts.netloc.lower() == host and path in _PUBLIC_PATHS.get(canonical_host, ()):
                return f"https://{canonical_host}{path}{suffix}"
        except ValueError:
            pass
        return "[ссылка скрыта]" + suffix

    return _URL.sub(replace, text)

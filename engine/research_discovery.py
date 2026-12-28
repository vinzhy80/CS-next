"""No-key Research discovery adapters for public scholarly and encyclopedia indexes."""
from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener
from typing import Any

from engine.workspaces import WorkspaceError

MAX_RESPONSE_BYTES = 1_000_000


class _PlainText(HTMLParser):
    """Extract inert text from provider HTML fragments; discard active content."""
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden_depth = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag.lower() in {"script", "style", "noscript"}:
            self.hidden_depth += 1
        elif not self.hidden_depth and tag.lower() in {"br", "p", "div", "li"}:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "noscript"} and self.hidden_depth:
            self.hidden_depth -= 1
        elif not self.hidden_depth and tag.lower() in {"p", "div", "li"}:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self.hidden_depth:
            self.parts.append(data)


def _plain_text(value: Any, limit: int = 1_500) -> str:
    if not isinstance(value, str):
        return ""
    parser = _PlainText()
    try:
        parser.feed(value)
        parser.close()
        text = "".join(parser.parts)
    except Exception:
        text = value
    return re.sub(r"\s+", " ", text).strip()[:limit]


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req: Request, fp: Any, code: int, msg: str,
                         headers: Any, newurl: str) -> None:
        return None


def _get_json(url: str, *, timeout: float) -> dict[str, Any]:
    request = Request(url, headers={"Accept": "application/json",
        "User-Agent": "CS-next-Research/1.0 (public metadata discovery)"})
    opener = build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=timeout) as response:
            if response.status != 200:
                raise WorkspaceError(f"Provider Research merespons HTTP {response.status}")
            body = response.read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            raise WorkspaceError("Respons provider Research melebihi batas 1 MB")
        value = json.loads(body.decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError(f"Pencarian Research gagal: {exc}") from exc
    if not isinstance(value, dict):
        raise WorkspaceError("Format respons provider Research tidak valid")
    return value


def search_public_sources(query: str, *, provider: str = "wikipedia", limit: int = 10,
                          timeout: float = 8.0) -> dict[str, Any]:
    """Search a no-auth public index; results are candidates, never verified evidence."""
    if not isinstance(query, str) or not query.strip() or len(query) > 500:
        raise WorkspaceError("Query pencarian wajib diisi dan maksimal 500 karakter")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
        raise WorkspaceError("Limit pencarian harus antara 1 dan 20")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 1 <= timeout <= 20:
        raise WorkspaceError("Timeout pencarian harus antara 1 dan 20 detik")
    query = query.strip()
    if provider == "wikipedia":
        params = urlencode({"action": "query", "list": "search", "srsearch": query,
                            "format": "json", "utf8": "1", "srlimit": limit})
        payload = _get_json("https://en.wikipedia.org/w/api.php?" + params, timeout=float(timeout))
        rows = payload.get("query", {}).get("search", [])
        results = []
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict) or not isinstance(row.get("title"), str):
                continue
            title = row["title"].strip()
            if not title:
                continue
            page = row.get("pageid")
            results.append({"url": "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"), safe="()"),
                "title": title, "snippet": _plain_text(row.get("snippet", "")),
                "publisher": "Wikipedia", "provider_result_id": str(page or "")})
        return {"provider": provider, "query": query, "results": results,
                "notice": "Kandidat indeks ensiklopedia; bukan sumber terverifikasi."}
    if provider == "crossref":
        params = urlencode({"query.bibliographic": query, "rows": limit})
        payload = _get_json("https://api.crossref.org/works?" + params, timeout=float(timeout))
        rows = payload.get("message", {}).get("items", [])
        results = []
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict) or not isinstance(row.get("DOI"), str):
                continue
            titles = row.get("title") or []
            title = titles[0].strip() if titles and isinstance(titles[0], str) else ""
            if not title:
                continue
            authors = row.get("author") or []
            author = ", ".join(" ".join(filter(None, [item.get("given"), item.get("family")]))
                               for item in authors[:4] if isinstance(item, dict))
            date_parts = (row.get("published-print") or row.get("published-online") or {}).get("date-parts", [[]])
            date = "-".join(str(part) for part in (date_parts[0] if date_parts else []))
            results.append({"url": "https://doi.org/" + row["DOI"], "title": title,
                "snippet": _plain_text(row.get("abstract", "")),
                "publisher": str(row.get("publisher", ""))[:200], "author": author[:160],
                "published_at": date[:80], "provider_result_id": row["DOI"][:200]})
        return {"provider": provider, "query": query, "results": results,
                "notice": "Metadata Crossref; abstrak dan metadata tidak membuktikan kebenaran klaim."}

    raise WorkspaceError("Provider tidak dikenal. Pilih wikipedia atau crossref.")

def search_media_sources(query: str, *, media_type: str = "image", limit: int = 10,
                         timeout: float = 8.0) -> dict[str, Any]:
    """Discover openly indexed media candidates; never downloads or clears rights."""
    if not isinstance(query, str) or not query.strip() or len(query) > 500:
        raise WorkspaceError("Query media wajib diisi dan maksimal 500 karakter")
    if not isinstance(media_type, str) or media_type not in {"image", "audio", "video"}:
        raise WorkspaceError("Jenis media harus image, audio, atau video")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
        raise WorkspaceError("Limit media harus antara 1 dan 20")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 1 <= timeout <= 20:
        raise WorkspaceError("Timeout media harus antara 1 dan 20 detik")
    if media_type == "video":
        return _search_commons_video(query, limit, timeout)
    endpoint = "images" if media_type == "image" else "audio"
    params = urlencode({"q": query.strip(), "page_size": limit})
    payload = _get_json(f"https://api.openverse.org/v1/{endpoint}/?{params}", timeout=float(timeout))
    rows = payload.get("results", [])
    results = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or not isinstance(row.get("url"), str):
            continue
        results.append({
            "title": _plain_text(row.get("title", ""), 300),
            "creator": _plain_text(row.get("creator", ""), 200),
            "media_type": media_type,
            "source_url": row["url"][:2048],
            "landing_url": str(row.get("foreign_landing_url", ""))[:2048],
            "thumbnail_url": str(row.get("thumbnail", ""))[:2048],
            "license": str(row.get("license", ""))[:80],
            "license_version": str(row.get("license_version", ""))[:40],
            "attribution": _plain_text(row.get("attribution", ""), 500),
            "provider": "openverse",
            "candidate_state": "unreviewed",
            "rights_notice": "Lisensi dan atribusi wajib diperiksa pada halaman sumber sebelum penggunaan.",
        })
    return {
        "provider": "openverse", "query": query.strip(), "media_type": media_type,
        "results": results,
        "notice": "Kandidat media Openverse; hasil belum diunduh, diverifikasi, atau disetujui untuk penggunaan.",
    }


def _meta_value(metadata: Any, key: str) -> str:
    value = metadata.get(key) if isinstance(metadata, dict) else None
    if isinstance(value, dict):
        return _plain_text(value.get("value", ""), 500)
    return _plain_text(value, 500)


def _search_commons_video(query: str, limit: int, timeout: float) -> dict[str, Any]:
    """Search Wikimedia Commons for openly licensed video footage candidates.

    Returns metadata only. It never downloads footage, verifies rights, or
    assigns an asset to a scene.
    """
    params = urlencode({
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": f"filetype:video {query.strip()}", "gsrnamespace": 6,
        "gsrlimit": limit, "prop": "imageinfo",
        "iiprop": "url|mime|size|extmetadata",
    })
    payload = _get_json("https://commons.wikimedia.org/w/api.php?" + params, timeout=float(timeout))
    pages = payload.get("query", {}).get("pages", {})
    rows = list(pages.values()) if isinstance(pages, dict) else (pages if isinstance(pages, list) else [])
    results = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        info_list = row.get("imageinfo")
        info = info_list[0] if isinstance(info_list, list) and info_list and isinstance(info_list[0], dict) else {}
        mime = str(info.get("mime", ""))
        url = info.get("url")
        if not mime.startswith("video/") or not isinstance(url, str):
            continue
        metadata = info.get("extmetadata", {})
        title = _plain_text(str(row.get("title", "")).removeprefix("File:"), 300)
        landing = info.get("descriptionurl") or ("https://commons.wikimedia.org/wiki/" + quote("File:" + title.replace(" ", "_")))
        results.append({
            "title": title,
            "creator": _meta_value(metadata, "Artist"),
            "media_type": "video",
            "source_url": url[:2048],
            "landing_url": str(landing)[:2048],
            "thumbnail_url": str(info.get("thumburl", ""))[:2048],
            "license": _meta_value(metadata, "LicenseShortName")[:80],
            "license_url": _meta_value(metadata, "LicenseUrl")[:1000],
            "license_version": "",
            "attribution": _meta_value(metadata, "Credit")[:500] or _meta_value(metadata, "Artist")[:500],
            "provider": "wikimedia_commons",
            "candidate_state": "unreviewed",
            "rights_notice": "Lisensi dan atribusi wajib diperiksa pada halaman sumber sebelum penggunaan.",
        })
    return {
        "provider": "wikimedia_commons", "query": query.strip(), "media_type": "video",
        "results": results[:limit],
        "notice": "Kandidat footage Wikimedia Commons; hasil belum diunduh, diverifikasi, atau disetujui untuk penggunaan.",
    }

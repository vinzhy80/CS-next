"""Project-scoped research claims and evidence ledger for CS-next."""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import tempfile
import uuid
from urllib.parse import urlsplit
from pathlib import Path
from typing import Any

from engine.projects import _project_dir, get_project
from engine.file_lock import serialized_update
from engine.evidence import capture_research_snapshots
from engine.workspaces import _workspace_dir
from engine.references import get_reference
from engine.workspace_library import (
    get_workspace_reference, is_reference_linked, list_workspace_references,
    create_workspace_reference, _library_root, _project_links_root,
    _write as _write_workspace_library, _read as _read_workspace_library,
)
from engine.workspaces import WorkspaceError, _now

RESEARCH_VERDICTS = frozenset({"unverified", "supported", "contradicted", "mixed", "insufficient_evidence"})


def _text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    if not isinstance(value, str):
        raise WorkspaceError(f"{field} harus berupa teks")
    value = value.strip()
    if required and not value:
        raise WorkspaceError(f"{field} wajib diisi")
    if len(value) > limit:
        raise WorkspaceError(f"{field} maksimal {limit} karakter")
    if any(ord(c) < 32 and c not in "\n\t" for c in value):
        raise WorkspaceError(f"{field} mengandung karakter kontrol")
    return value


def _reference_ids(workspace_id: str, project_id: str, value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) > 30:
        raise WorkspaceError("Daftar sumber harus berisi maksimal 30 ID Referensi")
    result = []
    for reference_id in value:
        if not isinstance(reference_id, str):
            raise WorkspaceError("ID Referensi harus berupa teks")
        normalized = reference_id.lower()
        if normalized in result:
            continue
        try:
            get_reference(workspace_id, project_id, normalized)
        except WorkspaceError:
            if not is_reference_linked(workspace_id, project_id, normalized):
                raise WorkspaceError("Referensi Research harus berasal dari Project atau Workspace Reference Library yang tertaut")
            get_workspace_reference(workspace_id, normalized)
        result.append(normalized)
    return result


def _root(workspace_id: str, project_id: str, *, create: bool = False) -> Path:
    get_project(workspace_id, project_id)
    project = _project_dir(workspace_id, project_id)
    root = project / "research"
    if root.is_symlink():
        raise WorkspaceError("Direktori Research tidak aman")
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    if not root.exists():
        return root
    if not root.is_dir():
        raise WorkspaceError("Lokasi Research bukan direktori")
    resolved = root.resolve(strict=True)
    if resolved.parent != project:
        raise WorkspaceError("Direktori Research berada di luar Project")
    return resolved


def _path(workspace_id: str, project_id: str, research_id: str) -> Path:
    if not isinstance(research_id, str) or not re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        research_id, re.IGNORECASE,
    ):
        raise WorkspaceError("ID Research tidak valid")
    root = _root(workspace_id, project_id)
    candidate = root / f"{research_id.lower()}.json"
    if candidate.is_symlink() or not candidate.is_file():
        raise WorkspaceError("Research tidak ditemukan atau tidak aman")
    if candidate.resolve(strict=True).parent != root:
        raise WorkspaceError("Research berada di luar Project")
    return candidate


def _read(path: Path) -> dict[str, Any]:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            record = json.load(stream)
    except FileNotFoundError as exc:
        raise WorkspaceError("Research tidak ditemukan") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Data Research rusak atau tidak dapat dibaca") from exc
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise WorkspaceError("Versi data Research tidak didukung")
    return record


def _write(root: Path, path: Path, record: dict[str, Any]) -> None:
    fd = None
    temp_path = None
    try:
        fd, temp_path = tempfile.mkstemp(prefix=".research-", suffix=".tmp", dir=root)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(record, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, path)
        temp_path = None
    except OSError as exc:
        raise WorkspaceError("Gagal menyimpan Research") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temp_path is not None:
            try:
                os.unlink(temp_path)
            except OSError:
                pass


def _validate_verdict(verdict: Any, source_ids: list[str]) -> str:
    if not isinstance(verdict, str) or verdict not in RESEARCH_VERDICTS:
        raise WorkspaceError(f"Verdict harus salah satu dari: {', '.join(sorted(RESEARCH_VERDICTS))}")
    if verdict in {"supported", "contradicted", "mixed"} and not source_ids:
        raise WorkspaceError("Verdict terverifikasi harus memiliki minimal satu Referensi")
    return verdict


@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / '.reference-knowledge-update.lock')
@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / '.research-update.lock')
def create_research_item(
    workspace_id: str, project_id: str, claim: str, *,
    assessment: str = "", reference_ids: list[str] | None = None,
    verdict: str = "unverified", limitations: str = "",
) -> dict[str, Any]:
    root = _root(workspace_id, project_id, create=True)
    sources = _reference_ids(workspace_id, project_id, [] if reference_ids is None else reference_ids)
    clean_verdict = _validate_verdict(verdict, sources)
    now = _now()
    record = {
        "schema_version": 1, "id": str(uuid.uuid4()),
        "workspace_id": workspace_id, "project_id": project_id,
        "claim": _text(claim, "Klaim", 2_000, required=True),
        "assessment": _text(assessment, "Penilaian", 10_000),
        "reference_ids": sources, "reference_snapshots": capture_research_snapshots(workspace_id, project_id, sources), "verdict": clean_verdict,
        "verification_state": "assessment_only",
        "limitations": _text(limitations, "Batasan Bukti", 4_000),
        "created_at": now, "updated_at": now,
    }
    _write(root, root / f"{record['id']}.json", record)
    return record


def get_research_item(workspace_id: str, project_id: str, research_id: str) -> dict[str, Any]:
    record = _read(_path(workspace_id, project_id, research_id))
    if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id or record.get("id") != research_id.lower():
        raise WorkspaceError("Research tidak cocok dengan Project")
    return record


def list_research_items(workspace_id: str, project_id: str) -> list[dict[str, Any]]:
    root = _root(workspace_id, project_id)
    if not root.exists():
        return []
    records = []
    for path in root.glob("*.json"):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            record = _read(path)
            if record.get("workspace_id") == workspace_id and record.get("project_id") == project_id and record.get("id") == path.stem:
                records.append(record)
        except (OSError, WorkspaceError):
            continue
    return sorted(records, key=lambda item: item.get("updated_at", ""), reverse=True)


@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / '.reference-knowledge-update.lock')
@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / '.research-update.lock')
def update_research_item(
    workspace_id: str, project_id: str, research_id: str, *,
    claim: str | None = None, assessment: str | None = None,
    reference_ids: list[str] | None = None, verdict: str | None = None,
    limitations: str | None = None,
) -> dict[str, Any]:
    if all(value is None for value in (claim, assessment, reference_ids, verdict, limitations)):
        raise WorkspaceError("Tidak ada perubahan Research yang diminta")
    path = _path(workspace_id, project_id, research_id)
    record = _read(path)
    if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id or record.get("id") != research_id.lower():
        raise WorkspaceError("Research tidak cocok dengan Project")
    sources = record["reference_ids"] if reference_ids is None else _reference_ids(workspace_id, project_id, reference_ids)
    next_verdict = record["verdict"] if verdict is None else verdict
    record["verdict"] = _validate_verdict(next_verdict, sources)
    # A verdict label is an agent/user assessment, never a verified fact.
    # Keep this explicit on both new and subsequently edited legacy records.
    record["verification_state"] = "assessment_only"
    if reference_ids is not None:
        record["reference_snapshots"] = capture_research_snapshots(workspace_id, project_id, sources)
        record["captures"] = [
            item for item in record.get("captures", [])
            if item.get("reference_id") in sources
        ]
        record["evidence"] = [
            item for item in record.get("evidence", [])
            if item.get("reference_id") in sources
        ]
        record["human_review"] = None
    record["reference_ids"] = sources
    if claim is not None:
        record["claim"] = _text(claim, "Klaim", 2_000, required=True)
    if assessment is not None:
        record["assessment"] = _text(assessment, "Penilaian", 10_000)
    if limitations is not None:
        record["limitations"] = _text(limitations, "Batasan Bukti", 4_000)
    record["updated_at"] = _now()
    _write(path.parent, path, record)
    return record


def _capture_integrity_valid(capture: dict[str, Any]) -> bool:
    """Verify captured text against its stored digest before trusting its locators."""
    text = capture.get("text")
    digest = capture.get("text_sha256")
    if not isinstance(text, str) or not isinstance(digest, str):
        return False
    return hashlib.sha256(text.encode("utf-8")).hexdigest() == digest


def _evidence_integrity_valid(record: dict[str, Any]) -> bool:
    raw_captures = record.get("captures", [])
    raw_evidence = record.get("evidence", [])
    if not isinstance(raw_captures, list) or not isinstance(raw_evidence, list):
        return False
    if any(
        not isinstance(capture, dict)
        or (capture.get("capture_state") == "captured" and not _capture_integrity_valid(capture))
        for capture in raw_captures
    ):
        return False
    captures = {
        item.get("reference_id"): item
        for item in raw_captures
        if isinstance(item, dict)
    }
    for item in record.get("evidence", []):
        if not isinstance(item, dict):
            return False
        capture = captures.get(item.get("reference_id"))
        if not capture or not _capture_integrity_valid(capture):
            return False
        if capture.get("text_sha256") != item.get("source_text_sha256"):
            return False
        locator = item.get("locator")
        if not isinstance(locator, dict) or locator.get("type") != "text_offset":
            return False
        start, end = locator.get("start"), locator.get("end")
        if (not isinstance(start, int) or isinstance(start, bool)
                or not isinstance(end, int) or isinstance(end, bool)
                or start < 0 or end <= start or end > len(capture["text"])):
            return False
        if capture["text"][start:end] != item.get("quote"):
            return False
    return True


def is_research_integrity_valid(record: dict[str, Any]) -> bool:
    """Return whether captured text and every attached evidence locator remain intact."""
    return _evidence_integrity_valid(record)


def _evidence_revision(record: dict[str, Any]) -> str:
    payload = {
        "claim": record.get("claim", ""),
        "captures": [
            {"reference_id": item.get("reference_id"), "text_sha256": item.get("text_sha256")}
            for item in record.get("captures", [])
        ],
        "evidence": record.get("evidence", []),
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def assess_capture_quality(capture: dict[str, Any]) -> dict[str, Any]:
    """Describe capture metadata signals; not source credibility or fact verification."""
    requested, final = capture.get("requested_url", ""), capture.get("final_url", capture.get("requested_url", ""))
    try:
        left, right = urlsplit(requested), urlsplit(final)
        left_origin = (left.scheme.lower(), left.hostname, left.port)
        right_origin = (right.scheme.lower(), right.hostname, right.port)
        secure = right.scheme.lower() == "https"
    except (TypeError, ValueError):
        left_origin = right_origin = None
        secure = False
    status = capture.get("http_status")
    successful = isinstance(status, int) and not isinstance(status, bool) and 200 <= status < 300
    title = capture.get("title")
    has_title = isinstance(title, str) and bool(title.strip())
    text = capture.get("text")
    length = len(text) if isinstance(text, str) else 0
    redirected = left_origin is not None and right_origin is not None and left_origin != right_origin
    signals = [
        {"code": "https_transport", "status": "pass" if secure else "warning", "detail": "URL akhir menggunakan HTTPS" if secure else "URL akhir tidak menggunakan HTTPS"},
        {"code": "http_response", "status": "pass" if successful else "warning", "detail": "Respons HTTP sukses" if successful else "Status HTTP tidak tersedia atau bukan 2xx"},
        {"code": "document_title", "status": "pass" if has_title else "warning", "detail": "Judul dokumen tersedia" if has_title else "Judul dokumen tidak tersedia"},
        {"code": "extracted_text", "status": "pass" if length >= 500 else "warning", "detail": f"{length} karakter teks berhasil diekstrak" if length else "Teks hasil ekstraksi kosong atau tidak valid"},
        {"code": "redirect_origin", "status": "warning" if redirected else "pass", "detail": "Asal URL berubah setelah pengalihan; periksa tujuan akhir" if redirected else "Asal URL tidak berubah"},
    ]
    return {"method": "capture_metadata_heuristic_v1", "signals": signals, "limitations": [
        "Indikator ini hanya menilai metadata teknis tangkapan.",
        "Tidak menilai reputasi penerbit, independensi sumber, bias, otoritas, atau kebenaran klaim.",
        "HTTPS dan respons HTTP sukses bukan bukti bahwa isi sumber dapat dipercaya.",
    ]}


def _origin(value: str | None) -> tuple[str, str] | None:
    """Return (scheme, hostname) for independence comparison, or None if invalid."""
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = urlsplit(value)
        if not parsed.scheme or not parsed.hostname:
            return None
        return (parsed.scheme.lower(), parsed.hostname.lower())
    except (TypeError, ValueError):
        return None


def assess_source_independence(captures: list[dict[str, Any]],
                               assessments: list[dict[str, Any]]) -> dict[str, Any]:
    """Assess whether captured sources are independent of each other.

    Independence is determined by origin (scheme+hostname) and publisher name.
    Sources sharing the same origin or publisher are NOT independent.
    Does not assess credibility, truth, or bias.
    """
    if not isinstance(captures, list) or not isinstance(assessments, list):
        return {
            "method": "source_independence_v1",
            "independent": False,
            "reason": "invalid_input",
            "groups": [],
            "group_count": 0,
            "limitations": ["Independensi hanya berdasarkan origin dan nama penerbit yang tersedia."],
        }

    capture_by_ref: dict[str, dict[str, Any]] = {}
    for item in captures:
        if isinstance(item, dict) and item.get("reference_id"):
            capture_by_ref[item["reference_id"]] = item

    assessment_by_ref: dict[str, dict[str, Any]] = {}
    for item in assessments:
        if isinstance(item, dict) and item.get("reference_id"):
            assessment_by_ref[item["reference_id"]] = item

    groups: dict[str, list[str]] = {}
    ungrouped: list[str] = []

    for ref_id, capture in capture_by_ref.items():
        assessment = assessment_by_ref.get(ref_id)
        origin = _origin(capture.get("final_url") or capture.get("requested_url"))
        publisher = ""
        if isinstance(assessment, dict):
            publisher = str(assessment.get("publisher_name", "") or "").strip().lower()
        elif isinstance(capture, dict):
            publisher = str(capture.get("publisher", "") or "").strip().lower()

        key = f"{origin[0]}:{origin[1]}|{publisher}" if origin and publisher else (
            f"origin:{origin[0]}:{origin[1]}" if origin else f"publisher:{publisher}" if publisher else "unidentified"
        )
        if key.startswith("unidentified"):
            ungrouped.append(ref_id)
        else:
            groups.setdefault(key, []).append(ref_id)

    independent_groups = [g for g in groups.values() if len(g) == 1]
    all_independent = (
        len(ungrouped) == 0
        and len(groups) == len(capture_by_ref)
        and all(len(g) == 1 for g in groups.values())
    )

    return {
        "method": "source_independence_v1",
        "independent": all_independent,
        "total_sources": len(capture_by_ref),
        "independent_groups": sorted(g for g in groups.values() if len(g) == 1),
        "shared_groups": sorted(g for g in groups.values() if len(g) > 1),
        "ungrouped": sorted(ungrouped),
        "group_count": len(groups),
        "independent_group_count": len(independent_groups),
        "limitations": [
            "Independensi hanya berdasarkan origin (skema+nama host) dan nama penerbit yang tersedia.",
            "Sumber dalam domain berbeda tetapi milik korporasi sama tidak terdeteksi sebagai terikat.",
            "Tidak menilai kredibilitas, bias, otoritas, atau kebenaran isi.",
        ],
    }


def assess_source_quality(capture: dict[str, Any]) -> dict[str, Any]:
    """Broader source quality assessment combining technical and publisher signals.

    Does not assess factual truth or publisher credibility beyond available signals.
    """
    technical = assess_capture_quality(capture)

    requested = capture.get("requested_url", "")
    final = capture.get("final_url", requested)
    origin = _origin(final)

    publisher = capture.get("publisher", "")
    author = capture.get("author", "")
    published_at = capture.get("published_at", "")
    snippet = capture.get("snippet", "")

    publisher_signals = []
    if isinstance(publisher, str) and publisher.strip():
        publisher_signals.append({"code": "publisher_disclosed", "status": "pass", "detail": "Nama penerbit tertera"})
    else:
        publisher_signals.append({"code": "publisher_disclosed", "status": "warning", "detail": "Nama penerbit tidak tertera"})

    if isinstance(author, str) and author.strip():
        publisher_signals.append({"code": "author_disclosed", "status": "pass", "detail": "Nama penulis tertera"})
    else:
        publisher_signals.append({"code": "author_disclosed", "status": "warning", "detail": "Nama penulis tidak tertera"})

    if isinstance(published_at, str) and published_at.strip():
        publisher_signals.append({"code": "date_disclosed", "status": "pass", "detail": "Tanggal publikasi tertera"})
    else:
        publisher_signals.append({"code": "date_disclosed", "status": "warning", "detail": "Tanggal publikasi tidak tertera"})

    if isinstance(snippet, str) and len(snippet.strip()) >= 50:
        publisher_signals.append({"code": "descriptive_snippet", "status": "pass", "detail": "Ringkasan deskriptif tersedia"})
    else:
        publisher_signals.append({"code": "descriptive_snippet", "status": "warning", "detail": "Ringkasan deskriptif tidak tersedia atau terlalu pendek"})

    all_signals = technical["signals"] + publisher_signals
    passed = sum(1 for s in all_signals if s.get("status") == "pass")
    total = len(all_signals)

    quality_tier = "low"
    if total > 0 and passed >= total * 0.8:
        quality_tier = "high"
    elif total > 0 and passed >= total * 0.5:
        quality_tier = "medium"

    return {
        "method": "source_quality_heuristic_v1",
        "origin": {"scheme": origin[0], "hostname": origin[1]} if origin else None,
        "quality_tier": quality_tier,
        "signals_passed": passed,
        "signals_total": total,
        "signals": all_signals,
        "limitations": [
            "Kualitas sumber hanya berdasarkan sinyal yang tersedia dalam metadata tangkapan.",
            "Tidak menilai reputasi penerbit, independensi, bias, otoritas, atau kebenaran fakta.",
            "Sinyal publisher tersedia hanya jika sebelumnya dicatat pada referensi atau penangkapan.",
        ],
    }


def _discovery_url(value: Any) -> str:
    raw = _text(value, "URL hasil pencarian", 2_048, required=True)
    try:
        parsed = urlsplit(raw)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            raise ValueError
        if parsed.username or parsed.password:
            raise ValueError
        port = parsed.port
        host = parsed.hostname.encode("idna").decode("ascii").lower()
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            address = None
        if address is not None and not address.is_global:
            raise ValueError
        netloc = f"[{host}]" if ":" in host else host
        if port is not None and not ((parsed.scheme.lower() == "http" and port == 80) or (parsed.scheme.lower() == "https" and port == 443)):
            netloc = f"{netloc}:{port}"
        return parsed._replace(scheme=parsed.scheme.lower(), netloc=netloc, fragment="").geturl()
    except (UnicodeError, ValueError) as exc:
        raise WorkspaceError("URL hasil pencarian harus HTTP(S), valid, dan tanpa kredensial/host privat") from exc


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / '.research-update.lock')
def record_research_discovery(
    workspace_id: str, project_id: str, research_id: str, query: str, provider: str,
    results: list[dict[str, Any]],
) -> dict[str, Any]:
    """Persist normalized provider search results as candidates, never as captured evidence."""
    query = _text(query, "Query pencarian", 500, required=True)
    provider = _text(provider, "Provider pencarian", 80, required=True)
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}", provider):
        raise WorkspaceError("ID provider pencarian tidak valid")
    if not isinstance(results, list) or len(results) > 30:
        raise WorkspaceError("Hasil pencarian harus berupa daftar maksimal 30 kandidat")
    record = get_research_item(workspace_id, project_id, research_id)
    candidates = record.get("discovery_candidates", [])
    sessions = record.get("discovery_sessions", [])
    if not isinstance(candidates, list) or not isinstance(sessions, list):
        raise WorkspaceError("Data kandidat Discovery rusak")
    by_url = {item.get("canonical_url"): item for item in candidates if isinstance(item, dict) and isinstance(item.get("canonical_url"), str)}
    now = _now()
    accepted = []
    for raw in results:
        if not isinstance(raw, dict):
            raise WorkspaceError("Setiap hasil pencarian harus berupa objek")
        url = _discovery_url(raw.get("url"))
        title = _text(raw.get("title", ""), "Judul kandidat", 300, required=True)
        snippet = _text(raw.get("snippet", ""), "Ringkasan kandidat", 1_500)
        publisher = _text(raw.get("publisher", ""), "Penerbit kandidat", 200)
        author = _text(raw.get("author", ""), "Penulis kandidat", 160)
        published_at = _text(raw.get("published_at", ""), "Tanggal publikasi kandidat", 80)
        provider_result_id = _text(raw.get("provider_result_id", ""), "ID hasil provider", 200)
        candidate = by_url.get(url)
        if candidate is None:
            if len(candidates) >= 100:
                continue
            candidate = {"id": str(uuid.uuid4()), "canonical_url": url, "title": title,
                         "snippet": snippet, "publisher": publisher, "author": author,
                         "published_at": published_at, "discovery_sources": [],
                         "candidate_state": "discovered", "discovered_at": now}
            candidates.append(candidate)
            by_url[url] = candidate
        else:
            # Refresh descriptive metadata, but never overwrite captured source text/evidence.
            candidate.update({"title": title, "snippet": snippet, "publisher": publisher,
                              "author": author, "published_at": published_at})
        sources = candidate.setdefault("discovery_sources", [])
        provenance = {"provider": provider, "provider_result_id": provider_result_id, "query": query, "seen_at": now}
        if not any(item.get("provider") == provider and item.get("provider_result_id") == provider_result_id and item.get("query") == query for item in sources if isinstance(item, dict)):
            sources.append(provenance)
            candidate["discovery_sources"] = sources[-10:]
        candidate["last_seen_at"] = now
        accepted.append(candidate["id"])
    session = {"provider": provider, "query": query, "received_count": len(results),
               "accepted_candidate_ids": accepted, "discovered_at": now}
    sessions.append(session)
    record["discovery_candidates"] = candidates[-100:]
    record["discovery_sessions"] = sessions[-20:]
    record["updated_at"] = now
    _write(_root(workspace_id, project_id, create=True), _path(workspace_id, project_id, research_id), record)
    return {"provider": provider, "query": query, "received_count": len(results),
            "accepted_count": len(accepted), "candidate_ids": accepted,
            "candidates": [item for item in candidates if item.get("id") in set(accepted)]}
@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / '.reference-knowledge-update.lock')
@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / '.research-update.lock')
def promote_research_discovery_candidate(workspace_id: str, project_id: str, research_id: str, candidate_id: str) -> dict[str, Any]:
    """Promote one discovered URL into the Workspace Reference Library and link it to this Research item."""
    candidate_id = _text(candidate_id, "ID kandidat", 36, required=True).lower()
    if not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", candidate_id):
        raise WorkspaceError("ID kandidat Discovery tidak valid")
    record = get_research_item(workspace_id, project_id, research_id)
    candidates = record.get("discovery_candidates", [])
    if not isinstance(candidates, list):
        raise WorkspaceError("Daftar kandidat Discovery rusak")
    candidate = next((item for item in candidates if isinstance(item, dict) and item.get("id") == candidate_id), None)
    if candidate is None:
        raise WorkspaceError("Kandidat tidak ditemukan pada Research ini")
    if candidate.get("candidate_state") == "promoted" and isinstance(candidate.get("reference_id"), str):
        reference = get_workspace_reference(workspace_id, candidate["reference_id"])
        if not is_reference_linked(workspace_id, project_id, reference["id"]):
            raise WorkspaceError("Referensi hasil promosi tidak lagi tertaut ke Project")
        if reference["id"] not in record.get("reference_ids", []):
            record["reference_ids"] = _reference_ids(workspace_id, project_id, record.get("reference_ids", []) + [reference["id"]])
            record["reference_snapshots"] = capture_research_snapshots(workspace_id, project_id, record["reference_ids"])
            record["updated_at"] = _now()
            _write(_root(workspace_id, project_id, create=True), _path(workspace_id, project_id, research_id), record)
        return {"candidate": candidate, "reference": {**reference, "project_id": project_id}, "reused": True}
    source_url = _discovery_url(candidate.get("canonical_url"))
    title = _text(candidate.get("title", "")[:160] if isinstance(candidate.get("title", ""), str) else candidate.get("title"), "Judul kandidat", 160, required=True)
    library = list_workspace_references(workspace_id)
    reference = next((item for item in library if item.get("source_url") and _discovery_url(item["source_url"]) == source_url), None)
    reused = reference is not None
    if reference is None:
        notes = "Discovery candidate: " + candidate_id
        snippet = candidate.get("snippet", "")
        if isinstance(snippet, str) and snippet.strip():
            notes += "\n\nSearch snippet (unverified): " + snippet.strip()[:1500]
        reference = create_workspace_reference(workspace_id, title, source_url=source_url, source_type="article",
            creator=candidate.get("publisher", "")[:160] if isinstance(candidate.get("publisher", ""), str) else "",
            notes=notes, tags=["discovery"])
        reference["discovery_origin"] = {"project_id": project_id, "research_id": research_id, "candidate_id": candidate_id}
        reference["discovery_sources"] = candidate.get("discovery_sources", [])[-10:]
        library_root = _library_root(workspace_id)
        _write_workspace_library(library_root, library_root / (reference["id"] + ".json"), reference)
    links_root = _project_links_root(workspace_id, project_id, create=True)
    link_path = links_root / (reference["id"] + ".json")
    if link_path.is_symlink():
        raise WorkspaceError("Project reference link tidak aman")
    if link_path.exists():
        link = _read_workspace_library(link_path)
        if link.get("workspace_id") != workspace_id or link.get("project_id") != project_id or link.get("reference_id") != reference["id"]:
            raise WorkspaceError("Project reference link sudah ada dengan data yang tidak cocok")
    else:
        _write_workspace_library(links_root, link_path, {"schema_version": 1, "workspace_id": workspace_id, "project_id": project_id, "reference_id": reference["id"], "linked_at": _now()})
    reference_ids = record.get("reference_ids", [])
    if reference["id"] not in reference_ids:
        reference_ids = _reference_ids(workspace_id, project_id, reference_ids + [reference["id"]])
        record["reference_ids"] = reference_ids
        record["reference_snapshots"] = capture_research_snapshots(workspace_id, project_id, reference_ids)
    candidate["candidate_state"] = "promoted"
    candidate["reference_id"] = reference["id"]
    candidate["promoted_at"] = _now()
    record["discovery_candidates"] = candidates
    record["updated_at"] = _now()
    _write(_root(workspace_id, project_id, create=True), _path(workspace_id, project_id, research_id), record)
    return {"candidate": candidate, "reference": {**reference, "project_id": project_id}, "reused": reused}
@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / '.research-update.lock')
def capture_research_source(
    workspace_id: str, project_id: str, research_id: str, reference_id: str,
    *, timeout: float = 8.0, max_bytes: int = 1_000_000,
) -> dict[str, Any]:
    """Fetch a linked reference and pin its extracted text to this claim record."""
    from engine.source_capture import capture_source
    record = get_research_item(workspace_id, project_id, research_id)
    reference_id = _text(reference_id, "ID Referensi", 64, required=True).lower()
    if reference_id not in record.get("reference_ids", []):
        raise WorkspaceError("Referensi tidak terhubung ke klaim Research ini")
    reference = get_reference(workspace_id, project_id, reference_id)
    source_url = reference.get("source_url", "")
    if not source_url:
        raise WorkspaceError("Referensi belum memiliki URL sumber")
    def record_attempt(state: str, error: str = "") -> None:
        attempts = record.get("capture_attempts", [])
        if not isinstance(attempts, list):
            raise WorkspaceError("Riwayat percobaan tangkap sumber rusak")
        attempts.append({
            "reference_id": reference_id,
            "state": state,
            "error": _text(error, "Kesalahan tangkap sumber", 500),
            "attempted_at": _now(),
        })
        record["capture_attempts"] = attempts[-10:]
        record["updated_at"] = _now()
        _write(_root(workspace_id, project_id, create=True),
               _path(workspace_id, project_id, research_id), record)

    try:
        captured = capture_source(source_url, timeout=timeout, max_bytes=max_bytes)
    except ValueError as exc:
        message = _text(str(exc), "Kesalahan tangkap sumber", 500) or "Pengambilan sumber gagal"
        record_attempt("failed", message)
        raise WorkspaceError(message) from exc
    if not isinstance(captured, dict) or not _capture_integrity_valid(captured):
        message = "Digest teks sumber tidak cocok dengan hasil tangkapan"
        record_attempt("failed", message)
        raise WorkspaceError(message)
    captures = record.setdefault("captures", [])
    captures = [item for item in captures if item.get("reference_id") != reference_id]
    captured["reference_id"] = reference_id
    captured["reference_title"] = reference.get("title", "")
    captured["quality_assessment"] = assess_capture_quality(captured)
    captures.append(captured)
    record["captures"] = captures
    record["source_assessments"] = [
        item for item in record.get("source_assessments", [])
        if not isinstance(item, dict) or item.get("reference_id") != reference_id
    ]
    record["evidence"] = [
        item for item in record.get("evidence", [])
        if item.get("reference_id") != reference_id
    ]
    record["human_review"] = None
    record_attempt("captured")
    return captured


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / '.research-update.lock')
def assess_research_source(workspace_id: str, project_id: str, research_id: str, reference_id: str, *,
                           reviewer: str, publisher_name: str = '', author_name: str = '',
                           source_role: str = 'unknown', independence_group: str = '',
                           relationship: str = 'unknown', methodology: str = 'unknown',
                           expertise: str = 'unknown', editorial_standards: str = 'unknown',
                           funding_disclosure: str = 'unknown', notes: str = '') -> dict[str, Any]:
    """Store reviewer-supplied source observations pinned to one captured revision."""
    reference_id = _text(reference_id, 'ID Referensi', 64, required=True).lower()
    reviewer = _text(reviewer, 'Peninjau', 120, required=True)
    allowed = {
        'source_role': {'primary', 'secondary', 'tertiary', 'unknown'},
        'relationship': {'independent', 'same_origin', 'syndicated', 'unknown'},
        'methodology': {'transparent', 'partial', 'not_disclosed', 'unknown'},
        'expertise': {'documented', 'claimed', 'not_documented', 'unknown'},
        'editorial_standards': {'published', 'partly_visible', 'not_visible', 'unknown'},
        'funding_disclosure': {'disclosed', 'partial', 'not_disclosed', 'unknown'},
    }
    values = {'source_role': source_role, 'relationship': relationship, 'methodology': methodology,
              'expertise': expertise, 'editorial_standards': editorial_standards,
              'funding_disclosure': funding_disclosure}
    for field, choices in allowed.items():
        if not isinstance(values[field], str) or values[field] not in choices:
            raise WorkspaceError(f'Nilai {field} tidak valid')
    record = get_research_item(workspace_id, project_id, research_id)
    if reference_id not in record.get('reference_ids', []):
        raise WorkspaceError('Referensi tidak terhubung ke klaim Research ini')
    capture = next((item for item in record.get('captures', [])
                    if isinstance(item, dict) and item.get('reference_id') == reference_id), None)
    if not capture or capture.get('capture_state') != 'captured' or not _capture_integrity_valid(capture):
        raise WorkspaceError('Sumber harus ditangkap dan integritasnya valid sebelum dinilai')
    assessment = {
        'id': str(uuid.uuid4()), 'reference_id': reference_id,
        'capture_text_sha256': capture['text_sha256'], 'reviewer': reviewer,
        'publisher_name': _text(publisher_name, 'Nama penerbit', 200),
        'author_name': _text(author_name, 'Nama penulis', 160), **values,
        'independence_group': _text(independence_group, 'Kelompok independensi', 160),
        'notes': _text(notes, 'Catatan penilaian sumber', 2000),
        'assessment_kind': 'human_editorial_observation', 'assessed_at': _now(),
        'limitations': ['Observasi reviewer, bukan verifikasi reputasi atau kebenaran sumber.',
                        'Sumber syndicated/same-origin atau dalam kelompok sama bukan konfirmasi independen.',
                        'unknown berarti belum diketahui/diperiksa, bukan bukti negatif.'],
    }
    assessments = record.get('source_assessments', [])
    if not isinstance(assessments, list):
        raise WorkspaceError('Data penilaian sumber rusak')
    record['source_assessments'] = [item for item in assessments
                                    if not isinstance(item, dict) or item.get('reference_id') != reference_id]
    record['source_assessments'].append(assessment)
    record['human_review'] = None
    record['updated_at'] = _now()
    _write(_root(workspace_id, project_id, create=True), _path(workspace_id, project_id, research_id), record)
    return assessment

@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / '.research-update.lock')
def add_claim_evidence(
    workspace_id: str, project_id: str, research_id: str, reference_id: str,
    quote: str, *, relation: str = "supports",
) -> dict[str, Any]:
    """Attach an exact excerpt from a captured source to an individual claim."""
    if not isinstance(relation, str) or relation not in {"supports", "refutes", "context"}:
        raise WorkspaceError("Relasi bukti harus supports, refutes, atau context")
    reference_id = _text(reference_id, "ID Referensi", 64, required=True).lower()
    quote = _text(quote, "Kutipan bukti", 2_000, required=True)
    record = get_research_item(workspace_id, project_id, research_id)
    if reference_id not in record.get("reference_ids", []):
        raise WorkspaceError("Referensi tidak terhubung ke klaim Research ini")
    capture = next((item for item in record.get("captures", [])
                    if item.get("reference_id") == reference_id), None)
    if not capture or capture.get("capture_state") != "captured":
        raise WorkspaceError("Sumber belum berhasil ditangkap")
    if not _capture_integrity_valid(capture):
        raise WorkspaceError("Integritas teks sumber gagal; tangkap ulang sumber")
    source_text = capture["text"]
    offset = source_text.find(quote)
    if offset < 0:
        raise WorkspaceError("Kutipan harus cocok persis dengan teks sumber yang ditangkap")
    evidence = {
        "id": str(uuid.uuid4()),
        "reference_id": reference_id,
        "relation": relation,
        "quote": quote,
        "locator": {"type": "text_offset", "start": offset, "end": offset + len(quote)},
        "source_text_sha256": capture["text_sha256"],
        "created_at": _now(),
    }
    record.setdefault("evidence", []).append(evidence)
    record["human_review"] = None
    record["updated_at"] = _now()
    _write(_root(workspace_id, project_id, create=True), _path(workspace_id, project_id, research_id), record)
    return evidence


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / '.research-update.lock')
def review_research_evidence(
    workspace_id: str, project_id: str, research_id: str, *,
    reviewer: str, decision: str, notes: str = "",
) -> dict[str, Any]:
    """Pin a human decision to the exact current evidence revision."""
    reviewer = _text(reviewer, "Peninjau", 120, required=True)
    if not isinstance(decision, str) or decision not in {"accepted", "rejected", "needs_revision"}:
        raise WorkspaceError("Keputusan review tidak valid")
    record = get_research_item(workspace_id, project_id, research_id)
    if not record.get("evidence"):
        raise WorkspaceError("Belum ada kutipan bukti untuk ditinjau")
    if not _evidence_integrity_valid(record):
        raise WorkspaceError("Integritas sumber atau lokator bukti gagal; tangkap ulang sumber dan periksa kutipan")
    record["human_review"] = {
        "reviewer": reviewer,
        "decision": decision,
        "notes": _text(notes, "Catatan review", 2_000),
        "evidence_revision": _evidence_revision(record),
        "reviewed_at": _now(),
        "state": "current",
    }
    record["updated_at"] = _now()
    _write(_root(workspace_id, project_id, create=True), _path(workspace_id, project_id, research_id), record)
    return record["human_review"]


def summarize_claim_corroboration(record: dict[str, Any]) -> dict[str, Any]:
    """Summarize evidence by explicitly reviewed independence group, never URL count."""
    captures, assessments, evidence = (record.get('captures', []), record.get('source_assessments', []), record.get('evidence', []))
    if not all(isinstance(value, list) for value in (captures, assessments, evidence)):
        return {'state': 'unavailable', 'reason': 'malformed_research_records', 'independent_support_groups': [], 'independent_refute_groups': [], 'unclassified_evidence_count': 0, 'conflict': False}
    digests = {}
    for item in captures:
        if not isinstance(item, dict) or item.get('capture_state') != 'captured':
            continue
        digest = item.get('text_sha256')
        # Agent Context passes only metadata after validating the full capture digest.
        # Direct callers with source text must pass the full integrity check.
        if isinstance(item.get('text'), str):
            valid = _capture_integrity_valid(item)
        else:
            valid = isinstance(digest, str) and len(digest) == 64 and all(char in '0123456789abcdef' for char in digest)
        if valid:
            digests[item.get('reference_id')] = digest
    current = {item.get('reference_id'): item for item in assessments if isinstance(item, dict) and digests.get(item.get('reference_id')) == item.get('capture_text_sha256')}
    groups = {'supports': set(), 'refutes': set()}
    unclassified = 0
    for item in evidence:
        if not isinstance(item, dict) or item.get('relation') not in {'supports', 'refutes', 'context'}:
            unclassified += 1
            continue
        if item.get('relation') == 'context':
            continue
        ref_id = item.get('reference_id')
        assessment = current.get(ref_id)
        group = assessment.get('independence_group', '').strip() if isinstance(assessment, dict) and isinstance(assessment.get('independence_group'), str) else ''
        if not assessment or assessment.get('relationship') != 'independent' or not group or item.get('source_text_sha256') != digests.get(ref_id):
            unclassified += 1
            continue
        groups[item['relation']].add(group)
    support, refute = sorted(groups['supports']), sorted(groups['refutes'])
    return {'state': 'assessed' if support or refute else 'insufficient_independence_metadata',
            'independent_support_groups': support[:50], 'independent_refute_groups': refute[:50],
            'independent_support_group_count': len(support), 'independent_refute_group_count': len(refute),
            'unclassified_evidence_count': unclassified, 'conflict': bool(support and refute),
            'conflict_semantics': 'Opposing evidence exists across explicitly distinct independent groups; review flag, not truth verdict.',
            'counting_policy': 'Only current digest-valid evidence with relationship=independent and a non-empty reviewer-assigned group counts. Multiple references in one group count once.'}

def assess_fact_verification(record: dict[str, Any]) -> dict[str, Any]:
    """Assess whether research claims are independently verified by multiple sources.

    Builds on summarize_claim_corroboration and assess_source_independence.
    Does not establish factual truth; returns cross-source corroboration level:
      - not_verified: no independent support or insufficient evidence
      - partially_verified: some independent support but limited (1 group, or conflicts present)
      - independently_verified: multiple independent groups support, no independent refute conflict

    Always states limitations explicitly: this is corroboration, not truth.
    """
    if not isinstance(record, dict):
        return {
            'method': 'fact_verification_v1',
            'verification_level': 'not_verified',
            'reason': 'invalid_input',
            'corroboration': None,
            'source_independence': None,
            'limitations': ['Input harus berupa record Research yang valid.'],
        }

    captures = record.get('captures', [])
    assessments = record.get('source_assessments', [])
    evidence = record.get('evidence', [])
    if not all(isinstance(value, list) for value in (captures, assessments, evidence)):
        return {
            'method': 'fact_verification_v1',
            'verification_level': 'not_verified',
            'reason': 'malformed_research_records',
            'corroboration': None,
            'source_independence': None,
            'limitations': ['Data Research rusak atau tidak lengkap.'],
        }

    corroboration = summarize_claim_corroboration(record)
    independence = assess_source_independence(captures, assessments)

    support_count = corroboration.get('independent_support_group_count', 0)
    refute_count = corroboration.get('independent_refute_group_count', 0)
    unclassified = corroboration.get('unclassified_evidence_count', 0)
    conflict = corroboration.get('conflict', False)

    # Determine verification level
    if support_count == 0:
        level = 'not_verified'
    elif conflict and refute_count > 0:
        level = 'partially_verified'  # opposing evidence exists; not conclusive
    elif support_count >= 2 and refute_count == 0 and independence.get('independent', False):
        level = 'independently_verified'
    elif support_count == 1 and refute_count == 0:
        level = 'partially_verified'  # single source support, not independent confirmation
    else:
        level = 'partially_verified'

    return {
        'method': 'fact_verification_v1',
        'verification_level': level,
        'corroboration': {
            'state': corroboration.get('state'),
            'independent_support_groups': corroboration.get('independent_support_groups', []),
            'independent_refute_groups': corroboration.get('independent_refute_groups', []),
            'support_group_count': support_count,
            'refute_group_count': refute_count,
            'unclassified_evidence_count': unclassified,
            'conflict': conflict,
        },
        'source_independence': {
            'independent': independence.get('independent', False),
            'total_sources': independence.get('total_sources', 0),
            'independent_group_count': independence.get('independent_group_count', 0),
            'shared_groups': independence.get('shared_groups', []),
        },
        'limitations': [
            'Verifikasi fakta independen hanya mencerminkan korekasi antar sumber, bukan kebenaran absolut.',
            'Beberapa sumber independen yang mengakui klaim tidak menjamin klaim benar.',
            'Konflik antar sumber adalah tanda untuk ditinjau ulang, bukan veredikt.',
            'Hanya sumber dengan integritas tangkapan valid dan penilain manusia yang dihitung.',
        ],
    }


def get_research_review_state(record: dict[str, Any]) -> str:
    review = record.get("human_review")
    if not isinstance(review, dict):
        return "not_reviewed"
    if not _evidence_integrity_valid(record):
        return "stale"
    if review.get("evidence_revision") != _evidence_revision(record):
        return "stale"
    return "current"

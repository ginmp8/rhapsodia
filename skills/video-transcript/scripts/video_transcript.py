#!/usr/bin/env python3
"""Archive official video captions and import authorized transcript artifacts locally."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import html as html_lib
import json
import math
import os
import re
import sys
import tempfile
import time
import unicodedata
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

try:
    import fcntl
except ImportError:  # pragma: no cover - platform dependent
    fcntl = None

# Only POSIX fcntl.flock with O_NOFOLLOW is qualified for archive writes.
# Windows/msvcrt stays fail-closed; see references/cli.md for the gaps and CI gate.
LOCK_REQUIREMENTS = ("flock", "LOCK_EX", "LOCK_NB")

SCHEMA = 1
VIDEO = re.compile(r"[A-Za-z0-9_-]{11}")
LANGUAGE = re.compile(r"[A-Za-z0-9-]{1,35}")
REPO = re.compile(r"(?i)(?<![A-Za-z0-9_.@/-])(?:https?://)?github\.com/([A-Za-z0-9-]{1,39})/([A-Za-z0-9_.-]{1,100})")
DEFAULT_LANGUAGES = ("en", "en-US", "pt-BR", "pt")
MAX_SNIPPETS = 100_000
MAX_BYTES = 16 * 1024 * 1024
MAX_NODES = 50_000
MAX_DEPTH = 128
MAX_CHAPTERS = 1_000
TIMESTAMP_RE = re.compile(r"^(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?:[.,](\d{1,3}))?$")
TIMESTAMP_TEXT = r"(?:\d{1,2}:)?\d{1,2}:\d{2}(?:[.,]\d{1,3})?"
LEADING_TIMESTAMP = re.compile(r"^\s*(" + TIMESTAMP_TEXT + r")(?:\s+(.*))?$", re.S)
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
SKIP_TAGS = {"script", "style", "template", "noscript"}
PANEL_IDS = {"transcript", "transcript-panel", "transcript_panel"}
PANEL_TESTIDS = {"transcript", "transcript-panel"}
PANEL_CLASSES = {"transcript-panel", "transcript_panel"}
BODY_IDS = {"transcript-body", "cue-body", "segments-container", "transcript-segments", "transcript-cues", "segment-list"}
BODY_CLASSES = BODY_IDS | {"transcript-segment-list", "segment-container"}
BODY_TESTIDS = {"transcript-body", "cue-body", "transcript-segments"}
TEXT_IDS = {"segment-text", "cue-text", "transcript-text", "text"}
TEXT_CLASSES = TEXT_IDS
CHAPTER_CLASSES = {"chapter", "chapters", "transcript-chapter", "transcript-section"}
FORBIDDEN_CUE_TAGS = {"script", "style", "template", "noscript", "form", "button", "input", "textarea", "select",
                      "option", "label", "h1", "h2", "h3", "h4", "h5", "h6", "header", "footer", "nav",
                      "aside", "iframe", "object", "embed", "video", "audio", "img", "svg"}
CONTROL_ROLES = {"button", "textbox", "searchbox", "combobox", "link"}
ALLOWED_LABELS = {"transcript", "search", "search transcript", "close"}
VALID_COMPLETENESS = {"unknown", "partial", "complete"}


def default_store() -> Path:
    return Path(os.environ.get("VIDEO_TRANSCRIPT_STORE",
                str(Path.home() / ".local/share/video-transcript"))).expanduser()


def video_id_from(value: str) -> str:
    candidate = value.strip()
    if VIDEO.fullmatch(candidate):
        return candidate
    parsed = urlparse(candidate)
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port is not None:
        raise ValueError("Use an HTTPS YouTube URL or an 11-character video ID.")
    host = (parsed.hostname or "").lower()
    candidate = ""
    if host in ("www.youtube.com", "youtube.com", "m.youtube.com", "music.youtube.com"):
        if parsed.path == "/watch":
            values = parse_qs(parsed.query).get("v", [])
            candidate = values[0] if len(values) == 1 else ""
        elif parsed.path.startswith(("/shorts/", "/embed/", "/live/")):
            candidate = parsed.path.split("/")[2]
    elif host == "youtu.be":
        candidate = parsed.path.strip("/").split("/")[0]
    if not VIDEO.fullmatch(candidate):
        raise ValueError("Use a valid YouTube video URL or an 11-character video ID.")
    return candidate


def checked_language(value: str) -> str:
    if not isinstance(value, str) or not LANGUAGE.fullmatch(value):
        raise ValueError("Invalid caption language code.")
    return value


def checked_retrieved_at(value) -> str:
    if not isinstance(value, str):
        raise ValueError("Invalid retrieval timestamp.")
    text = value.strip()
    if not text or len(text) > 128 or ("T" not in text and " " not in text):
        raise ValueError("Invalid retrieval timestamp.")
    normalized = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError("Invalid retrieval timestamp.") from exc
    return text


def checked_source_url(value, video_id: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 2048:
        raise ValueError("Archive record has invalid provenance.")
    source = value.strip()
    try:
        declared_id = video_id_from(source)
    except ValueError as exc:
        raise ValueError("Archive record source is unrelated to its video identity.") from exc
    if declared_id != video_id:
        raise ValueError("Archive record source is unrelated to its video identity.")
    return source


def clock(seconds: float, srt: bool = False) -> str:
    millis = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(millis, 3600000)
    minutes, rem = divmod(rem, 60000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02}:{minutes:02}:{secs:02}{',' if srt else '.'}{ms:03}"


def emit(value: dict) -> None:
    print(json.dumps({"schemaVersion": SCHEMA, **value}, ensure_ascii=False))


def _normalize_barrier_text(value: str) -> str:
    text = value
    for _ in range(4):
        before = text
        text = html_lib.unescape(text)
        text = re.sub(r"\\u([0-9a-fA-F]{4})",
                      lambda match: chr(int(match.group(1), 16)), text)
        text = re.sub(r"\\U([0-9a-fA-F]{8})",
                      lambda match: chr(int(match.group(1), 16)), text)
        text = re.sub(r"\\x([0-9a-fA-F]{2})",
                      lambda match: chr(int(match.group(1), 16)), text)
        text = re.sub(r"\\([./:])", r"\1", text)
        text = unquote(text)
        if text == before:
            break
    text = re.sub(r"<[^>]*>", "", text)
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"\s+", "", text.casefold())


def _response_has_consent_barrier(response) -> bool:
    candidates = []
    try:
        text = getattr(response, "text", None)
    except Exception:
        text = None
    if isinstance(text, str):
        candidates.append(text)
    try:
        content = getattr(response, "content", None)
    except Exception:
        content = None
    if isinstance(content, (bytes, bytearray)):
        candidates.append(bytes(content).decode("utf-8", errors="ignore"))
    elif isinstance(content, str):
        candidates.append(content)
    try:
        url = getattr(response, "url", None)
    except Exception:
        url = None
    if isinstance(url, str):
        candidates.append(url)
    headers = getattr(response, "headers", None)
    if headers is not None and hasattr(headers, "get"):
        try:
            location = headers.get("location") or headers.get("Location")
        except Exception:
            location = None
        if isinstance(location, str):
            candidates.append(location)
    for value in candidates:
        normalized = _normalize_barrier_text(value)
        if ("consent.youtube.com" in normalized or
                "youtube.com/consent" in normalized):
            return True
    return False


def _reject_live_access_barrier(response) -> None:
    status = getattr(response, "status_code", None)
    if isinstance(status, int):
        if 300 <= status < 400:
            raise RuntimeError("Access restricted: redirect blocked; stopping without retry.")
        if status in {401, 403, 407, 429, 451}:
            raise RuntimeError(f"Access restricted (HTTP {status}); stopping without retry.")
    if getattr(response, "is_redirect", False):
        raise RuntimeError("Access restricted: redirect blocked; stopping without retry.")
    headers = getattr(response, "headers", None)
    if headers is not None and hasattr(headers, "get"):
        try:
            location = headers.get("location") or headers.get("Location")
        except Exception:
            location = None
        if location:
            raise RuntimeError("Access restricted: redirect blocked; stopping without retry.")
    if _response_has_consent_barrier(response):
        raise RuntimeError("Access restricted: consent barrier detected; stopping without retry.")


def _caption_http_session(requests_module):
    """Build the bounded caption HTTP session without cookie persistence or reuse."""
    class TimedSession(requests_module.Session):
        def _clear_cookies(self):
            jar = getattr(self, "cookies", None)
            clear = getattr(jar, "clear", None)
            if callable(clear):
                clear()

        @staticmethod
        def _has_cookie_header(headers):
            if not headers:
                return False
            try:
                return any(str(key).casefold() == "cookie" for key in headers)
            except TypeError:
                return False

        def _reject_cookie_material(self, kwargs=None, headers=None):
            if kwargs is not None and "cookies" in kwargs and kwargs.get("cookies") is not None:
                raise ValueError("Cookie material is not allowed in caption requests.")
            candidate = headers if headers is not None else (kwargs or {}).get("headers")
            if self._has_cookie_header(candidate):
                raise ValueError("Cookie material is not allowed in caption requests.")

        def prepare_request(self, request):
            self._reject_cookie_material(headers=getattr(request, "headers", None))
            if getattr(request, "cookies", None):
                raise ValueError("Cookie material is not allowed in caption requests.")
            self._clear_cookies()
            prepared = super().prepare_request(request)
            if self._has_cookie_header(getattr(prepared, "headers", None)):
                raise ValueError("Cookie material is not allowed in caption requests.")
            return prepared

        def send(self, request, **kwargs):
            self._reject_cookie_material(kwargs, getattr(request, "headers", None))
            self._clear_cookies()
            try:
                return super().send(request, **kwargs)
            finally:
                self._clear_cookies()

        def request(self, *args, **kwargs):
            self._reject_cookie_material(kwargs)
            kwargs.setdefault("timeout", (10, 30))
            kwargs["allow_redirects"] = False
            self._clear_cookies()
            try:
                response = super().request(*args, **kwargs)
                try:
                    _reject_live_access_barrier(response)
                except Exception:
                    close = getattr(response, "close", None)
                    if callable(close):
                        try:
                            close()
                        except Exception:
                            pass
                    raise
                return response
            finally:
                self._clear_cookies()

    return TimedSession()


def fetch_captions(video_id: str, languages: tuple[str, ...]):
    import requests
    from youtube_transcript_api import YouTubeTranscriptApi

    # No account cookies, proxy, or alternate endpoint is configured.
    with _caption_http_session(requests) as http:
        http.trust_env = False
        available = list(YouTubeTranscriptApi(http_client=http).list(video_id))
        if not available:
            raise ValueError("No captions are available for this video.")
        selected = next((t for language in languages for t in available
                         if t.language_code == language), available[0])
        return selected.fetch()


def read_record(path: Path) -> dict:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES * 2:
        raise ValueError("Archive record is unavailable or too large.")
    record = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(record, dict) or record.get("schemaVersion") != SCHEMA or not isinstance(record.get("snippets"), list):
        raise ValueError("Unsupported archive record version.")
    return record


def records(store: Path, video: str | None = None):
    root = store / video if video else store
    pattern = "*/captions.json" if video else "*/*/captions.json"
    for path in sorted(root.glob(pattern)):
        try:
            if path.parent.is_symlink() or path.parent.parent.is_symlink():
                continue
            record = read_record(path)
            if (VIDEO.fullmatch(record.get("videoId", "")) and
                    LANGUAGE.fullmatch(record.get("languageCode", "")) and
                    path.parent.name == record["languageCode"] and
                    path.parent.parent.name == record["videoId"]):
                yield path.parent, record
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            continue


def fetch_video_metadata(video_id: str) -> dict:
    """Fetch bounded public title metadata from the fixed YouTube oEmbed endpoint."""
    import requests

    with requests.Session() as http:
        http.trust_env = False
        with http.get("https://www.youtube.com/oembed",
                      params={"url": f"https://www.youtube.com/watch?v={video_id}", "format": "json"},
                      timeout=(5, 15), allow_redirects=False, stream=True) as response:
            response.raise_for_status()
            if response.status_code != 200:
                raise ValueError("Video title is unavailable.")
            data = bytearray()
            for chunk in response.iter_content(chunk_size=4096):
                data.extend(chunk)
                if len(data) > 65_536:
                    raise ValueError("Video metadata exceeds its size bound.")
            document = json.loads(data)
    title = document.get("title")
    if not isinstance(title, str) or not title.strip() or len(title) > 1000:
        raise ValueError("Provider did not return a valid video title.")
    author = document.get("author_name")
    return {"schemaVersion": SCHEMA, "videoId": video_id, "title": title.strip(),
            "author": author.strip()[:1000] if isinstance(author, str) else None,
            "source": "youtube-oembed", "retrievedAt": datetime.now(timezone.utc).isoformat()}


def title_alias(title: str, video_id: str) -> str:
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_title.lower()).strip("-")[:90].rstrip("-")
    return f"{slug or 'video'}--{video_id}"


def checked_metadata(value, video_id: str, *, strict_identity: bool = False) -> dict:
    if not isinstance(value, dict):
        raise ValueError("Invalid video metadata.")
    if "schemaVersion" in value:
        if value["schemaVersion"] != SCHEMA:
            raise ValueError("Unsupported video metadata version.")
    elif strict_identity:
        raise ValueError("Unsupported video metadata version.")
    if "videoId" in value:
        if value["videoId"] != video_id:
            raise ValueError("Video metadata identity does not match the caption record.")
    elif strict_identity:
        raise ValueError("Invalid video metadata identity.")
    title = value.get("title")
    if not isinstance(title, str) or not title.strip() or len(title) > 1000:
        raise ValueError("Invalid video metadata title.")
    author = value.get("author")
    if author is not None and not isinstance(author, str):
        raise ValueError("Invalid video metadata author.")
    source = value.get("source")
    if source is not None and (not isinstance(source, str) or len(source) > 2048):
        raise ValueError("Invalid video metadata source.")
    retrieved = value.get("retrievedAt")
    if retrieved is not None:
        retrieved = checked_retrieved_at(retrieved)
    result = dict(value)
    result["schemaVersion"] = SCHEMA
    result["videoId"] = video_id
    result["title"] = title.strip()
    result["author"] = author.strip()[:1000] if isinstance(author, str) else None
    if source is not None:
        result["source"] = source.strip()
    if retrieved is not None:
        result["retrievedAt"] = retrieved
    return result


def _metadata_conflicts(left: dict, right: dict) -> bool:
    if left.get("videoId") != right.get("videoId") or left.get("title") != right.get("title"):
        return True
    for key in ("author", "source", "retrievedAt"):
        lv, rv = left.get(key), right.get(key)
        if key == "author":
            lv = lv.strip() if isinstance(lv, str) and lv.strip() else None
            rv = rv.strip() if isinstance(rv, str) and rv.strip() else None
        if lv not in (None, "") and rv not in (None, "") and lv != rv:
            return True
    return False


def _resolve_metadata_sources(sources: list[dict]) -> dict | None:
    if not sources:
        return None
    result = dict(sources[0])
    for other in sources[1:]:
        if _metadata_conflicts(result, other):
            raise ValueError("Conflicting video metadata sources.")
        for key in ("author", "source", "retrievedAt"):
            if result.get(key) in (None, "") and other.get(key) not in (None, ""):
                result[key] = other[key]
    return result


def _read_metadata_file(path: Path, video_id: str) -> dict | None:
    if path.parent.is_symlink():
        raise ValueError("Video metadata directory cannot be a symbolic link.")
    if path.is_symlink():
        raise ValueError("Video metadata path cannot be a symbolic link.")
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_size > 65_536:
        raise ValueError("Video metadata is unavailable or too large.")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as exc:
        raise ValueError("Video metadata is malformed.") from exc
    if not isinstance(value, dict):
        raise ValueError("Video metadata is malformed.")
    return checked_metadata(value, video_id, strict_identity=True)


def read_metadata(video_directory: Path, video_id: str, language_directory: Path | None = None,
                  *, scan_languages: bool = True) -> dict | None:
    if video_directory.is_symlink():
        raise ValueError("Archive video directory cannot be a symbolic link.")
    if language_directory is not None and language_directory.is_symlink():
        raise ValueError("Archive language directory cannot be a symbolic link.")
    paths = [video_directory / "video.json"]
    if language_directory is not None and language_directory != video_directory:
        paths.append(language_directory / "video.json")
    elif scan_languages and video_directory.is_dir():
        try:
            entries = sorted(video_directory.iterdir())
        except OSError as exc:
            raise ValueError("Video metadata directory is unavailable.") from exc
        for entry in entries:
            if not entry.is_symlink() and entry.is_dir():
                paths.append(entry / "video.json")
    unique_paths = []
    seen = set()
    for path in paths:
        if path not in seen:
            seen.add(path)
            unique_paths.append(path)
    sources = []
    for path in unique_paths:
        metadata = _read_metadata_file(path, video_id)
        if metadata is not None:
            sources.append(metadata)
    return _resolve_metadata_sources(sources)


def _validate_title_alias(store: Path, title: str, video_id: str) -> Path | None:
    index = store / "by-title"
    if index.is_symlink():
        raise ValueError("Title index cannot be a symbolic link.")
    if not index.exists():
        return None
    if not index.is_dir():
        raise ValueError("Title index is not a directory.")
    alias = index / title_alias(title, video_id)
    target = Path("..") / video_id
    if alias.is_symlink():
        if Path(os.readlink(alias)) != target:
            raise ValueError("Existing title alias points to an unexpected directory.")
        return alias
    if alias.exists():
        raise ValueError("Title alias already exists and is not a managed link.")
    return None


def _ensure_title_alias(store: Path, title: str, video_id: str) -> Path:
    video_directory = store / video_id
    if video_directory.is_symlink() or not video_directory.is_dir():
        raise ValueError("Archive video directory cannot be a symbolic link.")
    index = store / "by-title"
    if index.is_symlink():
        raise ValueError("Title index cannot be a symbolic link.")
    if index.exists() and not index.is_dir():
        raise ValueError("Title index is not a directory.")
    index.mkdir(mode=0o770, exist_ok=True)
    alias = index / title_alias(title, video_id)
    target = Path("..") / video_id
    if alias.is_symlink():
        if Path(os.readlink(alias)) != target:
            raise ValueError("Existing title alias points to an unexpected directory.")
    elif alias.exists():
        raise ValueError("Title alias already exists and is not a managed link.")
    else:
        alias.symlink_to(target, target_is_directory=True)
    return alias


def _write_metadata_locked(store: Path, parent: Path, video_id: str, metadata: dict) -> None:
    """Internal metadata writer; callers must hold video_lock."""
    _require_lock_backend()
    if parent.is_symlink() or not parent.is_dir():
        raise ValueError("Archive video directory cannot be a symbolic link.")
    path = parent / "video.json"
    if path.is_symlink():
        raise ValueError("Metadata path cannot be a symbolic link.")
    if path.exists() and not path.is_file():
        raise ValueError("Metadata path is not a regular file.")
    _validate_title_alias(store, metadata["title"], video_id)
    temporary = parent / (".metadata-" + os.urandom(8).hex())
    try:
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o660)
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            json.dump(metadata, output, ensure_ascii=False, indent=2)
            output.write("\n")
        if path.is_symlink():
            raise ValueError("Metadata path cannot be a symbolic link.")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    _ensure_title_alias(store, metadata["title"], video_id)


def ensure_metadata(store: Path, video_id: str) -> dict | None:
    """Store one title per canonical video and create a non-copying title view."""
    with video_lock(store, video_id):
        parent = store / video_id
        if parent.is_symlink() or not parent.is_dir():
            return None
        metadata = read_metadata(parent, video_id, scan_languages=True)
        canonical = parent / "video.json"
        if metadata is None:
            metadata = fetch_video_metadata(video_id)
            metadata = checked_metadata(metadata, video_id, strict_identity=True)
            if not isinstance(metadata.get("retrievedAt"), str):
                metadata["retrievedAt"] = datetime.now(timezone.utc).isoformat()
            _write_metadata_locked(store, parent, video_id, metadata)
        elif not canonical.exists() and not canonical.is_symlink():
            if not isinstance(metadata.get("retrievedAt"), str):
                metadata["retrievedAt"] = datetime.now(timezone.utc).isoformat()
            _write_metadata_locked(store, parent, video_id, metadata)
        else:
            _ensure_title_alias(store, metadata["title"], video_id)
        return metadata


def store_metadata(store: Path, metadata: dict) -> dict | None:
    """Store explicitly supplied metadata without making any network call."""
    if not isinstance(metadata, dict):
        raise ValueError("Invalid video metadata.")
    video_id = metadata.get("videoId")
    if not isinstance(video_id, str) or not VIDEO.fullmatch(video_id):
        raise ValueError("Invalid video metadata identity.")
    candidate = dict(metadata)
    candidate["videoId"] = video_id
    candidate.setdefault("schemaVersion", SCHEMA)
    normalized = checked_metadata(candidate, video_id)
    if not isinstance(normalized.get("source"), str) or not normalized["source"].strip():
        normalized["source"] = "archive-import"
    else:
        normalized["source"] = normalized["source"].strip()
    if not isinstance(normalized.get("retrievedAt"), str) or not normalized["retrievedAt"].strip():
        normalized["retrievedAt"] = datetime.now(timezone.utc).isoformat()
    with video_lock(store, video_id):
        parent = store / video_id
        if parent.is_symlink() or not parent.is_dir():
            return None
        existing = read_metadata(parent, video_id, scan_languages=True)
        if existing is not None:
            _ensure_title_alias(store, existing["title"], video_id)
            return existing
        _write_metadata_locked(store, parent, video_id, normalized)
        return normalized


def summary(directory: Path, record: dict) -> dict:
    metadata = read_metadata(directory.parent, record["videoId"], directory)
    index_path = (_validate_title_alias(directory.parent.parent, metadata["title"], record["videoId"])
                  if metadata else None)
    result = {"videoId": record["videoId"], "source": record["source"],
              "title": metadata["title"] if metadata else None,
              "author": metadata.get("author") if metadata else None,
              "titleDirectory": str(index_path.absolute()) if index_path and index_path.is_symlink() else None,
              "language": record["language"], "languageCode": record["languageCode"],
              "isGenerated": record["isGenerated"], "retrievedAt": record["retrievedAt"],
              "complete": bool(record.get("complete", False)),
              "completeness": record.get("completeness", "unknown"),
              "snippetCount": len(record["snippets"]), "directory": str(directory.resolve()),
              "files": {ext: str((directory / name).resolve()) for ext, name in
                        (("markdown", "transcript.md"), ("srt", "transcript.srt"),
                         ("json", "captions.json"))}}
    if "provenance" in record:
        result["provenance"] = record["provenance"]
    if "chapters" in record:
        result["chapters"] = record["chapters"]
    return result


def _render_record(record: dict) -> tuple[str, str, str]:
    language = record["languageCode"]
    md = [f"# Video transcript: {record['videoId']}", "", f"Source: {record['source']}",
          f"Language: {record['language']} ({language})",
          f"Type: {'automatic captions' if record['isGenerated'] else 'manual captions'}",
          f"Completeness: {record.get('completeness', 'unknown')}", ""]
    srt = []
    for i, item in enumerate(record["snippets"], 1):
        start = item["start"]
        end = start + max(item["duration"], .2)
        md.append(f"[{clock(start)}] {' '.join(item['text'].split())}")
        srt.append(f"{i}\n{clock(start, True)} --> {clock(end, True)}\n{item['text']}\n")
    return "\n".join(md) + "\n", "\n".join(srt) + "\n", json.dumps(record, ensure_ascii=False, indent=2) + "\n"


def _record_content(record: dict) -> dict:
    provenance = record.get("provenance")
    if isinstance(provenance, dict):
        provenance = {key: value for key, value in provenance.items() if key != "importedAt"}
    return {
        "videoId": record.get("videoId"),
        "source": record.get("source"),
        "language": record.get("language"),
        "languageCode": record.get("languageCode"),
        "isGenerated": bool(record.get("isGenerated", False)),
        "complete": bool(record.get("complete", False)),
        "completeness": record.get("completeness", "unknown"),
        "snippets": record.get("snippets"),
        "chapters": record.get("chapters"),
        "provenance": provenance,
    }


def _cached_publish(target: Path, record: dict) -> tuple[str, Path, dict]:
    existing = read_record(target / "captions.json")
    if _record_content(existing) != _record_content(record):
        raise ValueError("Cached caption record has different content for this video and language.")
    return "cached", target, existing


def _publish_record(store: Path, record: dict) -> tuple[str, Path, dict]:
    """Internal atomic publisher; callers must hold video_lock."""
    _require_lock_backend()
    video_id = record["videoId"]
    language = record["languageCode"]
    parent = store / video_id
    if parent.is_symlink():
        raise ValueError("Archive video directory cannot be a symbolic link.")
    parent.mkdir(parents=True, exist_ok=True, mode=0o770)
    target = parent / language
    if target.is_symlink():
        raise ValueError("Archive language directory cannot be a symbolic link.")
    if target.exists():
        if not target.is_dir():
            raise ValueError("Archive caption path is not a directory.")
        return _cached_publish(target, record)
    markdown, srt, serialized = _render_record(record)
    if len(serialized.encode("utf-8")) > MAX_BYTES * 2:
        raise ValueError("Serialized caption response exceeds archive limits.")
    with tempfile.TemporaryDirectory(dir=parent, prefix=".pending-") as temp:
        staging = Path(temp) / language
        staging.mkdir(mode=0o770)
        (staging / "transcript.md").write_text(markdown, encoding="utf-8")
        (staging / "transcript.srt").write_text(srt, encoding="utf-8")
        (staging / "captions.json").write_text(serialized, encoding="utf-8")
        try:
            staging.rename(target)
        except OSError:
            if not target.is_dir():
                raise
            return _cached_publish(target, record)
    return "saved", target, read_record(target / "captions.json")


def _validated_snippets(items) -> list[dict]:
    snippets = []
    total = 0
    seen = set()
    previous = None
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Caption record contains an invalid segment.")
        text = item.get("text")
        start, duration = item.get("start"), item.get("duration")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Caption record contains an empty or malformed segment.")
        if (isinstance(start, bool) or isinstance(duration, bool) or
                not isinstance(start, (int, float)) or not isinstance(duration, (int, float))):
            raise ValueError("Caption response contains invalid timestamps.")
        start, duration = float(start), float(duration)
        if (not math.isfinite(start) or not math.isfinite(duration) or
                start < 0 or duration < 0 or start + duration > 7 * 86400):
            raise ValueError("Caption response contains invalid timestamps.")
        start_ms = int(round(start * 1000))
        if start_ms in seen:
            raise ValueError("Caption record contains a duplicate timestamp.")
        if previous is not None and start_ms <= previous:
            raise ValueError("Caption timestamps must be strictly increasing.")
        seen.add(start_ms)
        previous = start_ms
        total += len(text.encode("utf-8"))
        if total > MAX_BYTES or len(snippets) >= MAX_SNIPPETS:
            raise ValueError("Caption response exceeds archive limits.")
        snippets.append({"start": start, "duration": duration, "text": text})
    if not snippets:
        raise ValueError("Caption response contains no segments.")
    return snippets


def save_captions(store: Path, video_id: str, transcript) -> tuple[Path, dict]:
    """Internal caption writer; callers must hold video_lock for serialization."""
    _require_lock_backend()
    if transcript.video_id != video_id or not VIDEO.fullmatch(video_id):
        raise ValueError("Caption response video identity does not match the request.")
    language = checked_language(transcript.language_code)
    snippets = []
    total = 0
    seen = set()
    previous = None
    for item in transcript:
        text = item.text.strip()
        start, duration = float(item.start), float(item.duration)
        if (not math.isfinite(start) or not math.isfinite(duration) or
                start < 0 or duration < 0 or start + duration > 7 * 86400):
            raise ValueError("Caption response contains invalid timestamps.")
        start_ms = int(round(start * 1000))
        if start_ms in seen:
            raise ValueError("Caption response contains duplicate timestamps.")
        if previous is not None and start_ms <= previous:
            raise ValueError("Caption timestamps must be strictly increasing.")
        seen.add(start_ms)
        previous = start_ms
        total += len(text.encode("utf-8"))
        if total > MAX_BYTES or len(snippets) >= MAX_SNIPPETS:
            raise ValueError("Caption response exceeds archive limits.")
        snippets.append({"start": start, "duration": duration, "text": text})
    if not snippets:
        raise ValueError("Caption response contains no segments.")
    record = {"schemaVersion": SCHEMA, "videoId": video_id,
              "source": f"https://www.youtube.com/watch?v={video_id}",
              "language": str(transcript.language), "languageCode": language,
              "isGenerated": bool(transcript.is_generated), "retrievedAt":
              datetime.now(timezone.utc).isoformat(),
              "complete": False, "completeness": "unknown",
              "snippets": snippets}
    _, target, saved = _publish_record(store, record)
    return target, saved


def _lock_supported(fcntl_module, os_module) -> bool:
    return (fcntl_module is not None and
            all(hasattr(fcntl_module, name) for name in LOCK_REQUIREMENTS) and
            hasattr(os_module, "O_NOFOLLOW"))


def _require_lock_backend():
    if not _lock_supported(fcntl, os):
        raise RuntimeError(
            "Safe archive locking requires POSIX fcntl.flock with O_NOFOLLOW; "
            "writes fail closed on this platform (Windows/msvcrt is not qualified)."
        )
    return fcntl


@contextlib.contextmanager
def video_lock(store: Path, video_id: str):
    """Serialize same-video operations across locally authorized OS users."""
    lock = _require_lock_backend()
    directory = store / ".locks"
    if directory.is_symlink():
        raise ValueError("Archive lock directory cannot be a symbolic link.")
    directory.mkdir(parents=True, exist_ok=True, mode=0o770)
    path = directory / (video_id + ".lock")
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o660)
    try:
        deadline = time.monotonic() + 120
        while True:
            try:
                lock.flock(descriptor, lock.LOCK_EX | lock.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise TimeoutError("Another caption fetch is still in progress.")
                time.sleep(.1)
        yield
    finally:
        os.close(descriptor)


def fetch_archive(store: Path, video_id: str, preferences: tuple[str, ...],
                  explicit_languages: bool) -> tuple[str, Path, dict]:
    with video_lock(store, video_id):
        cached = list(records(store, video_id))
        selected = next((item for lang in preferences for item in cached
                         if item[1]["languageCode"] == lang), None)
        if not explicit_languages and selected is None and cached:
            selected = cached[0]
        if selected:
            return "cached", *selected
        directory, record = save_captions(store, video_id, fetch_captions(video_id, preferences))
        return "saved", directory, record


# --- Strict official visible transcript panel HTML parser (stdlib only) ---

class _Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag: str, attrs: dict | None = None, parent: "_Node | None" = None):
        self.tag = tag
        self.attrs = attrs or {}
        self.children = []
        self.parent = parent


class _TreeParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.root = _Node("#root")
        self.stack = [self.root]
        self.count = 1

    def _attrs(self, attrs) -> dict:
        out = {}
        for key, value in attrs:
            key = key.lower()
            if key in out:
                raise ValueError("Malformed transcript HTML attributes.")
            out[key] = "" if value is None else value
        return out

    def _add_node(self, tag: str, attrs: dict, push: bool) -> None:
        tag = tag.lower()
        parent = self.stack[-1]
        node = _Node(tag, attrs, parent)
        parent.children.append(node)
        self.count += 1
        if self.count > MAX_NODES or len(self.stack) + 1 > MAX_DEPTH:
            raise ValueError("Transcript HTML exceeds structural bounds.")
        if push and tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_starttag(self, tag, attrs):
        self._add_node(tag, self._attrs(attrs), True)

    def handle_startendtag(self, tag, attrs):
        self._add_node(tag, self._attrs(attrs), False)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in VOID_TAGS:
            return
        if len(self.stack) == 1 or self.stack[-1].tag != tag:
            raise ValueError("Malformed or truncated transcript HTML.")
        self.stack.pop()

    def _append_text(self, text: str) -> None:
        if not text:
            return
        if any(node.tag in SKIP_TAGS for node in self.stack):
            return
        self.stack[-1].children.append(text)

    def handle_data(self, data):
        self._append_text(data)

    def handle_entityref(self, name):
        self._append_text(html_lib.unescape("&" + name + ";"))

    def handle_charref(self, name):
        self._append_text(html_lib.unescape("&#" + name + ";"))

    def handle_comment(self, data):
        pass

    def handle_decl(self, data):
        pass

    def handle_pi(self, data):
        raise ValueError("Malformed transcript HTML.")

    def unknown_decl(self, data):
        raise ValueError("Malformed transcript HTML.")


def _parse_tree(source) -> _Node:
    if isinstance(source, bytes):
        try:
            source = source.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("Transcript HTML is not valid UTF-8.") from exc
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Transcript HTML is empty.")
    if "\x00" in source:
        raise ValueError("Transcript HTML contains invalid characters.")
    raw = source.encode("utf-8")
    if len(raw) > MAX_BYTES:
        raise ValueError("Transcript HTML exceeds its size bound.")
    stripped = source.rstrip()
    if (re.search(r"<[A-Za-z/!][^>]*$", stripped) or
            re.search(r"&(?:[A-Za-z][A-Za-z0-9]+|#[0-9]+|#[xX][0-9A-Fa-f]+)$", stripped) or
            stripped.rfind("<!--") > stripped.rfind("-->")):
        raise ValueError("Truncated transcript HTML.")
    parser = _TreeParser()
    try:
        parser.feed(source)
        parser.close()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Malformed transcript HTML.") from exc
    if len(parser.stack) != 1:
        raise ValueError("Truncated or malformed transcript HTML.")
    return parser.root


def _normalize(text: str) -> str:
    return " ".join(text.split())


def _all_text(node: _Node) -> str:
    parts = []

    def walk(current: _Node) -> None:
        for child in current.children:
            if isinstance(child, str):
                parts.append(child)
            elif child.tag == "br":
                parts.append(" ")
            elif child.tag not in SKIP_TAGS:
                walk(child)

    walk(node)
    return "".join(parts)


def _direct_text(node: _Node) -> str:
    return "".join(child for child in node.children if isinstance(child, str))


def _iter_elements(node: _Node):
    for child in node.children:
        if isinstance(child, _Node):
            yield child
            yield from _iter_elements(child)


def _inside(node: _Node, ancestor: _Node) -> bool:
    current = node
    while current is not None:
        if current is ancestor:
            return True
        current = current.parent
    return False


def _node_id(node: _Node) -> str:
    return (node.attrs.get("id") or "").strip().lower()


def _node_classes(node: _Node) -> set[str]:
    return set((node.attrs.get("class") or "").lower().split())


def _node_testid(node: _Node) -> str:
    return (node.attrs.get("data-testid") or "").strip().lower()


def _node_aria(node: _Node) -> str:
    return _normalize(node.attrs.get("aria-label") or "").casefold()


def _style_hides(style: str) -> bool:
    cleaned = re.sub(r"/\*.*?\*/", "", style, flags=re.S)
    if "/*" in cleaned:
        cleaned = cleaned.split("/*", 1)[0]
    for declaration in cleaned.split(";"):
        if ":" not in declaration:
            continue
        prop, value = declaration.split(":", 1)
        prop = prop.strip().casefold()
        value = value.strip().casefold()
        value = re.sub(r"!\s*important\s*$", "", value, flags=re.I).strip()
        if prop == "display" and value == "none":
            return True
        if prop == "visibility" and value in {"hidden", "collapse"}:
            return True
        if prop == "content-visibility" and value == "hidden":
            return True
        if prop == "opacity":
            try:
                if float(value.rstrip("%")) == 0:
                    return True
            except ValueError:
                pass
    return False


def _is_hidden(node: _Node) -> bool:
    if "hidden" in node.attrs or "inert" in node.attrs:
        return True
    if (node.attrs.get("aria-hidden") or "").strip().casefold() in {"true", "1", "yes"}:
        return True
    if _node_classes(node) & {"hidden", "is-hidden", "d-none", "display-none"}:
        return True
    return _style_hides(node.attrs.get("style") or "")


def _is_closed_details(node: _Node) -> bool:
    return node.tag == "details" and "open" not in node.attrs


def _hidden_context(node: _Node) -> bool:
    current = node
    while current is not None:
        if current.tag in SKIP_TAGS or _is_hidden(current) or _is_closed_details(current):
            return True
        current = current.parent
    return False


def _is_heading(node: _Node) -> bool:
    return node.tag in {"h1", "h2", "h3", "h4", "h5", "h6"} or (node.attrs.get("role") or "").strip().lower() == "heading"


def _is_header(node: _Node) -> bool:
    if node.tag == "header" or (node.attrs.get("role") or "").strip().lower() == "banner":
        return True
    if _node_id(node) in {"header", "transcript-header", "panel-header"}:
        return True
    return bool(_node_classes(node) & {"header", "transcript-header", "panel-header"})


def _is_control(node: _Node) -> bool:
    return (node.tag in {"button", "label", "select", "option", "a", "input", "textarea"} or
            (node.attrs.get("role") or "").strip().lower() in CONTROL_ROLES)


def _is_panel_marker(node: _Node) -> bool:
    return (node.tag == "ytd-transcript-renderer" or _node_id(node) in PANEL_IDS or
            "data-transcript-panel" in node.attrs or _node_testid(node) in PANEL_TESTIDS or
            _node_aria(node) == "transcript" or bool(_node_classes(node) & PANEL_CLASSES))


def _is_body_marker(node: _Node) -> bool:
    return (node.tag == "ytd-transcript-segment-list-renderer" or _node_id(node) in BODY_IDS or
            "data-transcript-body" in node.attrs or "data-cue-body" in node.attrs or
            _node_testid(node) in BODY_TESTIDS or bool(_node_classes(node) & BODY_CLASSES))


def _timestamp_marker(node: _Node) -> bool:
    if node.tag == "time":
        return True
    if _node_id(node) in {"timestamp", "time", "segment-timestamp"}:
        return True
    if _node_testid(node) in {"timestamp", "segment-timestamp"}:
        return True
    for token in _node_classes(node):
        if (token in {"timestamp", "time"} or token.endswith("-timestamp") or
                token.startswith("timestamp-") or token.endswith("-time") or token.startswith("time-")):
            return True
    return False


def _text_marker(node: _Node) -> bool:
    return (_node_id(node) in TEXT_IDS or _node_testid(node) in TEXT_IDS or
            bool(_node_classes(node) & TEXT_CLASSES))


def _is_chapter_container(node: _Node) -> bool:
    return "data-chapter" in node.attrs or bool(_node_classes(node) & CHAPTER_CLASSES)


def _is_standalone_chapter_heading(node: _Node) -> bool:
    if node.tag == "ytd-transcript-section-header-renderer":
        return True
    if "data-chapter-heading" in node.attrs:
        return True
    if _node_id(node) in {"chapter-heading", "transcript-chapter-heading", "transcript-section-header"}:
        return True
    return bool(_node_classes(node) & {"chapter-heading", "transcript-chapter-heading", "transcript-section-header"})


def _parse_timestamp_ms(value: str) -> int:
    if not isinstance(value, str):
        raise ValueError("Malformed cue timestamp.")
    match = TIMESTAMP_RE.fullmatch(value.strip())
    if not match:
        raise ValueError("Malformed cue timestamp.")
    hours, minutes, seconds, millis = match.groups()
    minute, second = int(minutes), int(seconds)
    if minute >= 60 or second >= 60:
        raise ValueError("Malformed cue timestamp.")
    if hours is not None:
        total = int(hours) * 3600000 + minute * 60000 + second * 1000
    else:
        total = minute * 60000 + second * 1000
    if millis:
        total += int((millis + "000")[:3])
    if total > 7 * 86400000:
        raise ValueError("Cue timestamp is outside the allowed range.")
    return total


def _text_excluding(node: _Node, excluded: set[int]) -> str:
    parts = []
    for child in node.children:
        if isinstance(child, str):
            parts.append(child)
        elif id(child) in excluded:
            continue
        elif child.tag == "br":
            parts.append(" ")
        else:
            parts.append(_text_excluding(child, excluded))
    return "".join(parts)


def _looks_like_cue(node: _Node) -> bool:
    if (not isinstance(node, _Node) or node.tag in FORBIDDEN_CUE_TAGS or
            _is_heading(node) or _timestamp_marker(node) or _is_chapter_container(node)):
        return False
    attrs = ("data-start", "data-timestamp", "data-time", "data-start-time")
    if any(key in node.attrs for key in attrs):
        return bool(_normalize(node.attrs.get("data-text") or _text_excluding(node, set())))
    timestamps = [element for element in _iter_elements(node) if _timestamp_marker(element)]
    if timestamps:
        excluded = {id(element) for element in timestamps}
        if any(_text_marker(element) for element in _iter_elements(node)):
            return True
        return bool(_normalize(_text_excluding(node, excluded)))
    match = LEADING_TIMESTAMP.match(_normalize(_all_text(node)))
    return bool(match and _normalize(match.group(2) or ""))


def _is_recommendations(node: _Node) -> bool:
    for element in [node] + list(_iter_elements(node)):
        labels = " ".join(element.attrs.get(key, "") for key in
                          ("id", "class", "aria-label", "data-testid", "data-section"))
        if "recommend" in labels.casefold():
            return True
        if _normalize(_all_text(element)).casefold().startswith("recommend"):
            return True
    return False


def _is_textbox(node: _Node) -> bool:
    if node.tag in {"textarea", "input"}:
        return True
    return (node.attrs.get("role") or "").strip().lower() in {"textbox", "searchbox"}


def _parse_cue(cue: _Node) -> tuple[int, str]:
    if (not isinstance(cue, _Node) or cue.tag in FORBIDDEN_CUE_TAGS or
            _is_heading(cue) or _is_control(cue)):
        raise ValueError("Malformed cue element.")
    for element in _iter_elements(cue):
        if element.tag in FORBIDDEN_CUE_TAGS or _is_heading(element) or _is_control(element):
            raise ValueError("Cue contains an unexpected control or heading.")
    timestamp_nodes = []

    def find_timestamps(node: _Node) -> None:
        for child in node.children:
            if isinstance(child, _Node):
                if _timestamp_marker(child):
                    timestamp_nodes.append(child)
                else:
                    find_timestamps(child)

    find_timestamps(cue)
    if len(timestamp_nodes) > 1:
        raise ValueError("Cue contains multiple timestamps.")
    attr_ms = None
    attr_raw = None
    for key in ("data-start", "data-timestamp", "data-time", "data-start-time"):
        if key in cue.attrs and (cue.attrs.get(key) or "").strip():
            value = cue.attrs[key].strip()
            parsed = _parse_timestamp_ms(value)
            if attr_ms is not None and parsed != attr_ms:
                raise ValueError("Cue contains conflicting timestamps.")
            attr_ms, attr_raw = parsed, value
    ts_ms = None
    ts_raw = None
    if timestamp_nodes:
        timestamp = timestamp_nodes[0]
        raw = _normalize(_all_text(timestamp))
        if not raw:
            raw = (timestamp.attrs.get("data-timestamp") or "").strip()
        if not raw:
            raise ValueError("Malformed or truncated cue timestamp.")
        ts_ms = _parse_timestamp_ms(raw)
        ts_raw = raw
        if attr_ms is not None and attr_ms != ts_ms:
            raise ValueError("Cue contains conflicting timestamps.")
    text_nodes = []

    def find_text(node: _Node) -> None:
        for child in node.children:
            if isinstance(child, _Node):
                if any(child is timestamp for timestamp in timestamp_nodes):
                    continue
                if _text_marker(child):
                    text_nodes.append(child)
                else:
                    find_text(child)

    find_text(cue)
    if len(text_nodes) > 1:
        raise ValueError("Cue contains multiple text fields.")
    if text_nodes:
        text_node = text_nodes[0]
        if any(_inside(timestamp, text_node) for timestamp in timestamp_nodes):
            raise ValueError("Cue timestamp is inside its text field.")
        excluded = {id(timestamp) for timestamp in timestamp_nodes} | {id(text_node)}

        def outside_nonempty(node: _Node) -> bool:
            for child in node.children:
                if isinstance(child, str):
                    if child.strip():
                        return True
                elif id(child) in excluded:
                    continue
                elif outside_nonempty(child):
                    return True
            return False

        if outside_nonempty(cue):
            raise ValueError("Cue contains orphan text outside its text field.")
        text = _normalize(_all_text(text_node))
    else:
        excluded = {id(timestamp) for timestamp in timestamp_nodes}
        text = _normalize(_text_excluding(cue, excluded))
        if not text:
            data_text = cue.attrs.get("data-text") or cue.attrs.get("data-segment-text")
            text = _normalize(data_text or "")
    if ts_ms is not None or attr_ms is not None:
        start_ms = ts_ms if ts_ms is not None else attr_ms
        match = LEADING_TIMESTAMP.match(text)
        if match:
            raise ValueError("Cue contains a duplicate or misplaced timestamp.")
    else:
        match = LEADING_TIMESTAMP.match(text)
        if not match:
            raise ValueError("Malformed cue: missing timestamp.")
        start_ms = _parse_timestamp_ms(match.group(1))
        text = _normalize(match.group(2) or "")
    if not text:
        raise ValueError("Cue text is missing or truncated.")
    if len(text.encode("utf-8")) > MAX_BYTES or any(ord(char) < 32 for char in text):
        raise ValueError("Cue text is malformed or exceeds bounds.")
    return start_ms, text


def _find_panel(root: _Node) -> _Node:
    explicit = [node for node in _iter_elements(root) if _is_panel_marker(node)]
    if len(explicit) > 1:
        raise ValueError("Expected exactly one Transcript panel.")
    if explicit:
        return explicit[0]
    headings = [node for node in _iter_elements(root)
                if _is_heading(node) and _normalize(_all_text(node)).casefold() == "transcript"]
    if len(headings) != 1:
        raise ValueError("Expected exactly one Transcript panel.")
    candidate = headings[0].parent
    while candidate is not None and candidate.tag != "#root":
        if any(_is_body_marker(node) for node in _iter_elements(candidate)):
            return candidate
        if any(_looks_like_cue(node) for node in _iter_elements(candidate)):
            return candidate
        candidate = candidate.parent
    raise ValueError("Expected exactly one Transcript panel.")


def _node_depth(node: _Node) -> int:
    depth = 0
    current = node
    while current.parent is not None:
        depth += 1
        current = current.parent
    return depth


def _find_body(panel: _Node) -> _Node:
    explicit = [node for node in _iter_elements(panel) if _is_body_marker(node)]
    if explicit:
        leaves = [node for node in explicit
                  if not any(other is not node and _inside(other, node) for other in explicit)]
        if len(leaves) != 1:
            raise ValueError("Expected exactly one bounded cue body.")
        body = leaves[0]
        if body is panel:
            raise ValueError("Cue body must be bounded inside the Transcript panel.")
        return body
    candidates = []
    for node in _iter_elements(panel):
        if node is panel or _is_header(node) or node.tag == "form" or _is_heading(node):
            continue
        elements = [child for child in node.children if isinstance(child, _Node)]
        if not elements:
            continue
        if any(isinstance(child, str) and child.strip() for child in node.children):
            continue
        if not all(_is_chapter_container(child) or _is_standalone_chapter_heading(child) or
                   _looks_like_cue(child) for child in elements):
            continue
        if not any(_looks_like_cue(child) or _is_chapter_container(child) or
                   _is_standalone_chapter_heading(child) for child in elements):
            continue
        candidates.append(node)
    if not candidates:
        raise ValueError("Expected exactly one bounded cue body.")
    minimum_depth = min(_node_depth(node) for node in candidates)
    outer = [node for node in candidates if _node_depth(node) == minimum_depth]
    if len(outer) != 1:
        raise ValueError("Expected exactly one bounded cue body.")
    body = outer[0]
    if body is panel:
        raise ValueError("Cue body must be bounded inside the Transcript panel.")
    return body


def _parse_body(body: _Node) -> tuple[list[dict], list[dict]]:
    parsed = []
    chapters = []
    seen = set()

    def add_cue(node: _Node, chapter_index: int | None = None) -> None:
        start_ms, text = _parse_cue(node)
        if start_ms in seen:
            raise ValueError("Duplicate cue timestamp.")
        if parsed and start_ms <= parsed[-1][0]:
            raise ValueError("Cue timestamps must be strictly increasing.")
        seen.add(start_ms)
        parsed.append((start_ms, text))
        if chapter_index is not None and chapters[chapter_index]["start"] is None:
            chapters[chapter_index]["start"] = start_ms / 1000.0

    active_chapter = None
    for child in body.children:
        if isinstance(child, str):
            if child.strip():
                raise ValueError("Orphan text in cue body.")
            continue
        if _is_standalone_chapter_heading(child) or (_is_heading(child) and _is_chapter_container(child)):
            index = len(chapters)
            if index >= MAX_CHAPTERS:
                raise ValueError("Transcript contains too many chapters.")
            title = _normalize(_all_text(child))
            if not title:
                title = _normalize(child.attrs.get("data-chapter") or child.attrs.get("data-title") or "")
            if not title or len(title) > 1000:
                raise ValueError("Chapter heading is malformed or truncated.")
            chapters.append({"title": title, "start": None})
            active_chapter = index
            continue
        if _is_chapter_container(child) and not _is_heading(child):
            index = len(chapters)
            if index >= MAX_CHAPTERS:
                raise ValueError("Transcript contains too many chapters.")
            chapters.append({"title": None, "start": None})
            title = None
            cue_count = 0
            for sub in child.children:
                if isinstance(sub, str):
                    if sub.strip():
                        raise ValueError("Orphan text in chapter.")
                    continue
                if (_is_heading(sub) or "data-chapter-title" in sub.attrs or
                        bool(_node_classes(sub) & {"chapter-title", "transcript-chapter-title"})):
                    if title is not None:
                        raise ValueError("Chapter contains multiple headings.")
                    title = _normalize(_all_text(sub))
                    if not title or len(title) > 1000:
                        raise ValueError("Chapter heading is malformed or truncated.")
                elif sub.tag in FORBIDDEN_CUE_TAGS or _is_heading(sub):
                    raise ValueError("Chapter contains an unexpected control or heading.")
                else:
                    add_cue(sub, index)
                    cue_count += 1
            fallback = _normalize(child.attrs.get("data-chapter") or child.attrs.get("data-title") or "")
            chapters[index]["title"] = title or fallback
            if cue_count == 0:
                raise ValueError("Chapter contains no cues.")
            active_chapter = None
        elif child.tag in FORBIDDEN_CUE_TAGS or _is_heading(child):
            raise ValueError("Cue body contains an unexpected control or heading.")
        else:
            add_cue(child, active_chapter)
    if not parsed:
        raise ValueError("Transcript panel contains no cues.")
    if any(chapter["start"] is None for chapter in chapters):
        raise ValueError("Chapter contains no cues.")
    snippets = []
    for index, (start_ms, text) in enumerate(parsed):
        next_ms = parsed[index + 1][0] if index + 1 < len(parsed) else start_ms
        snippets.append({"start": start_ms / 1000.0,
                         "duration": max(0.0, (next_ms - start_ms) / 1000.0),
                         "text": text})
    for chapter in chapters:
        chapter["start"] = chapter["start"] if chapter["start"] is not None else 0.0
    return snippets, chapters


def _validate_panel(panel: _Node, body: _Node) -> None:
    if not _inside(body, panel) or body is panel:
        raise ValueError("Cue body must be inside the Transcript panel.")
    nodes = [panel] + list(_iter_elements(panel))
    for node in nodes:
        if _hidden_context(node):
            raise ValueError("Hidden Transcript content is not allowed.")

    def recommendation_node(node: _Node) -> bool:
        labels = " ".join(node.attrs.get(key, "") for key in
                          ("id", "class", "aria-label", "data-testid", "data-section"))
        if "recommend" in labels.casefold():
            return True
        return _normalize(_all_text(node)).casefold().startswith("recommend")

    if any(recommendation_node(node) for node in nodes
           if node is not body and not _inside(node, body)):
        raise ValueError("Unrelated Recommendations content is not allowed in the Transcript panel.")
    for parent, own in ((panel.parent, panel), (body.parent, body)):
        if parent is None:
            continue
        for sibling in parent.children:
            if isinstance(sibling, _Node) and sibling is not own and sibling is not panel and sibling is not body:
                if _is_recommendations(sibling):
                    raise ValueError("Unrelated Recommendations sibling is not allowed.")
    for sibling in body.parent.children:
        if sibling is body:
            continue
        if isinstance(sibling, str):
            if sibling.strip():
                raise ValueError("Orphan text beside the cue body.")
            continue
        if _is_header(sibling) or sibling.tag == "form" or _is_heading(sibling):
            continue
        raise ValueError("Cue body has an unexpected sibling.")
    ancestor = body.parent
    while ancestor is not None and ancestor is not panel:
        if (_is_header(ancestor) or ancestor.tag == "form" or
                _is_heading(ancestor) or _is_control(ancestor)):
            raise ValueError("Cue body contains an unexpected control.")
        ancestor = ancestor.parent
    forms = [node for node in nodes if node.tag == "form"]
    headers = [node for node in nodes if _is_header(node)]
    textboxes = [node for node in nodes if _is_textbox(node)]
    controls = [node for node in nodes if _is_control(node)]
    if any(_inside(node, body) for node in forms + headers + textboxes + controls):
        raise ValueError("Cue body contains an unexpected control.")
    for node in nodes:
        if node.tag == "input":
            kind = (node.attrs.get("type") or "text").strip().lower()
            if kind == "password":
                raise ValueError("Password fields are not allowed in the Transcript panel.")
            if kind not in {"text", "search", "url", "tel", "email"}:
                raise ValueError("Unexpected input control in the Transcript panel.")
    outside_nodes = [node for node in nodes if node is not body and not _inside(node, body)]
    headings = [node for node in outside_nodes if _is_heading(node)]
    if len(forms) != 1:
        raise ValueError("Transcript panel must contain exactly one form.")
    if len(headers) > 1:
        raise ValueError("Transcript panel must contain at most one header.")
    if len(headings) != 1:
        raise ValueError("Transcript panel must contain exactly one Transcript heading.")
    form = forms[0]
    header = headers[0] if headers else None
    heading = headings[0]
    if _normalize(_all_text(heading)).casefold() != "transcript":
        raise ValueError("Transcript panel heading must be exactly Transcript.")
    if any(_inside(control, heading) for control in controls):
        raise ValueError("Transcript heading cannot contain controls.")
    if header is not None:
        if header.parent is not panel:
            raise ValueError("Transcript header must be an immediate child of the panel.")
        if not _inside(heading, header):
            raise ValueError("Transcript header must contain the Transcript heading.")
        if form.parent is not header:
            raise ValueError("Nested Transcript header requires one immediate form with a textbox.")
        for control in controls:
            if not _inside(control, header):
                raise ValueError("Orphan control outside the Transcript header.")
    else:
        if heading.parent is not panel:
            raise ValueError("Transcript heading must be an immediate child of the panel.")
        if form.parent is not panel:
            raise ValueError("Transcript form must be an immediate child of the panel.")
        for control in controls:
            if not _inside(control, form):
                raise ValueError("Orphan control outside the Transcript form.")
    if len(textboxes) != 1:
        raise ValueError("Standalone or extra textbox is not allowed.")
    if not _inside(textboxes[0], form):
        raise ValueError("Standalone textbox is not allowed.")
    for control in controls:
        role = (control.attrs.get("role") or "").strip().lower()
        if control.tag in {"input", "textarea"} or role in {"textbox", "searchbox"}:
            continue
        text_value = _normalize(_all_text(control)).casefold()
        aria = _normalize(control.attrs.get("aria-label") or "").casefold()
        title_value = _normalize(control.attrs.get("title") or "").casefold()
        accessible = text_value or aria or title_value
        if text_value and text_value not in ALLOWED_LABELS:
            raise ValueError("Orphan text under a control is not allowed.")
        if accessible and accessible not in ALLOWED_LABELS:
            raise ValueError("Orphan or unnamed control is not allowed.")
        if control.tag == "button" or role == "button":
            if not accessible or accessible not in ALLOWED_LABELS:
                raise ValueError("Orphan or unnamed button is not allowed.")
            if not _inside(control, form):
                if not (header is not None and _inside(control, header) and accessible == "close"):
                    raise ValueError("Orphan button outside the Transcript form is not allowed.")
        elif not _inside(control, form):
            raise ValueError("Orphan control outside the Transcript form is not allowed.")
    for node in nodes:
        if node is body or _inside(node, body):
            continue
        direct = _normalize(_direct_text(node))
        if not direct:
            continue
        current = node
        owner_kind = None
        owner = None
        while current is not None and current is not panel:
            if _is_heading(current):
                owner_kind, owner = "heading", current
                break
            if _is_control(current):
                owner_kind, owner = "control", current
                break
            current = current.parent
        if owner_kind == "heading":
            if owner is not heading or _normalize(_all_text(heading)).casefold() != "transcript":
                raise ValueError("Orphan text under a heading is not allowed.")
        elif owner_kind == "control":
            full = _normalize(_all_text(owner)).casefold()
            if full and full not in ALLOWED_LABELS:
                raise ValueError("Orphan text under a control is not allowed.")
        else:
            raise ValueError("Orphan text outside the cue body is not allowed.")


def parse_transcript_panel(source) -> dict:
    """Parse one strictly bounded official visible Transcript panel from local HTML."""
    root = _parse_tree(source)
    panel = _find_panel(root)
    body = _find_body(panel)
    _validate_panel(panel, body)
    snippets, chapters = _parse_body(body)
    metadata = {}
    video_id = (panel.attrs.get("data-video-id") or "").strip()
    if video_id:
        if not VIDEO.fullmatch(video_id):
            raise ValueError("Malformed declared video ID in Transcript panel.")
        metadata["videoId"] = video_id
    language_code = (panel.attrs.get("data-language-code") or "").strip()
    if language_code:
        if not LANGUAGE.fullmatch(language_code):
            raise ValueError("Malformed declared language code in Transcript panel.")
        metadata["languageCode"] = language_code
    for attr, key, limit in (("data-language", "language", 100), ("data-title", "title", 1000),
                             ("data-author", "author", 1000)):
        value = _normalize(panel.attrs.get(attr) or "")
        if value:
            if len(value) > limit:
                raise ValueError("Transcript panel metadata is malformed or exceeds bounds.")
            metadata[key] = value
    retrieved_at = _normalize(panel.attrs.get("data-retrieved-at") or "")
    if retrieved_at:
        metadata["retrievedAt"] = checked_retrieved_at(retrieved_at)
    generated = (panel.attrs.get("data-generated") or "").strip().lower()
    if generated in {"true", "1", "yes"}:
        metadata["isGenerated"] = True
    elif generated in {"false", "0", "no"}:
        metadata["isGenerated"] = False
    elif generated:
        raise ValueError("Malformed declared caption type in Transcript panel.")
    result = {"snippets": snippets, "chapters": chapters,
              "complete": False, "completeness": "unknown", "metadata": metadata}
    result.update(metadata)
    return result


parse_transcript_html = parse_transcript_panel
parse_panel = parse_transcript_panel


def _panel_source(source) -> tuple[str, bytes]:
    if isinstance(source, bytes):
        try:
            html_text = source.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("Transcript HTML is not valid UTF-8.") from exc
        return html_text, source
    if not isinstance(source, str):
        raise ValueError("Transcript HTML must be text or UTF-8 bytes.")
    return source, source.encode("utf-8")


def import_panel(store: Path, video_id: str, source, *, language_code: str | None = None,
                 language: str | None = None, is_generated: bool | None = None,
                 title: str | None = None, author: str | None = None,
                 retrieved_at: str | None = None) -> tuple[str, Path, dict]:
    video_id = video_id_from(video_id)
    html_text, raw = _panel_source(source)
    parsed = parse_transcript_panel(html_text)
    metadata = parsed["metadata"]
    declared_video = metadata.get("videoId")
    if declared_video is not None and declared_video != video_id:
        raise ValueError("Declared video ID conflicts with the requested video ID.")
    declared_code = metadata.get("languageCode")
    if language_code is not None:
        explicit_code = checked_language(language_code)
        if declared_code is not None and declared_code != explicit_code:
            raise ValueError("Declared language code conflicts with the requested language code.")
        code = explicit_code
    elif declared_code is not None:
        code = declared_code
    else:
        code = "en"
    declared_language = metadata.get("language")
    if language is not None:
        if not isinstance(language, str) or not language.strip() or len(language) > 100:
            raise ValueError("Invalid caption language name.")
        language_name = language.strip()
        if (declared_language is not None and
                _normalize(declared_language).casefold() != _normalize(language_name).casefold()):
            raise ValueError("Declared language name conflicts with the requested language name.")
    elif declared_language is not None:
        language_name = declared_language.strip()
    else:
        language_name = code
    declared_generated = metadata.get("isGenerated")
    if is_generated is not None:
        if not isinstance(is_generated, bool):
            raise ValueError("Invalid caption type.")
        if declared_generated is not None and declared_generated != is_generated:
            raise ValueError("Declared caption type conflicts with the requested caption type.")
        generated = is_generated
    elif declared_generated is not None:
        generated = declared_generated
    else:
        generated = False
    declared_retrieved = metadata.get("retrievedAt")
    if retrieved_at is not None:
        explicit_retrieved = checked_retrieved_at(retrieved_at)
        if declared_retrieved is not None and declared_retrieved != explicit_retrieved:
            raise ValueError("Declared retrieval timestamp conflicts with the requested retrieval timestamp.")
        retrieved = explicit_retrieved
    elif declared_retrieved is not None:
        retrieved = declared_retrieved
    else:
        retrieved = datetime.now(timezone.utc).isoformat()
    declared_title = metadata.get("title")
    if title is not None:
        if not isinstance(title, str) or not title.strip() or len(title) > 1000:
            raise ValueError("Invalid video title metadata.")
        meta_title = title.strip()
        if declared_title is not None and _normalize(declared_title) != _normalize(meta_title):
            raise ValueError("Declared video title conflicts with the requested title.")
    elif declared_title is not None:
        meta_title = declared_title.strip()
    else:
        meta_title = None
    declared_author = metadata.get("author")
    if author is not None:
        if not isinstance(author, str):
            raise ValueError("Invalid video author metadata.")
        meta_author = author.strip()[:1000]
        if declared_author is not None and _normalize(declared_author) != _normalize(meta_author):
            raise ValueError("Declared video author conflicts with the requested author.")
    elif declared_author is not None:
        meta_author = declared_author.strip()
    else:
        meta_author = None
    source_url = f"https://www.youtube.com/watch?v={video_id}"
    provenance = {"kind": "official-transcript-panel-html", "source": source_url,
                  "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
                  "importedAt": datetime.now(timezone.utc).isoformat()}
    record = {"schemaVersion": SCHEMA, "videoId": video_id, "source": source_url,
              "language": language_name, "languageCode": code,
              "isGenerated": generated, "retrievedAt": retrieved,
              "complete": False, "completeness": "unknown",
              "provenance": provenance, "snippets": parsed["snippets"]}
    if parsed["chapters"]:
        record["chapters"] = parsed["chapters"]
    if meta_title:
        _validate_title_alias(store, meta_title, video_id)
    with video_lock(store, video_id):
        status, directory, saved = _publish_record(store, record)
    if meta_title:
        store_metadata(store, {"videoId": video_id, "title": meta_title,
                               "author": meta_author, "source": "official-transcript-panel-html",
                               "retrievedAt": retrieved})
    return status, directory, saved


import_transcript_panel = import_panel
import_html = import_panel


def _normalize_imported_record(source: dict) -> dict:
    if not isinstance(source, dict):
        raise ValueError("Archive import must be a caption record object.")
    if source.get("schemaVersion") != SCHEMA:
        raise ValueError("Unsupported archive record version.")
    video_id = source.get("videoId")
    if not isinstance(video_id, str) or not VIDEO.fullmatch(video_id):
        raise ValueError("Archive record has an invalid video identity.")
    code = checked_language(source.get("languageCode"))
    language = source.get("language", code)
    if not isinstance(language, str) or not language.strip() or len(language) > 100:
        raise ValueError("Archive record has an invalid language name.")
    generated = source.get("isGenerated", False)
    if not isinstance(generated, bool):
        raise ValueError("Archive record has an invalid caption type.")
    source_url = checked_source_url(source.get("source", f"https://www.youtube.com/watch?v={video_id}"), video_id)
    retrieved = source.get("retrievedAt")
    if retrieved is None and isinstance(source.get("metadata"), dict):
        retrieved = source["metadata"].get("retrievedAt")
    retrieved = checked_retrieved_at(retrieved)
    snippets = _validated_snippets(source.get("snippets"))
    record = {"schemaVersion": SCHEMA, "videoId": video_id, "source": source_url,
              "language": language.strip(), "languageCode": code,
              "isGenerated": generated, "retrievedAt": retrieved, "snippets": snippets}
    base_keys = set(record) | {"snippets", "videoId", "languageCode", "language", "isGenerated", "source", "retrievedAt", "schemaVersion"}
    for key, value in source.items():
        if key not in base_keys:
            record[key] = value
    declared_complete = None
    for key in ("complete", "isComplete"):
        if key in source:
            value = source[key]
            if not isinstance(value, bool):
                raise ValueError("Archive completeness flag must be boolean.")
            if declared_complete is not None and value != declared_complete:
                raise ValueError("Archive completeness flags contradict each other.")
            declared_complete = value
    completeness_declared = None
    if "completeness" in source:
        value = source["completeness"]
        if not isinstance(value, str) or not value.strip() or len(value) > 64:
            raise ValueError("Archive completeness declaration is invalid.")
        completeness_declared = value.strip().casefold()
        if completeness_declared not in VALID_COMPLETENESS:
            raise ValueError("Archive completeness declaration is invalid.")
    if declared_complete is not None and completeness_declared is not None:
        if (completeness_declared == "complete" and not declared_complete) or (
                declared_complete and completeness_declared != "complete"):
            raise ValueError("Archive completeness declarations contradict each other.")
    if declared_complete is None:
        complete = completeness_declared == "complete" if completeness_declared is not None else False
    else:
        complete = declared_complete
    if completeness_declared is None:
        completeness = "complete" if complete else "unknown"
    else:
        completeness = completeness_declared
    record["complete"] = complete
    record["completeness"] = completeness
    if "metadata" in record:
        embedded = record["metadata"]
        if not isinstance(embedded, dict):
            raise ValueError("Archive record has invalid embedded metadata.")
        if "videoId" in embedded and embedded["videoId"] != video_id:
            raise ValueError("Archive metadata video identity conflicts with the caption record.")
        if "schemaVersion" in embedded and embedded["schemaVersion"] != SCHEMA:
            raise ValueError("Unsupported archived metadata version.")
        if embedded.get("retrievedAt") is not None:
            checked_retrieved_at(embedded["retrievedAt"])
    if "title" in record and (not isinstance(record["title"], str) or not record["title"].strip() or len(record["title"]) > 1000):
        raise ValueError("Archive record has invalid title metadata.")
    if "author" in record and record["author"] is not None and not isinstance(record["author"], str):
        raise ValueError("Archive record has invalid author metadata.")
    if "chapters" in record:
        if not isinstance(record["chapters"], list) or len(record["chapters"]) > MAX_CHAPTERS:
            raise ValueError("Archive record has invalid chapter metadata.")
    try:
        serialized = json.dumps(record, ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("Archive record contains non-JSON metadata.") from exc
    if len(serialized.encode("utf-8")) > MAX_BYTES * 2:
        raise ValueError("Archive record exceeds its size bound.")
    return record


def _metadata_for_record(record: dict, metadata: dict | None = None) -> dict | None:
    video_id = record["videoId"]
    candidates = []
    if metadata is not None:
        candidates.append(checked_metadata(metadata, video_id))
    embedded = record.get("metadata")
    if isinstance(embedded, dict) and embedded.get("title") is not None:
        candidate = dict(embedded)
        candidate.setdefault("schemaVersion", SCHEMA)
        candidate.setdefault("videoId", video_id)
        candidates.append(checked_metadata(candidate, video_id))
    if record.get("title") is not None:
        candidate = {
            "schemaVersion": SCHEMA,
            "videoId": video_id,
            "title": record["title"],
            "author": record.get("author"),
            "source": record.get("source"),
            "retrievedAt": record.get("retrievedAt"),
        }
        candidates.append(checked_metadata(candidate, video_id))
    if not candidates:
        return None
    titles = {candidate["title"] for candidate in candidates}
    if len(titles) > 1:
        raise ValueError("Conflicting video title metadata.")
    authors = set()
    for candidate in candidates:
        author = candidate.get("author")
        if isinstance(author, str) and author.strip():
            authors.add(author.strip())
    if len(authors) > 1:
        raise ValueError("Conflicting video author metadata.")
    title = next(iter(titles))
    author = next(iter(authors)) if authors else None
    source = None
    retrieved = None
    for candidate in candidates:
        if source is None:
            value = candidate.get("source")
            if isinstance(value, str) and value.strip():
                source = value.strip()
        if retrieved is None:
            value = candidate.get("retrievedAt")
            if isinstance(value, str) and value.strip():
                retrieved = value
    if source is None:
        source = record.get("source")
    if retrieved is None:
        retrieved = record.get("retrievedAt")
    retrieved = checked_retrieved_at(retrieved)
    return {"schemaVersion": SCHEMA, "videoId": video_id, "title": title,
            "author": author, "source": source, "retrievedAt": retrieved}


def import_archive(store: Path, source, *, metadata: dict | None = None) -> tuple[str, Path, dict]:
    source_path = None
    if isinstance(source, dict):
        raw = source
    else:
        source_path = Path(source)
        if source_path.is_symlink() or not source_path.is_file() or source_path.stat().st_size > MAX_BYTES * 2:
            raise ValueError("Archive import file is unavailable or too large.")
        if source_path.parent.is_symlink():
            raise ValueError("Archive import directory cannot be a symbolic link.")
        try:
            raw = json.loads(source_path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Archive import source is not valid JSON.") from exc
    record = _normalize_imported_record(raw)
    disk_metadata = None
    if source_path is not None:
        candidates = []
        if source_path.parent.parent.name == record["videoId"]:
            value = _read_metadata_file(source_path.parent.parent / "video.json", record["videoId"])
            if value is not None:
                candidates.append(value)
        value = _read_metadata_file(source_path.parent / "video.json", record["videoId"])
        if value is not None:
            candidates.append(value)
        disk_metadata = _resolve_metadata_sources(candidates)
    if metadata is not None and disk_metadata is not None:
        if _metadata_conflicts(checked_metadata(metadata, record["videoId"]), disk_metadata):
            raise ValueError("Explicit video metadata conflicts with archive metadata files.")
    meta = _metadata_for_record(record, metadata if metadata is not None else disk_metadata)
    if meta is not None:
        _validate_title_alias(store, meta["title"], record["videoId"])
    with video_lock(store, record["videoId"]):
        parent = store / record["videoId"]
        if parent.is_symlink():
            raise ValueError("Archive video directory cannot be a symbolic link.")
        if meta is not None and parent.is_dir():
            existing_metadata = read_metadata(parent, record["videoId"], scan_languages=True)
            if existing_metadata is not None:
                for key in ("videoId", "title", "author"):
                    left, right = existing_metadata.get(key), meta.get(key)
                    if key == "author":
                        left = left.strip() if isinstance(left, str) and left.strip() else None
                        right = right.strip() if isinstance(right, str) and right.strip() else None
                    if left is not None and right is not None and left != right:
                        raise ValueError("Imported video metadata conflicts with archived metadata.")
        status, directory, saved = _publish_record(store, record)
    if meta is not None:
        store_metadata(store, meta)
    return status, directory, saved


def extract_refs(record: dict) -> list[dict]:
    refs = {}
    for snippet in record["snippets"]:
        for match in REPO.finditer(snippet["text"]):
            owner, repo = match.groups()
            repo = repo.rstrip(".")
            if repo.endswith(".git"):
                repo = repo[:-4]
            if not repo or repo in (".", ".."):
                continue
            key = f"{owner}/{repo}".lower()
            if key not in refs:
                refs[key] = {"repository": f"{owner}/{repo}",
                             "url": f"https://github.com/{owner}/{repo}",
                             "timestamp": clock(snippet["start"]), "verified": False}
    return list(refs.values())


def _read_import_source(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES * 2:
        raise ValueError("Import source is unavailable or too large.")
    return path.read_bytes()


def _import_command(args, store: Path) -> dict:
    path = args.source.expanduser()
    if path.is_dir() and not path.is_symlink():
        if (path / "captions.json").is_file():
            path = path / "captions.json"
        else:
            paths = sorted(set(path.glob("*/captions.json")) | set(path.glob("*/*/captions.json")))
            if not paths or len(paths) > MAX_SNIPPETS:
                raise ValueError("No importable archive records were found.")
            imported = []
            for item in paths:
                status, directory, record = import_archive(store, item)
                entry = {"status": status, **summary(directory, record)}
                imported.append(entry)
            return {"imported": imported}
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES * 2:
        raise ValueError("Import source is unavailable or too large.")
    suffix = path.suffix.lower()
    if suffix in {".html", ".htm"}:
        raw = _read_import_source(path)
        try:
            html_text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("Transcript HTML is not valid UTF-8.") from exc
        parsed = parse_transcript_panel(html_text)
        video_id = args.video or parsed["metadata"].get("videoId")
        if not video_id:
            raise ValueError("Specify --video for a transcript panel without a valid video id.")
        video_id = video_id_from(video_id)
        status, directory, record = import_panel(
            store, video_id, html_text,
            language_code=args.language_code, language=args.language,
            is_generated=True if args.generated else None,
            title=args.title, author=args.author, retrieved_at=args.retrieved_at)
    else:
        raw = _read_import_source(path)
        try:
            document = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Archive import source is not valid JSON.") from exc
        if args.video and isinstance(document, dict) and document.get("videoId") != video_id_from(args.video):
            raise ValueError("Imported archive does not match the requested video.")
        status, directory, record = import_archive(store, path)
        if args.video and video_id_from(args.video) != record["videoId"]:
            raise ValueError("Imported archive does not match the requested video.")
    return {"status": status, **summary(directory, record)}


def _is_access_restriction(exc: Exception) -> bool:
    markers = ("401", "403", "407", "429", "451", "captcha", "forbidden", "unauthorized",
               "access denied", "restricted", "restriction", "paywall", "sign in", "sign-in",
               "login", "log in", "geoblock", "geo-restrict", "geo restrict", "region",
               "blocked", "permission", "not authorized", "consent",
               "unavailable for legal reasons", "legal reasons")
    seen = set()
    current = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        haystack = (type(current).__name__ + " " + str(current)).casefold()
        if any(marker in haystack for marker in markers):
            return True
        response = getattr(current, "response", None)
        status = getattr(response, "status_code", None)
        if isinstance(status, int) and status in {401, 403, 407, 429, 451}:
            return True
        current = getattr(current, "__cause__", None) or getattr(current, "__context__", None)
    return False


def main(argv=None) -> int:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=default_store(), help="Local archive directory")
    sub = parser.add_subparsers(dest="command", required=True)
    fetch = sub.add_parser("fetch", help="Fetch existing official captions and reuse a matching local archive")
    fetch.add_argument("video", help="YouTube URL or video ID")
    fetch.add_argument("--language", action="append", help="Preferred language code, repeat in priority order")
    imp = sub.add_parser("import", aliases=["import-panel", "import-html", "import-archive"],
                         help="Import a local official Transcript panel HTML or archive JSON record")
    imp.add_argument("source", type=Path)
    imp.add_argument("--video", help="YouTube URL or video ID when not present in the source")
    imp.add_argument("--language-code")
    imp.add_argument("--language")
    imp.add_argument("--generated", action="store_true", help="Mark imported panel captions as automatic")
    imp.add_argument("--title")
    imp.add_argument("--author")
    imp.add_argument("--retrieved-at")
    listing = sub.add_parser("list", help="List archived captions without reading media")
    listing.add_argument("--limit", type=int, default=100)
    for name in ("show", "refs", "metadata"):
        command = sub.add_parser(name)
        command.add_argument("video")
    search = sub.add_parser("search", help="Search archived caption text")
    search.add_argument("query")
    search.add_argument("--video")
    search.add_argument("--title", action="store_true", help="Search title and channel instead of caption text")
    search.add_argument("--limit", type=int, default=30)
    args = parser.parse_args(argv)
    store = args.store.expanduser()
    try:
        if args.command == "fetch":
            video_id = video_id_from(args.video)
            preferences = tuple(checked_language(x) for x in (args.language or DEFAULT_LANGUAGES))
            status, directory, record = fetch_archive(store, video_id, preferences, bool(args.language))
            if status != "cached":
                try:
                    ensure_metadata(store, video_id)
                except Exception as exc:
                    if _is_access_restriction(exc):
                        print(f"Error ({type(exc).__name__}): access restricted; stopping without retry. "
                              "Captions preserved.", file=sys.stderr)
                        return 1
                    print(f"Warning: title metadata unavailable ({type(exc).__name__}). Captions preserved.", file=sys.stderr)
            emit({"status": status, **summary(directory, record)})
        elif args.command == "import" or args.command in {"import-panel", "import-html", "import-archive"}:
            emit(_import_command(args, store))
        elif args.command == "list":
            if not 1 <= args.limit <= 1000:
                raise ValueError("Limit must be between 1 and 1000.")
            out = []
            for directory, record in records(store):
                out.append(summary(directory, record))
                if len(out) >= args.limit:
                    break
            emit({"videos": out})
        elif args.command in ("show", "refs", "metadata"):
            video_id = video_id_from(args.video)
            matches = list(records(store, video_id))
            if not matches:
                raise ValueError("Video is not archived; run fetch or import first.")
            if args.command == "metadata":
                ensure_metadata(store, video_id)
                emit({"videos": [summary(*item) for item in matches]})
            elif args.command == "show":
                emit({"videos": [summary(*item) for item in matches]})
            else:
                emit({"videoId": video_id, "references": [
                    {"languageCode": record["languageCode"], **ref}
                    for _, record in matches for ref in extract_refs(record)]})
        elif args.command == "search":
            if not args.query.strip() or not 1 <= args.limit <= 1000:
                raise ValueError("Specify a nonempty query and a limit from 1 to 1000.")
            query = args.query.casefold()
            video = video_id_from(args.video) if args.video else None
            matches = []
            for directory, record in records(store, video):
                if args.title:
                    metadata = read_metadata(directory.parent, record["videoId"], directory)
                    if metadata and query in (metadata["title"] + " " + (metadata.get("author") or "")).casefold():
                        if not any(item["videoId"] == record["videoId"] for item in matches):
                            matches.append(summary(directory, record))
                    if len(matches) >= args.limit:
                        break
                    continue
                for item in record["snippets"]:
                    if query in item["text"].casefold():
                        matches.append({"videoId": record["videoId"], "languageCode": record["languageCode"],
                                        "timestamp": clock(item["start"]), "text": item["text"][:2000]})
                        if len(matches) >= args.limit:
                            emit({"matches": matches})
                            return 0
            emit({"matches": matches})
        return 0
    except Exception as exc:
        print(f"Error ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

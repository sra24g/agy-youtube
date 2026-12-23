"""Formatting, processing-status extraction, and SEO validation helpers.

Duration parsing and summary structure adapted from pauling-ai/youtube-mcp-server
(MIT License, Copyright (c) 2026 Pauling Inc.).
"""

from __future__ import annotations

import re

MAX_TITLE_CHARS = 100
MAX_DESCRIPTION_CHARS = 5000
MAX_TAGS_TOTAL_CHARS = 500

_ISO_DURATION_RE = re.compile(r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")


def format_duration(iso_duration: str) -> str:
    """Convert ISO 8601 duration (e.g. PT1H2M3S) to human-readable text."""
    if not iso_duration:
        return "unknown"
    match = _ISO_DURATION_RE.match(iso_duration)
    if not match:
        return iso_duration
    days, hours, minutes, seconds = (int(g) if g else 0 for g in match.groups())
    hours += days * 24
    parts = []
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if seconds or not parts:
        parts.append(f"{seconds}s")
    return " ".join(parts)


def _is_likely_short(iso_duration: str) -> bool:
    """Heuristic: videos <= 60 seconds are likely Shorts."""
    if not iso_duration:
        return False
    match = _ISO_DURATION_RE.match(iso_duration)
    if not match:
        return False
    days, hours, minutes, seconds = (int(g) if g else 0 for g in match.groups())
    total = days * 86400 + hours * 3600 + minutes * 60 + seconds
    return 0 < total <= 60


def compute_youtube_tag_length(tags: list[str]) -> int:
    """Compute YouTube's effective total tag character count.

    YouTube separates tags by commas and counts quotes around tags that contain spaces.
    """
    cleaned = [t.strip() for t in tags if t and t.strip()]
    if not cleaned:
        return 0
    total = 0
    for idx, tag in enumerate(cleaned):
        if idx > 0:
            total += 1  # comma separator
        total += len(tag) + (2 if " " in tag else 0)
    return total


def validate_seo_metadata(
    title: str | None = None,
    description: str | None = None,
    tags: list[str] | None = None,
) -> dict:
    """Validate AI-generated video SEO metadata against YouTube limits."""
    errors: list[str] = []
    warnings: list[str] = []
    cleaned_tags: list[str] | None = None

    title_len = None
    if title is not None:
        title_len = len(title)
        if not title.strip():
            errors.append("Title cannot be empty or whitespace only.")
        elif title_len > MAX_TITLE_CHARS:
            errors.append(
                f"Title exceeds {MAX_TITLE_CHARS} characters ({title_len} given)."
            )
        if any(ch in title for ch in ("<", ">")):
            errors.append("Title cannot contain '<' or '>' characters.")

    desc_len = None
    if description is not None:
        desc_len = len(description)
        if desc_len > MAX_DESCRIPTION_CHARS:
            errors.append(
                f"Description exceeds {MAX_DESCRIPTION_CHARS} characters ({desc_len} given)."
            )
        if any(ch in description for ch in ("<", ">")):
            warnings.append("Description contains '<' or '>' which YouTube may reject.")

    tag_total_len = None
    tag_raw_len = None
    if tags is not None:
        cleaned_tags = [t.strip() for t in tags if isinstance(t, str) and t.strip()]
        seen: set[str] = set()
        deduped: list[str] = []
        for t in cleaned_tags:
            key = t.lower()
            if key not in seen:
                seen.add(key)
                deduped.append(t)
        if len(deduped) != len(cleaned_tags):
            warnings.append("Duplicate tags were removed during validation.")
        cleaned_tags = deduped
        tag_raw_len = sum(len(t) for t in cleaned_tags)
        tag_total_len = compute_youtube_tag_length(cleaned_tags)
        if tag_total_len > MAX_TAGS_TOTAL_CHARS:
            errors.append(
                f"Tags exceed YouTube's {MAX_TAGS_TOTAL_CHARS}-character total limit "
                f"({tag_total_len} effective chars including commas/quotes, {tag_raw_len} raw chars)."
            )
        if any("<" in t or ">" in t for t in cleaned_tags):
            errors.append("Tags cannot contain '<' or '>' characters.")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "limits": {
            "max_title_chars": MAX_TITLE_CHARS,
            "max_description_chars": MAX_DESCRIPTION_CHARS,
            "max_tags_total_chars": MAX_TAGS_TOTAL_CHARS,
        },
        "counts": {
            "title_chars": title_len,
            "description_chars": desc_len,
            "tags_count": len(cleaned_tags) if cleaned_tags is not None else None,
            "tags_raw_chars": tag_raw_len,
            "tags_effective_chars": tag_total_len,
        },
        "normalized_tags": cleaned_tags,
    }


def extract_processing_state(video: dict) -> dict:
    """Extract upload and processing fields from a YouTube video resource."""
    status = video.get("status") or {}
    processing = video.get("processingDetails") or {}

    upload_status = status.get("uploadStatus")
    failure_reason = status.get("failureReason")
    rejection_reason = status.get("rejectionReason")
    processing_status = processing.get("processingStatus")
    processing_progress = processing.get("processingProgress")
    processing_failure_reason = processing.get("processingFailureReason")

    confirmed_processed = processing_status == "succeeded"
    failed = upload_status in ("failed", "rejected") or processing_status in (
        "failed",
        "terminated",
    )

    return {
        "video_id": video.get("id"),
        "upload_status": upload_status,
        "failure_reason": failure_reason,
        "rejection_reason": rejection_reason,
        "processing_status": processing_status,
        "processing_progress": processing_progress,
        "processing_failure_reason": processing_failure_reason,
        "confirmed_processed": confirmed_processed,
        "failed": failed,
    }


def format_video_summary(video: dict) -> dict:
    """Extract metadata, stats, status, and processing details from a video resource."""
    snippet = video.get("snippet") or {}
    stats = video.get("statistics") or {}
    content = video.get("contentDetails") or {}
    status = video.get("status") or {}
    proc = extract_processing_state(video)

    return {
        "id": video.get("id"),
        "title": snippet.get("title"),
        "channel": snippet.get("channelTitle"),
        "published_at": snippet.get("publishedAt"),
        "duration": format_duration(content.get("duration", "")),
        "views": int(stats.get("viewCount", 0)),
        "likes": int(stats.get("likeCount", 0)),
        "comments": int(stats.get("commentCount", 0)),
        "description": snippet.get("description", "")[:500],
        "tags": snippet.get("tags", []),
        "thumbnail": (snippet.get("thumbnails") or {}).get("high", {}).get("url"),
        "is_short": _is_likely_short(content.get("duration", "")),
        "privacy_status": status.get("privacyStatus"),
        "publish_at": status.get("publishAt"),
        "made_for_kids": status.get("selfDeclaredMadeForKids"),
        "upload_status": proc["upload_status"],
        "failure_reason": proc["failure_reason"],
        "rejection_reason": proc["rejection_reason"],
        "processing_status": proc["processing_status"],
        "processing_progress": proc["processing_progress"],
        "confirmed_processed": proc["confirmed_processed"],
    }

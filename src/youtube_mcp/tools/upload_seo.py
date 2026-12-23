"""Module 1: Video Upload & SEO tools.

Resumable upload, partial metadata update, and thumbnail upload patterns adapted from
pauling-ai/youtube-mcp-server (MIT License, Copyright (c) 2026 Pauling Inc.) with
explicit chunked upload loop, processing status polling, SEO limit validation, and
public-publish safety guards.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

from googleapiclient.http import MediaFileUpload

from youtube_mcp.formatting import extract_processing_state, validate_seo_metadata
from youtube_mcp.app import auth, mcp, quota

_CHUNK_SIZE_BYTES = 8 * 1024 * 1024  # 8 MB resumable chunks
_ALLOWED_THUMBNAIL_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".bmp"}
_MAX_THUMBNAIL_BYTES = 2 * 1024 * 1024  # 2 MB YouTube limit
_ALLOWED_PRIVACY = {"private", "unlisted", "public"}
_THUMBNAIL_MIME_MAP = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
}


def _poll_processing_status(
    youtube,
    video_id: str,
    *,
    timeout_seconds: int = 300,
    poll_interval_seconds: int = 10,
) -> dict:
    """Poll videos.list(part='status,processingDetails') until terminal state or timeout."""
    deadline = time.monotonic() + max(0, timeout_seconds)
    last_state: dict = {"video_id": video_id, "confirmed_processed": False, "failed": False}

    while True:
        quota.consume("list")
        response = (
            youtube.videos()
            .list(part="status,processingDetails", id=video_id)
            .execute()
        )
        items = response.get("items", [])
        if not items:
            return {
                "video_id": video_id,
                "error": f"Video not found while polling processing status: {video_id}",
                "confirmed_processed": False,
                "failed": True,
                "timed_out": False,
            }

        last_state = extract_processing_state(items[0])
        if last_state["confirmed_processed"] or last_state["failed"]:
            last_state["timed_out"] = False
            return last_state

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            last_state["timed_out"] = True
            return last_state

        time.sleep(min(max(1, poll_interval_seconds), remaining))


@mcp.tool()
def youtube_validate_seo(
    title: str | None = None,
    description: str | None = None,
    tags: list[str] | None = None,
) -> dict:
    """Validate AI-generated video title, description, and tags against YouTube limits.

    Antigravity generates the SEO text; this tool verifies:
    - Title: max 100 characters
    - Description: max 5,000 characters
    - Tags: max 500 characters total (including YouTube comma/quote counting)
    """
    return validate_seo_metadata(title=title, description=description, tags=tags)


@mcp.tool()
def youtube_upload_video(
    file_path: str,
    title: str,
    description: str = "",
    tags: list[str] | None = None,
    category_id: str = "22",
    default_language: str | None = None,
    privacy_status: str = "private",
    publish_at: str | None = None,
    made_for_kids: bool = False,
    confirm_public: bool = False,
    wait_for_processing: bool = False,
    timeout_seconds: int = 300,
    poll_interval_seconds: int = 10,
) -> dict:
    """Upload a local MP4 video using resumable chunked upload.

    Defaults to privacy_status='private'. Publishing publicly requires explicit
    confirm_public=True. Never claims processing is complete until YouTube
    reports processingStatus == 'succeeded'.
    """
    path = Path(file_path).expanduser()
    if not path.is_file():
        return {"error": f"Video file not found: {file_path}"}
    if path.suffix.lower() != ".mp4":
        return {"error": f"Only .mp4 video uploads are supported (got '{path.suffix}')."}

    if privacy_status not in _ALLOWED_PRIVACY:
        return {"error": f"Invalid privacy_status '{privacy_status}'. Use private, unlisted, or public."}
    if privacy_status == "public" and not confirm_public:
        return {
            "error": "Blocked: public publishing requires explicit user approval (confirm_public=True).",
            "requires_approval": True,
        }
    if publish_at and privacy_status != "private":
        return {"error": "publish_at scheduling requires privacy_status='private'."}

    seo = validate_seo_metadata(title=title, description=description, tags=tags or [])
    if not seo["valid"]:
        return {"error": "SEO metadata validation failed.", "validation": seo}

    snippet: dict = {
        "title": title,
        "description": description,
        "tags": seo["normalized_tags"] or [],
        "categoryId": category_id,
    }
    if default_language:
        snippet["defaultLanguage"] = default_language

    status_body: dict = {
        "privacyStatus": privacy_status,
        "selfDeclaredMadeForKids": made_for_kids,
    }
    if publish_at:
        status_body["publishAt"] = publish_at

    quota.consume("video_insert")
    youtube = auth.build_youtube_service()

    media = MediaFileUpload(
        str(path),
        mimetype="video/mp4",
        chunksize=_CHUNK_SIZE_BYTES,
        resumable=True,
    )
    request = youtube.videos().insert(
        part="snippet,status",
        body={"snippet": snippet, "status": status_body},
        media_body=media,
    )

    response = None
    chunks_uploaded = 0
    while response is None:
        _chunk_status, response = request.next_chunk()
        chunks_uploaded += 1

    video_id = response["id"]
    result: dict = {
        "id": video_id,
        "title": (response.get("snippet") or {}).get("title", title),
        "privacy_status": (response.get("status") or {}).get("privacyStatus", privacy_status),
        "publish_at": (response.get("status") or {}).get("publishAt"),
        "upload_status": (response.get("status") or {}).get("uploadStatus"),
        "processing_status": None,
        "confirmed_processed": False,
        "chunks_uploaded": chunks_uploaded,
        "file_size_bytes": os.path.getsize(path),
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "quota_cost": 1600,
    }

    if wait_for_processing:
        proc_state = _poll_processing_status(
            youtube,
            video_id,
            timeout_seconds=timeout_seconds,
            poll_interval_seconds=poll_interval_seconds,
        )
        result["processing"] = proc_state
        result["upload_status"] = proc_state.get("upload_status", result["upload_status"])
        result["processing_status"] = proc_state.get("processing_status")
        result["confirmed_processed"] = bool(proc_state.get("confirmed_processed"))

    return result


@mcp.tool()
def youtube_get_upload_status(
    video_id: str,
    wait: bool = False,
    timeout_seconds: int = 300,
    poll_interval_seconds: int = 10,
) -> dict:
    """Retrieve upload and processing status for a video (optionally polling).

    Returns status.uploadStatus, status.failureReason, status.rejectionReason,
    processingDetails.processingStatus, and processingDetails.processingProgress.
    """
    youtube = auth.build_youtube_service()
    if wait:
        return _poll_processing_status(
            youtube,
            video_id,
            timeout_seconds=timeout_seconds,
            poll_interval_seconds=poll_interval_seconds,
        )
    return _poll_processing_status(youtube, video_id, timeout_seconds=0, poll_interval_seconds=1)


@mcp.tool()
def youtube_update_video_metadata(
    video_id: str,
    title: str | None = None,
    description: str | None = None,
    tags: list[str] | None = None,
    category_id: str | None = None,
    default_language: str | None = None,
    privacy_status: str | None = None,
    publish_at: str | None = None,
    made_for_kids: bool | None = None,
    confirm_public: bool = False,
) -> dict:
    """Update metadata or privacy settings for an existing video.

    Only supplied fields are changed. Validates SEO limits before submitting.
    Setting privacy_status='public' requires explicit confirm_public=True.
    """
    if privacy_status is not None and privacy_status not in _ALLOWED_PRIVACY:
        return {"error": f"Invalid privacy_status '{privacy_status}'. Use private, unlisted, or public."}
    if privacy_status == "public" and not confirm_public:
        return {
            "error": "Blocked: changing a video to public requires explicit user approval (confirm_public=True).",
            "requires_approval": True,
        }

    seo = validate_seo_metadata(title=title, description=description, tags=tags)
    if not seo["valid"]:
        return {"error": "SEO metadata validation failed.", "validation": seo}

    quota.consume("list")
    youtube = auth.build_youtube_service()
    current = youtube.videos().list(part="snippet,status", id=video_id).execute()
    items = current.get("items", [])
    if not items:
        return {"error": f"Video not found: {video_id}"}

    video = items[0]
    snippet = dict(video.get("snippet") or {})
    existing_status = video.get("status") or {}

    if title is not None:
        snippet["title"] = title
    if description is not None:
        snippet["description"] = description
    if tags is not None:
        snippet["tags"] = seo["normalized_tags"] or []
    if category_id is not None:
        snippet["categoryId"] = category_id
    if default_language is not None:
        snippet["defaultLanguage"] = default_language

    body: dict = {"id": video_id, "snippet": snippet}
    if privacy_status is not None or publish_at is not None or made_for_kids is not None:
        effective_privacy = privacy_status or existing_status.get("privacyStatus", "private")
        new_status: dict = {"privacyStatus": effective_privacy}
        if publish_at is not None:
            if effective_privacy != "private":
                return {"error": "publish_at requires privacy_status='private'."}
            new_status["publishAt"] = publish_at
        if made_for_kids is not None:
            new_status["selfDeclaredMadeForKids"] = made_for_kids
        elif "selfDeclaredMadeForKids" in existing_status:
            new_status["selfDeclaredMadeForKids"] = existing_status["selfDeclaredMadeForKids"]
        body["status"] = new_status
        parts = "snippet,status"
    else:
        parts = "snippet"

    quota.consume("update")
    response = youtube.videos().update(part=parts, body=body).execute()
    response_status = response.get("status") or {}
    return {
        "id": response["id"],
        "title": (response.get("snippet") or {}).get("title"),
        "privacy_status": response_status.get("privacyStatus"),
        "publish_at": response_status.get("publishAt"),
        "made_for_kids": response_status.get("selfDeclaredMadeForKids"),
        "updated": True,
    }


@mcp.tool()
def youtube_upload_thumbnail(video_id: str, file_path: str) -> dict:
    """Upload a custom thumbnail image (JPEG, PNG, GIF, or BMP, max 2 MB) for a video."""
    path = Path(file_path).expanduser()
    if not path.is_file():
        return {"error": f"Thumbnail file not found: {file_path}"}
    ext = path.suffix.lower()
    if ext not in _ALLOWED_THUMBNAIL_EXTS:
        return {
            "error": (
                f"Unsupported thumbnail format '{ext}'. "
                "Allowed: .jpg, .jpeg, .png, .gif, .bmp."
            )
        }
    file_size = path.stat().st_size
    if file_size > _MAX_THUMBNAIL_BYTES:
        return {
            "error": f"Thumbnail exceeds YouTube's 2 MB limit ({file_size} bytes)."
        }

    quota.consume("thumbnail_set")
    youtube = auth.build_youtube_service()

    media = MediaFileUpload(str(path), mimetype=_THUMBNAIL_MIME_MAP[ext], resumable=False)
    response = youtube.thumbnails().set(videoId=video_id, media_body=media).execute()
    items = response.get("items", [])
    return {
        "video_id": video_id,
        "thumbnail_url": (items[0].get("default") or {}).get("url") if items else None,
        "file_size_bytes": file_size,
        "updated": True,
    }

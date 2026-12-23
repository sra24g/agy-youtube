"""Module 2: Channel Data tools (authenticated channel only).

Pagination and channel overview structure adapted from pauling-ai/youtube-mcp-server
(MIT License, Copyright (c) 2026 Pauling Inc.) with status and processingDetails added.
"""

from __future__ import annotations

from youtube_mcp.formatting import format_video_summary
from youtube_mcp.app import auth, mcp, quota


@mcp.tool()
def youtube_get_channel() -> dict:
    """Retrieve profile, statistics, and uploads playlist ID for the authenticated channel."""
    quota.consume("list")
    youtube = auth.build_youtube_service()

    response = (
        youtube.channels()
        .list(part="snippet,statistics,contentDetails,brandingSettings", mine=True)
        .execute()
    )
    items = response.get("items", [])
    if not items:
        return {"error": "No YouTube channel found for the authenticated account."}

    ch = items[0]
    snippet = ch.get("snippet") or {}
    stats = ch.get("statistics") or {}
    return {
        "id": ch["id"],
        "title": snippet.get("title"),
        "handle": snippet.get("customUrl"),
        "description": (snippet.get("description") or "")[:500],
        "published_at": snippet.get("publishedAt"),
        "subscribers": int(stats.get("subscriberCount", 0)),
        "hidden_subscriber_count": bool(stats.get("hiddenSubscriberCount", False)),
        "total_views": int(stats.get("viewCount", 0)),
        "video_count": int(stats.get("videoCount", 0)),
        "thumbnail": (snippet.get("thumbnails") or {}).get("high", {}).get("url"),
        "uploads_playlist_id": (
            (ch.get("contentDetails") or {}).get("relatedPlaylists", {}).get("uploads")
        ),
    }


@mcp.tool()
def youtube_list_videos(max_results: int = 20) -> dict:
    """List uploaded videos from the authenticated channel with stats and processing status.

    Args:
        max_results: Maximum number of recent videos to return (pass 0 to fetch all).
    """
    quota.consume("list")
    youtube = auth.build_youtube_service()
    target = max_results if max_results > 0 else None

    ch_response = (
        youtube.channels().list(part="contentDetails", mine=True).execute()
    )
    ch_items = ch_response.get("items", [])
    if not ch_items:
        return {"error": "No YouTube channel found for the authenticated account."}

    uploads_playlist = (
        (ch_items[0].get("contentDetails") or {})
        .get("relatedPlaylists", {})
        .get("uploads")
    )
    if not uploads_playlist:
        return {"error": "Could not resolve uploads playlist for the authenticated channel."}

    video_ids: list[str] = []
    page_token: str | None = None
    pl_response: dict = {}

    while True:
        page_size = 50 if target is None else min(50, target - len(video_ids))
        if page_size <= 0:
            break
        quota.consume("list")
        pl_response = (
            youtube.playlistItems()
            .list(
                part="contentDetails",
                playlistId=uploads_playlist,
                maxResults=page_size,
                pageToken=page_token,
            )
            .execute()
        )
        for item in pl_response.get("items", []):
            vid = (item.get("contentDetails") or {}).get("videoId")
            if vid:
                video_ids.append(vid)
        page_token = pl_response.get("nextPageToken")
        if not page_token or (target is not None and len(video_ids) >= target):
            break

    total = (pl_response.get("pageInfo") or {}).get("totalResults", len(video_ids))
    if not video_ids:
        return {"videos": [], "total": total}

    videos: list[dict] = []
    for i in range(0, len(video_ids), 50):
        quota.consume("list")
        chunk = video_ids[i : i + 50]
        videos_response = (
            youtube.videos()
            .list(
                part="snippet,statistics,contentDetails,status,processingDetails",
                id=",".join(chunk),
            )
            .execute()
        )
        for video in videos_response.get("items", []):
            videos.append(format_video_summary(video))

    return {"videos": videos, "total": total}


@mcp.tool()
def youtube_get_video(video_id: str) -> dict:
    """Retrieve full metadata, counts, upload status, and processingDetails for one video."""
    quota.consume("list")
    youtube = auth.build_youtube_service()

    response = (
        youtube.videos()
        .list(
            part="snippet,statistics,contentDetails,status,processingDetails",
            id=video_id,
        )
        .execute()
    )
    items = response.get("items", [])
    if not items:
        return {"error": f"Video not found: {video_id}"}

    video = items[0]
    summary = format_video_summary(video)
    snippet = video.get("snippet") or {}
    status = video.get("status") or {}
    processing = video.get("processingDetails") or {}

    summary["description"] = snippet.get("description", "")
    summary["category_id"] = snippet.get("categoryId")
    summary["default_language"] = snippet.get("defaultLanguage")
    summary["license"] = status.get("license")
    summary["embeddable"] = status.get("embeddable")
    summary["processing_failure_reason"] = processing.get("processingFailureReason")
    return summary

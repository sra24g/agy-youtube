"""Module 3: Channel Analytics tools (YouTube Analytics API v2 + Reporting API CTR).

Analytics query helper and retention curve adapted from pauling-ai/youtube-mcp-server
(MIT License, Copyright (c) 2026 Pauling Inc.) and averageViewPercentage metric from
hygef-v4/youtube-studio-mcp (MIT License, Copyright (c) 2026 hygef-v4).
"""

from __future__ import annotations

import csv
import io
import urllib.parse
import urllib.request
from datetime import date, timedelta

from youtube_mcp.app import auth, mcp

REACH_REPORT_TYPE_ID = "channel_reach_basic_a1"
_MAX_CSV_BYTES = 20 * 1024 * 1024  # 20 MB safety cap for CSV report downloads


def _default_date_range(days: int = 28) -> tuple[str, str]:
    """Return (start_date, end_date) ISO strings for the last N days."""
    end = date.today()
    start = end - timedelta(days=days)
    return start.isoformat(), end.isoformat()


def _run_analytics_query(
    *,
    metrics: str,
    dimensions: str = "",
    start_date: str | None = None,
    end_date: str | None = None,
    filters: str | None = None,
    sort: str | None = None,
    max_results: int | None = None,
) -> dict:
    """Execute a YouTube Analytics API v2 reports.query call."""
    analytics = auth.build_youtube_analytics_service()
    if not start_date or not end_date:
        start_date, end_date = _default_date_range()

    params: dict = {
        "ids": "channel==MINE",
        "startDate": start_date,
        "endDate": end_date,
        "metrics": metrics,
    }
    if dimensions:
        params["dimensions"] = dimensions
    if filters:
        params["filters"] = filters
    if sort:
        params["sort"] = sort
    if max_results is not None:
        params["maxResults"] = max_results

    response = analytics.reports().query(**params).execute()
    column_headers = [h["name"] for h in response.get("columnHeaders", [])]
    rows = response.get("rows", [])
    results = [dict(zip(column_headers, row)) for row in rows]

    return {
        "start_date": start_date,
        "end_date": end_date,
        "columns": column_headers,
        "results": results,
        "total_rows": len(results),
    }


def _validate_google_download_url(url: str) -> None:
    """Ensure bearer tokens are only sent over HTTPS to trusted Google API hosts."""
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not (
        host == "googleapis.com" or host.endswith(".googleapis.com")
    ):
        raise ValueError(f"Refusing to send OAuth token to untrusted download URL host: {host!r}")


def _download_report_csv(download_url: str, access_token: str) -> str:
    """Download a YouTube Reporting API CSV report with bearer auth."""
    _validate_google_download_url(download_url)
    req = urllib.request.Request(
        download_url,
        headers={"Authorization": f"Bearer {access_token}"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read(_MAX_CSV_BYTES + 1)
    if len(data) > _MAX_CSV_BYTES:
        raise ValueError("CSV report exceeds 20 MB safety limit.")
    return data.decode("utf-8-sig", errors="replace")


def parse_reach_ctr_csv(
    csv_text: str,
    *,
    video_id: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    """Parse channel_reach_basic_a1 CSV content and return structured CTR rows & summary."""
    reader = csv.DictReader(io.StringIO(csv_text))
    rows: list[dict] = []
    total_impressions = 0
    weighted_clicks = 0.0

    # Normalize dates like "2026-12-20" and "20261220" for comparison.
    start_cmp = start_date.replace("-", "") if start_date else None
    end_cmp = end_date.replace("-", "") if end_date else None

    for raw in reader:
        raw_date = (raw.get("date") or "").strip()
        raw_video = (raw.get("video_id") or "").strip()
        raw_channel = (raw.get("channel_id") or "").strip()
        raw_impr = (raw.get("video_thumbnail_impressions") or "").strip()
        raw_ctr = (raw.get("video_thumbnail_impressions_ctr") or "").strip()

        if video_id and raw_video != video_id:
            continue
        date_cmp = raw_date.replace("-", "")
        if start_cmp and date_cmp < start_cmp:
            continue
        if end_cmp and date_cmp > end_cmp:
            continue

        impressions = int(float(raw_impr)) if raw_impr else 0
        ctr = float(raw_ctr) if raw_ctr else None

        if len(date_cmp) == 8 and date_cmp.isdigit():
            norm_date = f"{date_cmp[0:4]}-{date_cmp[4:6]}-{date_cmp[6:8]}"
        else:
            norm_date = raw_date

        rows.append(
            {
                "date": norm_date,
                "channel_id": raw_channel,
                "video_id": raw_video,
                "impressions": impressions,
                "ctr": ctr,
                "ctr_percent": round(ctr * 100.0, 4) if ctr is not None else None,
            }
        )
        if ctr is not None and impressions > 0:
            total_impressions += impressions
            weighted_clicks += impressions * ctr

    weighted_ctr = (weighted_clicks / total_impressions) if total_impressions > 0 else None
    return {
        "rows": rows,
        "total_rows": len(rows),
        "summary": {
            "total_impressions": total_impressions,
            "weighted_ctr": round(weighted_ctr, 6) if weighted_ctr is not None else None,
            "weighted_ctr_percent": round(weighted_ctr * 100.0, 4) if weighted_ctr is not None else None,
        },
    }


@mcp.tool()
def youtube_channel_analytics(
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    """Get channel-level analytics summary (views, watch time, avg view duration & %, subs)."""
    data = _run_analytics_query(
        metrics=(
            "views,estimatedMinutesWatched,averageViewDuration,"
            "averageViewPercentage,subscribersGained,subscribersLost,"
            "likes,comments,shares"
        ),
        start_date=start_date,
        end_date=end_date,
    )
    for row in data["results"]:
        gained = row.get("subscribersGained", 0) or 0
        lost = row.get("subscribersLost", 0) or 0
        row["netSubscribers"] = gained - lost
    return data


@mcp.tool()
def youtube_video_analytics(
    video_id: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    """Get daily analytics for a single video (views, watch time, duration, %, subs)."""
    data = _run_analytics_query(
        metrics=(
            "views,estimatedMinutesWatched,averageViewDuration,"
            "averageViewPercentage,likes,comments,shares,"
            "subscribersGained,subscribersLost"
        ),
        dimensions="day",
        filters=f"video=={video_id}",
        sort="day",
        start_date=start_date,
        end_date=end_date,
    )
    for row in data["results"]:
        gained = row.get("subscribersGained", 0) or 0
        lost = row.get("subscribersLost", 0) or 0
        row["netSubscribers"] = gained - lost
    return data


@mcp.tool()
def youtube_audience_retention(
    video_id: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    """Get the 100-point audience retention curve for a specific video."""
    return _run_analytics_query(
        metrics="audienceWatchRatio,relativeRetentionPerformance",
        dimensions="elapsedVideoTimeRatio",
        filters=f"video=={video_id}",
        sort="elapsedVideoTimeRatio",
        start_date=start_date,
        end_date=end_date,
    )


@mcp.tool()
def youtube_get_ctr_report(
    video_id: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    max_reports: int = 1,
    ensure_job: bool = True,
) -> dict:
    """Retrieve actual thumbnail impressions and CTR from YouTube Reporting API.

    Uses the official `channel_reach_basic_a1` bulk CSV report (read-only).
    If no reporting job exists yet and ensure_job=True, requests one from YouTube;
    note that Google typically takes 24-48 hours to generate the first daily CSV.
    """
    if max_reports < 1 or max_reports > 7:
        return {"error": "max_reports must be between 1 and 7."}

    reporting = auth.build_youtube_reporting_service()
    jobs_resp = reporting.jobs().list().execute()
    reach_jobs = [
        j for j in jobs_resp.get("jobs", []) if j.get("reportTypeId") == REACH_REPORT_TYPE_ID
    ]

    job_created = False
    if not reach_jobs:
        if not ensure_job:
            return {
                "status": "job_not_found",
                "report_type_id": REACH_REPORT_TYPE_ID,
                "message": "No channel_reach_basic_a1 reporting job exists yet. Set ensure_job=True to request one.",
            }
        created = (
            reporting.jobs()
            .create(
                body={
                    "reportTypeId": REACH_REPORT_TYPE_ID,
                    "name": "Antigravity CTR Reach Report",
                }
            )
            .execute()
        )
        reach_jobs = [created]
        job_created = True

    job = reach_jobs[0]
    job_id = job["id"]

    reports_resp = reporting.jobs().reports().list(jobId=job_id).execute()
    reports = sorted(
        reports_resp.get("reports", []),
        key=lambda r: r.get("startTime", ""),
        reverse=True,
    )

    if not reports:
        return {
            "status": "pending_first_report",
            "report_type_id": REACH_REPORT_TYPE_ID,
            "job_id": job_id,
            "job_created": job_created,
            "message": (
                "Reporting job is active, but YouTube has not generated a CSV report yet. "
                "Google typically takes 24-48 hours after job creation to deliver the first daily report."
            ),
        }

    selected = reports[:max_reports]
    access_token = auth.credentials.token
    all_rows: list[dict] = []
    total_impressions = 0
    weighted_clicks = 0.0
    downloaded_reports: list[dict] = []

    for report in selected:
        download_url = report.get("downloadUrl")
        if not download_url:
            continue
        csv_text = _download_report_csv(download_url, access_token)
        parsed = parse_reach_ctr_csv(
            csv_text,
            video_id=video_id,
            start_date=start_date,
            end_date=end_date,
        )
        all_rows.extend(parsed["rows"])
        for row in parsed["rows"]:
            if row["ctr"] is not None and row["impressions"] > 0:
                total_impressions += row["impressions"]
                weighted_clicks += row["impressions"] * row["ctr"]
        downloaded_reports.append(
            {
                "report_id": report.get("id"),
                "start_time": report.get("startTime"),
                "end_time": report.get("endTime"),
                "create_time": report.get("createTime"),
                "rows_matched": parsed["total_rows"],
            }
        )

    weighted_ctr = (weighted_clicks / total_impressions) if total_impressions > 0 else None
    return {
        "status": "ok",
        "report_type_id": REACH_REPORT_TYPE_ID,
        "job_id": job_id,
        "job_created": job_created,
        "reports_fetched": downloaded_reports,
        "rows": all_rows,
        "total_rows": len(all_rows),
        "summary": {
            "total_impressions": total_impressions,
            "weighted_ctr": round(weighted_ctr, 6) if weighted_ctr is not None else None,
            "weighted_ctr_percent": round(weighted_ctr * 100.0, 4) if weighted_ctr is not None else None,
        },
    }

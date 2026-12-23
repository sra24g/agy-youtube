"""Unit and MCP STDIO integration tests for YouTube MCP plugin.

Uses Python standard library unittest (zero extra test dependencies).
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from youtube_mcp import auth as auth_mod
from youtube_mcp import formatting, quota, server
from youtube_mcp.tools import analytics, channel_data, upload_seo


def _fake_video(
    vid: str = "vid123",
    *,
    title: str = "Test Video",
    privacy: str = "private",
    upload_status: str = "processed",
    processing_status: str = "succeeded",
    failure_reason: str | None = None,
    rejection_reason: str | None = None,
    progress: dict | None = None,
) -> dict:
    status: dict = {
        "privacyStatus": privacy,
        "uploadStatus": upload_status,
        "selfDeclaredMadeForKids": False,
        "license": "youtube",
        "embeddable": True,
    }
    if failure_reason:
        status["failureReason"] = failure_reason
    if rejection_reason:
        status["rejectionReason"] = rejection_reason

    processing: dict = {"processingStatus": processing_status}
    if progress is not None:
        processing["processingProgress"] = progress

    return {
        "id": vid,
        "snippet": {
            "title": title,
            "channelTitle": "My Channel",
            "publishedAt": "2026-12-20T10:00:00Z",
            "description": "Sample description",
            "tags": ["python", "mcp"],
            "categoryId": "22",
            "defaultLanguage": "en",
            "thumbnails": {"high": {"url": "https://img.youtube.com/vi/vid123/hqdefault.jpg"}},
        },
        "statistics": {
            "viewCount": "1500",
            "likeCount": "120",
            "commentCount": "14",
        },
        "contentDetails": {"duration": "PT2M15S"},
        "status": status,
        "processingDetails": processing,
    }


class TestDPAPIAndAuth(unittest.TestCase):
    def test_dpapi_roundtrip_and_encrypted_at_rest(self) -> None:
        if sys.platform != "win32":
            self.skipTest("DPAPI test requires Windows")
        secret_payload = b'{"token":"super-secret-access-token","refresh_token":"super-secret-refresh"}'
        encrypted = auth_mod._dpapi_protect(secret_payload)
        self.assertNotIn(b"super-secret-access-token", encrypted)
        self.assertNotIn(b"super-secret-refresh", encrypted)
        decrypted = auth_mod._dpapi_unprotect(encrypted)
        self.assertEqual(decrypted, secret_payload)

    def test_save_and_load_token_dpapi_with_scope_check(self) -> None:
        if sys.platform != "win32":
            self.skipTest("DPAPI test requires Windows")
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "yt_cfg"
            yt_auth = auth_mod.YouTubeAuth(config_dir=cfg)

            fake_creds = MagicMock()
            fake_creds.to_json.return_value = json.dumps(
                {
                    "token": "tok_abc",
                    "refresh_token": "ref_xyz",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "client_id": "cid.apps.googleusercontent.com",
                    "client_secret": "csec",
                    "scopes": auth_mod.SCOPES,
                }
            )
            yt_auth._save_token(fake_creds)

            raw_bytes = yt_auth.token_path.read_bytes()
            self.assertNotIn(b"tok_abc", raw_bytes)
            self.assertNotIn(b"ref_xyz", raw_bytes)

            loaded = yt_auth._load_token()
            self.assertIsNotNone(loaded)
            self.assertTrue(yt_auth._has_required_scopes(loaded))

            status = yt_auth.status()
            self.assertEqual(status["storage"], "windows_dpapi")
            # Ensure status never leaks token/secret strings.
            serialized = json.dumps(status)
            self.assertNotIn("tok_abc", serialized)
            self.assertNotIn("ref_xyz", serialized)
            self.assertNotIn("csec", serialized)

    def test_under_scoped_token_rejected(self) -> None:
        creds = MagicMock()
        creds.scopes = ["https://www.googleapis.com/auth/youtube.upload"]
        self.assertFalse(auth_mod.YouTubeAuth._has_required_scopes(creds))

    def test_interactive_oauth_flow_saves_dpapi_token(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "cfg"
            cfg.mkdir()
            secret = cfg / "client_secret.json"
            secret.write_text('{"installed":{"client_id":"cid"}}', encoding="utf-8")

            fake_creds = MagicMock()
            fake_creds.valid = True
            fake_creds.expired = False
            fake_creds.scopes = auth_mod.SCOPES
            fake_creds.to_json.return_value = json.dumps(
                {
                    "token": "tok_flow",
                    "refresh_token": "ref_flow",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "client_id": "cid",
                    "client_secret": "csec",
                    "scopes": auth_mod.SCOPES,
                }
            )
            fake_flow = MagicMock()
            fake_flow.run_local_server.return_value = fake_creds

            yt_auth = auth_mod.YouTubeAuth(client_secret_path=secret, config_dir=cfg)
            with patch.object(auth_mod.InstalledAppFlow, "from_client_secrets_file", return_value=fake_flow):
                result = yt_auth.authenticate(interactive=True)

            self.assertIs(result, fake_creds)
            fake_flow.run_local_server.assert_called_once_with(
                port=0, access_type="offline", prompt="consent"
            )
            self.assertTrue(yt_auth.token_path.exists())
            self.assertNotIn(b"tok_flow", yt_auth.token_path.read_bytes())

    def test_minimal_scopes_only(self) -> None:
        self.assertEqual(
            set(auth_mod.SCOPES),
            {
                "https://www.googleapis.com/auth/youtube",
                "https://www.googleapis.com/auth/youtube.upload",
                "https://www.googleapis.com/auth/yt-analytics.readonly",
            },
        )


class TestSEOAndQuota(unittest.TestCase):
    def test_seo_validation_limits_and_tag_quoting(self) -> None:
        ok = formatting.validate_seo_metadata(
            title="A" * 100,
            description="B" * 5000,
            tags=["python", "mcp server", "python"],
        )
        self.assertTrue(ok["valid"])
        self.assertEqual(ok["normalized_tags"], ["python", "mcp server"])
        # "python" (6) + "," (1) + '"mcp server"' (12) = 19
        self.assertEqual(ok["counts"]["tags_effective_chars"], 19)

        bad_title = formatting.validate_seo_metadata(title="A" * 101)
        self.assertFalse(bad_title["valid"])

        bad_desc = formatting.validate_seo_metadata(description="B" * 5001)
        self.assertFalse(bad_desc["valid"])

        bad_tags = formatting.validate_seo_metadata(tags=["x" * 260, "y" * 250])
        self.assertFalse(bad_tags["valid"])

    def test_quota_tracker_enforces_limit(self) -> None:
        qt = quota.QuotaTracker(daily_limit=100)
        self.assertEqual(qt.consume("update"), 50)
        self.assertEqual(qt.remaining, 50)
        with self.assertRaises(quota.QuotaExhaustedError):
            qt.consume("video_insert")


class TestUploadAndSEOTools(unittest.TestCase):
    def setUp(self) -> None:
        server.quota._used = 0

    def test_upload_blocks_public_without_confirm(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
            f.write(b"\x00" * 64)
            mp4_path = f.name
        try:
            res = upload_seo.youtube_upload_video(
                file_path=mp4_path,
                title="Public Test",
                privacy_status="public",
                confirm_public=False,
            )
            self.assertIn("error", res)
            self.assertTrue(res.get("requires_approval"))
        finally:
            os.unlink(mp4_path)

    def test_upload_rejects_non_mp4(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".mov", delete=False) as f:
            f.write(b"\x00" * 32)
            bad_path = f.name
        try:
            res = upload_seo.youtube_upload_video(file_path=bad_path, title="Bad Ext")
            self.assertIn("Only .mp4", res["error"])
        finally:
            os.unlink(bad_path)

    def test_resumable_chunked_upload_and_processing_poll(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
            f.write(b"\x00" * 1024)
            mp4_path = f.name
        try:
            mock_insert_req = MagicMock()
            mock_insert_req.next_chunk.side_effect = [
                (MagicMock(progress=lambda: 0.5), None),
                (None, {"id": "up1", "snippet": {"title": "My Video"}, "status": {"privacyStatus": "private", "uploadStatus": "uploaded"}}),
            ]
            mock_yt = MagicMock()
            mock_yt.videos().insert.return_value = mock_insert_req
            mock_yt.videos().list().execute.side_effect = [
                {"items": [_fake_video("up1", upload_status="uploaded", processing_status="processing", progress={"partsTotal": 100, "partsProcessed": 50})]},
                {"items": [_fake_video("up1", upload_status="processed", processing_status="succeeded")]},
            ]

            with (
                patch.object(server.auth, "build_youtube_service", return_value=mock_yt),
                patch.object(upload_seo, "MediaFileUpload") as mock_media,
                patch.object(upload_seo.time, "sleep"),
            ):
                res = upload_seo.youtube_upload_video(
                    file_path=mp4_path,
                    title="My Video",
                    description="Desc",
                    tags=["tag1", "tag two"],
                    wait_for_processing=True,
                    timeout_seconds=30,
                    poll_interval_seconds=1,
                )

            mock_media.assert_called_once()
            _, kwargs = mock_media.call_args
            self.assertTrue(kwargs["resumable"])
            self.assertEqual(kwargs["mimetype"], "video/mp4")
            self.assertEqual(res["id"], "up1")
            self.assertEqual(res["chunks_uploaded"], 2)
            self.assertEqual(res["privacy_status"], "private")
            self.assertTrue(res["confirmed_processed"])
            self.assertEqual(res["processing_status"], "succeeded")
        finally:
            os.unlink(mp4_path)

    def test_processing_status_timeout_never_claims_processed(self) -> None:
        mock_yt = MagicMock()
        mock_yt.videos().list().execute.return_value = {
            "items": [_fake_video("v_wait", upload_status="uploaded", processing_status="processing")]
        }
        with patch.object(server.auth, "build_youtube_service", return_value=mock_yt):
            res = upload_seo.youtube_get_upload_status("v_wait", wait=True, timeout_seconds=0)
        self.assertFalse(res["confirmed_processed"])
        self.assertTrue(res["timed_out"])

    def test_processing_status_failure_and_rejection_reasons(self) -> None:
        mock_yt = MagicMock()
        mock_yt.videos().list().execute.return_value = {
            "items": [
                _fake_video(
                    "v_fail",
                    upload_status="rejected",
                    processing_status="failed",
                    failure_reason="codec",
                    rejection_reason="duplicate",
                )
            ]
        }
        with patch.object(server.auth, "build_youtube_service", return_value=mock_yt):
            res = upload_seo.youtube_get_upload_status("v_fail")
        self.assertTrue(res["failed"])
        self.assertFalse(res["confirmed_processed"])
        self.assertEqual(res["failure_reason"], "codec")
        self.assertEqual(res["rejection_reason"], "duplicate")

    def test_update_metadata_blocks_public_and_applies_partial_update(self) -> None:
        blocked = upload_seo.youtube_update_video_metadata(
            video_id="vid123", privacy_status="public", confirm_public=False
        )
        self.assertTrue(blocked.get("requires_approval"))

        mock_yt = MagicMock()
        mock_yt.videos().list().execute.return_value = {"items": [_fake_video("vid123")]}
        mock_yt.videos().update().execute.return_value = {
            "id": "vid123",
            "snippet": {"title": "New Title"},
            "status": {"privacyStatus": "unlisted", "selfDeclaredMadeForKids": False},
        }
        with patch.object(server.auth, "build_youtube_service", return_value=mock_yt):
            res = upload_seo.youtube_update_video_metadata(
                video_id="vid123",
                title="New Title",
                tags=["seo", "youtube api"],
                privacy_status="unlisted",
            )
        self.assertTrue(res["updated"])
        self.assertEqual(res["title"], "New Title")
        self.assertEqual(res["privacy_status"], "unlisted")

    def test_upload_thumbnail_validation_and_success(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            f.write(b"not an image")
            bad_thumb = f.name
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            f.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
            ok_thumb = f.name
        try:
            bad = upload_seo.youtube_upload_thumbnail("vid123", bad_thumb)
            self.assertIn("Unsupported thumbnail format", bad["error"])

            mock_yt = MagicMock()
            mock_yt.thumbnails().set().execute.return_value = {
                "items": [{"default": {"url": "https://i.ytimg.com/vi/vid123/default.jpg"}}]
            }
            with (
                patch.object(server.auth, "build_youtube_service", return_value=mock_yt),
                patch.object(upload_seo, "MediaFileUpload"),
            ):
                ok = upload_seo.youtube_upload_thumbnail("vid123", ok_thumb)
            self.assertTrue(ok["updated"])
            self.assertEqual(ok["video_id"], "vid123")
        finally:
            os.unlink(bad_thumb)
            os.unlink(ok_thumb)


class TestChannelDataTools(unittest.TestCase):
    def setUp(self) -> None:
        server.quota._used = 0

    def test_get_channel(self) -> None:
        mock_yt = MagicMock()
        mock_yt.channels().list().execute.return_value = {
            "items": [
                {
                    "id": "UC123",
                    "snippet": {"title": "Demo Channel", "customUrl": "@demo", "description": "hi"},
                    "statistics": {"subscriberCount": "420", "viewCount": "9000", "videoCount": "12"},
                    "contentDetails": {"relatedPlaylists": {"uploads": "UU123"}},
                }
            ]
        }
        with patch.object(server.auth, "build_youtube_service", return_value=mock_yt):
            res = channel_data.youtube_get_channel()
        self.assertEqual(res["id"], "UC123")
        self.assertEqual(res["uploads_playlist_id"], "UU123")
        self.assertEqual(res["subscribers"], 420)

    def test_list_videos_and_get_video_include_processing_details(self) -> None:
        mock_yt = MagicMock()
        mock_yt.channels().list().execute.return_value = {
            "items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU123"}}}]
        }
        mock_yt.playlistItems().list().execute.return_value = {
            "items": [{"contentDetails": {"videoId": "vid123"}}],
            "pageInfo": {"totalResults": 1},
        }
        mock_yt.videos().list().execute.return_value = {
            "items": [_fake_video("vid123", progress={"partsTotal": 100, "partsProcessed": 100})]
        }
        with patch.object(server.auth, "build_youtube_service", return_value=mock_yt):
            listed = channel_data.youtube_list_videos(max_results=5)
            detail = channel_data.youtube_get_video("vid123")

        self.assertEqual(len(listed["videos"]), 1)
        v = listed["videos"][0]
        self.assertEqual(v["views"], 1500)
        self.assertEqual(v["likes"], 120)
        self.assertEqual(v["comments"], 14)
        self.assertEqual(v["upload_status"], "processed")
        self.assertEqual(v["processing_status"], "succeeded")
        self.assertTrue(v["confirmed_processed"])
        self.assertEqual(detail["processing_progress"]["partsProcessed"], 100)


class TestAnalyticsAndReportingCTR(unittest.TestCase):
    def test_channel_and_video_analytics_and_retention(self) -> None:
        mock_an = MagicMock()
        mock_an.reports().query().execute.side_effect = [
            {
                "columnHeaders": [
                    {"name": "views"},
                    {"name": "estimatedMinutesWatched"},
                    {"name": "averageViewDuration"},
                    {"name": "averageViewPercentage"},
                    {"name": "subscribersGained"},
                    {"name": "subscribersLost"},
                    {"name": "likes"},
                    {"name": "comments"},
                    {"name": "shares"},
                ],
                "rows": [[1000, 3200, 192, 48.5, 25, 4, 80, 9, 15]],
            },
            {
                "columnHeaders": [
                    {"name": "day"},
                    {"name": "views"},
                    {"name": "estimatedMinutesWatched"},
                    {"name": "averageViewDuration"},
                    {"name": "averageViewPercentage"},
                    {"name": "likes"},
                    {"name": "comments"},
                    {"name": "shares"},
                    {"name": "subscribersGained"},
                    {"name": "subscribersLost"},
                ],
                "rows": [["2026-12-20", 200, 600, 180, 50.0, 10, 2, 1, 5, 1]],
            },
            {
                "columnHeaders": [
                    {"name": "elapsedVideoTimeRatio"},
                    {"name": "audienceWatchRatio"},
                    {"name": "relativeRetentionPerformance"},
                ],
                "rows": [[0.0, 1.0, 0.5], [0.5, 0.62, 0.7]],
            },
        ]
        with patch.object(server.auth, "build_youtube_analytics_service", return_value=mock_an):
            ch = analytics.youtube_channel_analytics("2026-12-01", "2026-12-22")
            vid = analytics.youtube_video_analytics("vid123", "2026-12-01", "2026-12-22")
            ret = analytics.youtube_audience_retention("vid123", "2026-12-01", "2026-12-22")

        self.assertEqual(ch["results"][0]["netSubscribers"], 21)
        self.assertEqual(ch["results"][0]["averageViewPercentage"], 48.5)
        self.assertEqual(vid["results"][0]["netSubscribers"], 4)
        self.assertEqual(len(ret["results"]), 2)

    def test_ctr_csv_parsing_and_filtering(self) -> None:
        sample_csv = (
            "date,channel_id,video_id,video_thumbnail_impressions,video_thumbnail_impressions_ctr\n"
            "20261220,UC123,vid1,1000,0.05\n"
            "20261220,UC123,vid2,3000,0.09\n"
            "20261221,UC123,vid1,2000,0.06\n"
        )
        all_parsed = analytics.parse_reach_ctr_csv(sample_csv)
        self.assertEqual(all_parsed["total_rows"], 3)
        self.assertEqual(all_parsed["summary"]["total_impressions"], 6000)
        # weighted clicks = 50 + 270 + 120 = 440 -> 440/6000 = 0.073333 -> 7.3333%
        self.assertAlmostEqual(all_parsed["summary"]["weighted_ctr_percent"], 7.3333, places=4)

        filtered = analytics.parse_reach_ctr_csv(
            sample_csv, video_id="vid1", start_date="2026-12-21"
        )
        self.assertEqual(filtered["total_rows"], 1)
        self.assertEqual(filtered["rows"][0]["date"], "2026-12-21")
        self.assertEqual(filtered["rows"][0]["ctr_percent"], 6.0)

    def test_validate_google_download_url_blocks_untrusted_host(self) -> None:
        analytics._validate_google_download_url("https://youtubereporting.googleapis.com/v1/media/abc")
        with self.assertRaises(ValueError):
            analytics._validate_google_download_url("https://evil.example.com/csv")
        with self.assertRaises(ValueError):
            analytics._validate_google_download_url("http://youtubereporting.googleapis.com/v1/media/abc")

    def test_ctr_report_creates_job_when_missing_and_parses_csv(self) -> None:
        sample_csv = (
            "date,channel_id,video_id,video_thumbnail_impressions,video_thumbnail_impressions_ctr\n"
            "20261221,UC123,vid9,500,0.08\n"
        )
        mock_rep = MagicMock()
        mock_rep.jobs().list().execute.return_value = {"jobs": []}
        mock_rep.jobs().create().execute.return_value = {
            "id": "job_reach_1",
            "reportTypeId": "channel_reach_basic_a1",
        }
        mock_rep.jobs().reports().list().execute.return_value = {
            "reports": [
                {
                    "id": "rep_1",
                    "startTime": "2026-12-21T00:00:00Z",
                    "endTime": "2026-12-22T00:00:00Z",
                    "createTime": "2026-12-22T12:00:00Z",
                    "downloadUrl": "https://youtubereporting.googleapis.com/v1/media/rep_1",
                }
            ]
        }
        fake_creds = MagicMock()
        fake_creds.token = "tok"
        fake_creds.valid = True
        fake_creds.scopes = auth_mod.SCOPES

        with (
            patch.object(server.auth, "build_youtube_reporting_service", return_value=mock_rep),
            patch.object(server.auth, "_credentials", fake_creds),
            patch.object(analytics, "_download_report_csv", return_value=sample_csv),
        ):
            res = analytics.youtube_get_ctr_report(ensure_job=True)

        self.assertEqual(res["status"], "ok")
        self.assertTrue(res["job_created"])
        self.assertEqual(res["job_id"], "job_reach_1")
        self.assertEqual(res["total_rows"], 1)
        self.assertEqual(res["rows"][0]["video_id"], "vid9")
        self.assertEqual(res["rows"][0]["ctr_percent"], 8.0)

    def test_ctr_report_pending_first_report(self) -> None:
        mock_rep = MagicMock()
        mock_rep.jobs().list().execute.return_value = {
            "jobs": [{"id": "job_existing", "reportTypeId": "channel_reach_basic_a1"}]
        }
        mock_rep.jobs().reports().list().execute.return_value = {"reports": []}
        with patch.object(server.auth, "build_youtube_reporting_service", return_value=mock_rep):
            res = analytics.youtube_get_ctr_report(ensure_job=True)
        self.assertEqual(res["status"], "pending_first_report")
        self.assertFalse(res["job_created"])


class TestMCPDiscoveryAndSTDIO(unittest.TestCase):
    EXPECTED_TOOLS = {
        "youtube_auth",
        "youtube_auth_status",
        "youtube_validate_seo",
        "youtube_upload_video",
        "youtube_get_upload_status",
        "youtube_update_video_metadata",
        "youtube_upload_thumbnail",
        "youtube_get_channel",
        "youtube_list_videos",
        "youtube_get_video",
        "youtube_channel_analytics",
        "youtube_video_analytics",
        "youtube_audience_retention",
        "youtube_get_ctr_report",
    }

    def test_fastmcp_registers_only_approved_tools(self) -> None:
        tools = asyncio.run(server.mcp.list_tools())
        names = {t.name for t in tools}
        self.assertEqual(names, self.EXPECTED_TOOLS)

    def test_mcp_stdio_initialize_list_and_call(self) -> None:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def _run() -> tuple[set[str], dict, dict]:
            params = StdioServerParameters(
                command=sys.executable,
                args=["-m", "youtube_mcp.server"],
                env={**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"},
            )
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    listed = await session.list_tools()
                    tool_names = {t.name for t in listed.tools}

                    auth_res = await session.call_tool("youtube_auth_status", {})
                    seo_res = await session.call_tool(
                        "youtube_validate_seo",
                        {"title": "Hello YouTube", "description": "Valid desc", "tags": ["a", "b c"]},
                    )
                    auth_data = json.loads(auth_res.content[0].text)
                    seo_data = json.loads(seo_res.content[0].text)
                    return tool_names, auth_data, seo_data

        tool_names, auth_data, seo_data = asyncio.run(_run())
        self.assertEqual(tool_names, self.EXPECTED_TOOLS)
        self.assertEqual(auth_data["auth"]["storage"], "windows_dpapi")
        self.assertTrue(seo_data["valid"])


if __name__ == "__main__":
    unittest.main()

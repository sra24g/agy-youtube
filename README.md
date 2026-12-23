# YouTube MCP Plugin (Google Antigravity Desktop)

Minimal local STDIO MCP server covering only three YouTube modules over one Google OAuth 2.0 Desktop connection with native Windows DPAPI-encrypted token storage.

## Modules & Tools (14)

- **Auth**: `youtube_auth_status`, `youtube_auth`
- **1. Video Upload & SEO**: `youtube_validate_seo`, `youtube_upload_video`, `youtube_get_upload_status`, `youtube_update_video_metadata`, `youtube_upload_thumbnail`
- **2. Channel Data**: `youtube_get_channel`, `youtube_list_videos`, `youtube_get_video`
- **3. Channel Analytics**: `youtube_channel_analytics`, `youtube_video_analytics`, `youtube_audience_retention`, `youtube_get_ctr_report`

## Built-in Skill

- **`youtube-seo-writer`** (`skills/youtube-seo-writer/`): Analyzes a full video or transcript and writes human-voice YouTube titles (5 psychological triggers), 100–200 word honest descriptions, 3 hashtags, and <500-char validated tags (supports spoken Bengali + English terms), paired directly with the YouTube MCP tools.
  - `SKILL.md`
  - `references/title-and-hook-formulas.md`
  - `references/description-and-chapters.md`
  - `references/tags-and-metadata-rules.md`

## Google Cloud OAuth 2.0 Setup

1. Open [Google Cloud Console](https://console.cloud.google.com/) and create/select a project.
2. Enable all three APIs in **APIs & Services > Library**:
   - **YouTube Data API v3**
   - **YouTube Analytics API**
   - **YouTube Reporting API** (required for `channel_reach_basic_a1` CTR CSV exports)
3. Configure **OAuth consent screen**:
   - User Type: **External** (or Internal for Workspace).
   - Add the Google account that **owns** your YouTube channel as a Test User.
4. Create **Credentials > OAuth client ID > Desktop app**.
5. Download the JSON file and save it outside any repository at:
   `%LOCALAPPDATA%\youtube-mcp\client_secret.json`
   *(Override with `YOUTUBE_MCP_CLIENT_SECRET` or `YOUTUBE_MCP_CONFIG_DIR` env vars if needed.)*
6. Call `youtube_auth` inside Antigravity (or run `python -m youtube_mcp.auth`) once to complete browser consent. The OAuth token is encrypted via Windows DPAPI and saved to `%LOCALAPPDATA%\youtube-mcp\token.dpapi`.

## Notes

- Uploads default to `private`. Public publishing requires `confirm_public=True`.
- `channel_reach_basic_a1` reports are generated daily by YouTube Reporting API; after creating a reporting job for the first time, YouTube typically takes 24–48 hours to produce the first CSV export.
- Licenses & attribution: see [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

# Tags, Metadata & Thumbnail Rules

## Tag Rules (Under 500 Effective Characters)
- Output tags as a **comma-separated list** under 500 characters.
- YouTube wraps multi-word tags in quotes when counting length (`"ai tools"` = 10 chars + 1 comma). Always verify with `youtube_validate_seo` (`counts.tags_effective_chars <= 500`).
- Include 1 primary keyword, 3–5 secondary phrases, natural spoken Bangla/Banglish variations (if relevant), and the channel name.
- No duplicates (case-insensitive), no `<` or `>`, no misleading competitor tags.

## Common YouTube `category_id` Values

| ID | Category | Best For |
|---|---|---|
| `1` | Film & Animation | Animated videos, short films |
| `20` | Gaming | Gameplay, esports |
| `22` | People & Blogs | Vlogs, personal stories |
| `23` | Comedy | Humor, skits |
| `24` | Entertainment | General entertainment |
| `25` | News & Politics | News, commentary |
| `26` | Howto & Style | Step-by-step guides |
| `27` | Education | Teaching, coding, finance, study tips |
| `28` | Science & Technology | AI tools, software, tech |

## `default_language` Codes
- `"bn"` — Bangla
- `"en"` — English
- `"en-US"` / `"en-GB"` — Regional English
- `"hi"` — Hindi

## Thumbnail Check (Before `youtube_upload_thumbnail`)
- Format: `.jpg`, `.jpeg`, `.png`, `.gif`, or `.bmp` — **max 2 MB**.
- `1280 × 720` (16:9) for long-form.
- One clear focal point, high contrast, readable at mobile size.
- 0–4 bold words max; complement the title instead of repeating it word-for-word.
- Keep text out of the bottom-right corner (duration badge).

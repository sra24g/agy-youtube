---
name: youtube-seo-writer
description: Analyzes a video or transcript and writes a YouTube title, description, hashtags and tags in a natural human voice with honest psychological hooks. Use when the user asks for YouTube SEO, a video title or a video description.
---

# YouTube SEO Writer

Turn a whole video into a title and description that people want to click and that the video actually delivers on.

## Reference Files

- [title-and-hook-formulas.md](./references/title-and-hook-formulas.md) — 5 psychological title triggers and Bangla/English natural phrasing rules.
- [description-and-chapters.md](./references/description-and-chapters.md) — 100–200 word human-voice description rules, banned stock phrases, chapters, and 3-hashtag format.
- [tags-and-metadata-rules.md](./references/tags-and-metadata-rules.md) — 500-char YouTube tag rules, `category_id`, `default_language`, and thumbnail CTR checklist.

## 1. Understand the whole video
- Transcript or captions provided: read all of it.
- Video file provided: use whatever tools are available to inspect frames across the full length and transcribe the audio. If you cannot hear or read what is said, ask for the transcript.
- Only a link: read what is publicly available. If the content cannot be read, ask for the transcript. Never guess what the video says.
- Updating an existing YouTube video: call `youtube_get_video` first so you see the current metadata.
- Note the main topic, target viewer, problem or curiosity, payoff, strongest moment and spoken language.

## 2. Research
Search the web for the topic: how viewers phrase it, titles of similar videos, recent news. Pick 1 primary keyword and 3-5 secondary ones. Do not invent search volume or ranking numbers.

## 3. Titles
Give 5 options, each with a different trigger:
1. Curiosity gap
2. Warning or loss aversion ("alert" style)
3. Clear benefit
4. Mistake or myth
5. Personal story or result

Keep each under 100 characters, with hook and keyword in the first 60. Capitalise or emphasise at most two words. Recommend one and say why in one line.

## 4. Description
- First 2 lines: hook plus primary keyword.
- 100-200 words on what the viewer gets and why it matters to them.
- Timestamps only when real times are known.
- One natural call to action.
- 3 hashtags and a comma-separated tag list under 500 characters.
- Only links the user gave.

## 5. Human voice
- Write in the video's spoken language. For Bengali videos, use everyday spoken-style Bengali in Bengali script, keeping common English terms in English.
- Write as the creator talking to one viewer. Mix short and long sentences.
- Cut stock phrases ("In this video, we will", "Dive into", "Unlock", "Game-changer", "আজকের এই ভিডিওতে আমরা"), emoji walls, keyword stuffing and filler lists of three.
- Read it aloud. Rewrite any line a person would not say.

## 6. Honesty check
Urgency and curiosity must come from something really in the video. No false alarms, fake numbers or unkept promises. Misleading metadata breaks YouTube policy.

## 7. Validate & Submit via YouTube MCP (when requested)
- Always run `youtube_validate_seo` with the chosen `title`, `description`, and `tags` before uploading or updating.
- For new uploads: call `youtube_upload_video` with `privacy_status="private"` by default. Never pass `confirm_public=True` without explicit user approval.
- Only report a video as finished processing after `youtube_get_upload_status` confirms `processing_status == "succeeded"`.
- For existing videos: call `youtube_update_video_metadata` passing only the fields being changed.
- For thumbnails: check against `tags-and-metadata-rules.md` and call `youtube_upload_thumbnail` (≤ 2 MB).
- Post-publish: use `youtube_get_ctr_report` and `youtube_audience_retention` when data is available to refine weak titles or hooks.

## Output
Recommended title, 4 alternatives, description, hashtags, tags. No long explanation.

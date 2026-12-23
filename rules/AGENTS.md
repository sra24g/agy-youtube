# YouTube MCP safety rules

- Always keep video uploads `private` by default.
- Never pass `confirm_public=True` or set `privacy_status="public"` on `youtube_upload_video` or `youtube_update_video_metadata` without explicit user approval in the current conversation.
- Never claim a video finished processing unless `processingStatus` is confirmed as `"succeeded"`.
- Generate video titles (<= 100 chars), descriptions (<= 5,000 chars), and tags (<= 500 chars total) yourself, then run `youtube_validate_seo` before submitting.
- Never read, display, or log contents of `client_secret.json` or `token.dpapi`.

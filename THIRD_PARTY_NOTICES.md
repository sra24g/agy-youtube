# Third-Party Notices

This plugin reuses and adapts selected modules from the following MIT-licensed open-source repositories.

---

## 1. pauling-ai/youtube-mcp-server
- Repository: https://github.com/pauling-ai/youtube-mcp-server
- Reused/adapted components:
  - OAuth 2.0 `InstalledAppFlow` structure and scope-coverage validation (`auth.py`)
  - Client-side quota tracker (`quota.py`)
  - ISO 8601 duration parser and video summary formatting (`formatting.py`)
  - Resumable upload, partial video metadata update, thumbnail upload (`tools/upload_seo.py`)
  - Paginated uploads listing and channel overview (`tools/channel_data.py`)
  - YouTube Analytics query helper and retention curve query (`tools/analytics.py`)
  - YouTube Reporting API job/report retrieval pattern (`tools/analytics.py`)

```
MIT License

Copyright (c) 2026 Pauling Inc.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

## 2. hygef-v4/youtube-studio-mcp
- Repository: https://github.com/hygef-v4/youtube-studio-mcp
- Reused/adapted concepts & metrics:
  - `averageViewPercentage` channel/video analytics metric selection
  - Channel & video `status` retrieval pattern
  - Zero-extra-dependency `unittest` testing convention

```
MIT License

Copyright (c) 2026 hygef-v4

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

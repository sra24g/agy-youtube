"""YouTube MCP Server — FastMCP STDIO entry point.

Entry point structure adapted from pauling-ai/youtube-mcp-server
(MIT License, Copyright (c) 2026 Pauling Inc.).
Registers ONLY Auth + 3 approved modules: Upload & SEO, Channel Data, Channel Analytics.
"""

from __future__ import annotations

from youtube_mcp.app import auth, mcp, quota


@mcp.tool()
def youtube_auth() -> dict:
    """Run one-time Google OAuth 2.0 Desktop consent and save DPAPI-encrypted token."""
    try:
        auth.authenticate(interactive=True)
        return {"status": "authenticated", "detail": auth.status()}
    except Exception as exc:
        return {"status": "error", "detail": str(exc)}


@mcp.tool()
def youtube_auth_status() -> dict:
    """Check OAuth status, encryption mode, scope coverage, and daily quota usage."""
    return {
        "auth": auth.status(),
        "quota": quota.status(),
    }


# Register the 3 approved modules only.
from youtube_mcp.tools import analytics  # noqa: E402, F401
from youtube_mcp.tools import channel_data  # noqa: E402, F401
from youtube_mcp.tools import upload_seo  # noqa: E402, F401


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()

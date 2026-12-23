"""Shared FastMCP, OAuth, and quota singletons (avoids python -m __main__ double-import)."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from youtube_mcp.auth import YouTubeAuth
from youtube_mcp.quota import QuotaTracker

mcp = FastMCP(
    "YouTube MCP",
    instructions=(
        "Minimal YouTube MCP server with three modules: "
        "Video Upload & SEO, Channel Data, and Channel Analytics (including Reporting API CTR). "
        "Uploads stay private by default; confirm_public=True requires explicit user approval."
    ),
)

auth = YouTubeAuth()
quota = QuotaTracker()

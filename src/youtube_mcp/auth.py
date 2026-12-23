"""OAuth 2.0 Desktop authentication with native Windows DPAPI token encryption.

Adapted from pauling-ai/youtube-mcp-server (MIT License, Copyright (c) 2026 Pauling Inc.)
with minimal scopes, external config directory, ACL restriction, and Windows DPAPI
encryption using Python's built-in ctypes library (zero extra dependencies).
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import json
import os
import subprocess
import sys
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# Minimal OAuth scopes for the 3 approved modules:
# - youtube: channel read, private/unlisted video status, metadata & thumbnail updates
# - youtube.upload: resumable MP4 video uploads
# - yt-analytics.readonly: YouTube Analytics API v2 & YouTube Reporting API (reach/CTR)
SCOPES = [
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]

TOKEN_FILE = "token.dpapi"
_CRYPTPROTECT_UI_FORBIDDEN = 0x01


def _default_config_dir() -> Path:
    """Return an OS-appropriate user-private directory outside any repository."""
    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / "youtube-mcp"
    return Path.home() / ".youtube-mcp"


class _DataBlob(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def _dpapi_protect(plaintext: bytes) -> bytes:
    """Encrypt bytes with Windows DPAPI bound to the current user account."""
    if sys.platform != "win32":
        raise RuntimeError(
            "Native Windows DPAPI encryption is only available on Windows."
        )
    if not plaintext:
        raise ValueError("Cannot encrypt empty token payload.")

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    in_buf = ctypes.create_string_buffer(plaintext, len(plaintext))
    blob_in = _DataBlob(
        cbData=len(plaintext),
        pbData=ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_char)),
    )
    blob_out = _DataBlob()

    ok = crypt32.CryptProtectData(
        ctypes.byref(blob_in),
        "antigravity-youtube-mcp-oauth-token",
        None,
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(blob_out),
    )
    if not ok:
        raise OSError(ctypes.GetLastError(), "DPAPI CryptProtectData failed.")

    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        if blob_out.pbData:
            kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))


def _dpapi_unprotect(ciphertext: bytes) -> bytes:
    """Decrypt Windows DPAPI bytes bound to the current user account."""
    if sys.platform != "win32":
        raise RuntimeError(
            "Native Windows DPAPI decryption is only available on Windows."
        )
    if not ciphertext:
        raise ValueError("Cannot decrypt empty token payload.")

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    in_buf = ctypes.create_string_buffer(ciphertext, len(ciphertext))
    blob_in = _DataBlob(
        cbData=len(ciphertext),
        pbData=ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_char)),
    )
    blob_out = _DataBlob()

    ok = crypt32.CryptUnprotectData(
        ctypes.byref(blob_in),
        None,
        None,
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(blob_out),
    )
    if not ok:
        raise OSError(ctypes.GetLastError(), "DPAPI CryptUnprotectData failed.")

    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        if blob_out.pbData:
            kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))


def _restrict_windows_acl(path: Path, *, is_dir: bool) -> None:
    """Restrict file or directory NTFS permissions to the current Windows user."""
    if sys.platform != "win32":
        return
    username = os.environ.get("USERNAME")
    domain = os.environ.get("USERDOMAIN")
    if not username:
        return
    principal = f"{domain}\\{username}" if domain else username
    grant = f"{principal}:(OI)(CI)F" if is_dir else f"{principal}:F"
    try:
        subprocess.run(
            ["icacls", str(path), "/inheritance:r", "/grant:r", grant],
            check=False,
            capture_output=True,
            timeout=10,
        )
    except OSError:
        # DPAPI encryption already protects the token contents even if icacls is unavailable.
        pass


class AuthError(Exception):
    """Raised when OAuth authentication or credential loading fails."""


class YouTubeAuth:
    """Manages DPAPI-encrypted OAuth 2.0 Desktop credentials and Google API clients."""

    def __init__(
        self,
        client_secret_path: str | Path | None = None,
        config_dir: str | Path | None = None,
    ) -> None:
        env_dir = os.environ.get("YOUTUBE_MCP_CONFIG_DIR")
        if config_dir:
            self.config_dir = Path(config_dir).expanduser()
        elif env_dir:
            self.config_dir = Path(env_dir).expanduser()
        else:
            self.config_dir = _default_config_dir()

        self.token_path = self.config_dir / TOKEN_FILE
        self._credentials: Credentials | None = None

        if client_secret_path:
            self.client_secret_path = Path(client_secret_path).expanduser()
        else:
            env_secret = os.environ.get("YOUTUBE_MCP_CLIENT_SECRET")
            self.client_secret_path = (
                Path(env_secret).expanduser()
                if env_secret
                else self.config_dir / "client_secret.json"
            )

    def _load_token(self) -> Credentials | None:
        """Load and decrypt saved credentials from the DPAPI token file."""
        if not self.token_path.exists():
            return None
        try:
            encrypted = self.token_path.read_bytes()
            decrypted = _dpapi_unprotect(encrypted).decode("utf-8")
            info = json.loads(decrypted)
            # Omit scopes= so google-auth preserves the actually granted scopes in info.
            return Credentials.from_authorized_user_info(info)
        except Exception:
            return None

    def _save_token(self, creds: Credentials) -> None:
        """Encrypt and save credentials to disk with user-only access."""
        self.config_dir.mkdir(parents=True, exist_ok=True)
        _restrict_windows_acl(self.config_dir, is_dir=True)
        payload = creds.to_json().encode("utf-8")
        encrypted = _dpapi_protect(payload)
        self.token_path.write_bytes(encrypted)
        _restrict_windows_acl(self.token_path, is_dir=False)

    @staticmethod
    def _has_required_scopes(creds: Credentials | None) -> bool:
        """Return True only when cached credentials cover all required SCOPES."""
        if creds is None:
            return False
        granted = set(creds.scopes or [])
        return set(SCOPES).issubset(granted)

    def _invalidate_token_file(self) -> None:
        """Remove stale or under-scoped token file."""
        try:
            self.token_path.unlink(missing_ok=True)
        except OSError:
            pass

    def authenticate(self, *, interactive: bool = True) -> Credentials:
        """Return valid credentials, refreshing or running Desktop OAuth if needed."""
        creds = self._load_token()

        if creds and creds.valid and self._has_required_scopes(creds):
            self._credentials = creds
            return creds

        if creds and creds.expired and creds.refresh_token and self._has_required_scopes(creds):
            try:
                creds.refresh(Request())
                self._save_token(creds)
                self._credentials = creds
                return creds
            except Exception:
                # Fall through to re-auth if refresh fails.
                pass

        if creds is not None and not self._has_required_scopes(creds):
            self._invalidate_token_file()

        if not interactive:
            raise AuthError(
                "No valid OAuth token found. Run youtube_auth first to authorize in your browser."
            )

        if not self.client_secret_path.exists():
            raise AuthError(
                f"client_secret.json not found at {self.client_secret_path}. "
                "Create a Desktop app OAuth client in Google Cloud Console and place it there, "
                "or set YOUTUBE_MCP_CLIENT_SECRET."
            )

        try:
            flow = InstalledAppFlow.from_client_secrets_file(
                str(self.client_secret_path), SCOPES
            )
            creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
            self._save_token(creds)
            self._credentials = creds
            return creds
        except Exception as exc:
            raise AuthError(f"OAuth flow failed: {exc}") from exc

    @property
    def credentials(self) -> Credentials:
        """Return current valid credentials, refreshing silently or prompting if needed."""
        if self._credentials and self._credentials.valid and self._has_required_scopes(self._credentials):
            return self._credentials
        return self.authenticate(interactive=True)

    def build_youtube_service(self):
        """Build an official YouTube Data API v3 service client."""
        return build("youtube", "v3", credentials=self.credentials, cache_discovery=False)

    def build_youtube_analytics_service(self):
        """Build an official YouTube Analytics API v2 service client."""
        return build("youtubeAnalytics", "v2", credentials=self.credentials, cache_discovery=False)

    def build_youtube_reporting_service(self):
        """Build an official YouTube Reporting API v1 service client."""
        return build("youtubereporting", "v1", credentials=self.credentials, cache_discovery=False)

    def status(self) -> dict:
        """Return safe authentication status without exposing secrets or tokens."""
        creds = self._load_token()
        if creds and creds.valid and self._has_required_scopes(creds):
            return {
                "authenticated": True,
                "expired": False,
                "scopes_ok": True,
                "scopes": list(creds.scopes or []),
                "storage": "windows_dpapi",
                "token_path": str(self.token_path),
                "client_secret_exists": self.client_secret_path.exists(),
            }
        if creds and creds.expired:
            return {
                "authenticated": False,
                "expired": True,
                "has_refresh_token": bool(creds.refresh_token),
                "scopes_ok": self._has_required_scopes(creds),
                "storage": "windows_dpapi",
                "token_path": str(self.token_path),
                "client_secret_exists": self.client_secret_path.exists(),
            }
        return {
            "authenticated": False,
            "expired": False,
            "scopes_ok": False,
            "token_exists": self.token_path.exists(),
            "storage": "windows_dpapi",
            "token_path": str(self.token_path),
            "client_secret_exists": self.client_secret_path.exists(),
            "client_secret_path": str(self.client_secret_path),
        }


if __name__ == "__main__":
    auth = YouTubeAuth()
    auth.authenticate(interactive=True)
    print(json.dumps(auth.status(), indent=2))

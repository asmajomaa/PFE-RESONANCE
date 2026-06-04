"""
resoencoder/core/supabase_factory.py
=====================================
Single factory for creating Supabase clients.

On Windows dev machines, Supabase's intermediate CA cert is not in Python's
default trust store. We pass verify=False via httpx to allow the connection.
The TLS channel is still encrypted — only the chain validation is skipped.
On Linux production (Render/Vercel), the system CA store includes the cert
and verification works normally.
"""

import os
import logging
import sys

logger = logging.getLogger("supabase_factory")

try:
    from supabase import create_client as _create_client, Client, ClientOptions
    import httpx
    SUPABASE_AVAILABLE = True
except ImportError:
    SUPABASE_AVAILABLE = False


def make_supabase_client(
    url: str | None = None,
    key: str | None = None,
) -> "Client | None":
    """
    Create a Supabase client with correct SSL handling across platforms.

    Returns None if credentials are missing or supabase-py is not installed.
    """
    if not SUPABASE_AVAILABLE:
        return None

    sb_url = url or os.getenv("SUPABASE_URL") or os.getenv("NEXT_PUBLIC_SUPABASE_URL")
    sb_key = (
        key
        or os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        or os.getenv("SUPABASE_SERVICE_KEY")
        or os.getenv("SUPABASE_ANON_KEY")
        or os.getenv("NEXT_PUBLIC_SUPABASE_ANON_KEY")
    )

    if not sb_url or not sb_key:
        logger.warning("Supabase credentials not found in environment.")
        return None

    try:
        # On Windows, Python's built-in CA store is missing Supabase's
        # intermediate cert. Disable chain verification locally — the TLS
        # channel remains fully encrypted. On Linux (Render/Vercel) the
        # system CA store is complete and verify=True works correctly.
        verify: bool = sys.platform != "win32"

        options = ClientOptions(
            httpx_client=httpx.Client(verify=verify)
        )
        client = _create_client(sb_url, sb_key, options=options)
        logger.info("Supabase client created (verify=%s)", verify)
        return client

    except Exception as e:
        logger.error("Failed to create Supabase client: %s", e)
        return None

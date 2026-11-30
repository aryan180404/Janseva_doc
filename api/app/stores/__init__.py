"""Storage chosen by environment. A configured-but-failing Supabase never falls back to local."""
from __future__ import annotations

from ..config import Settings
from .base import Store, StoreError
from .local import LocalStore
from .supabase import SupabaseStore

__all__ = ["LocalStore", "Store", "StoreError", "SupabaseStore", "build_store", "storage_name"]


def storage_name(settings: Settings) -> str:
    return "supabase" if settings.use_supabase else "local"


def build_store(settings: Settings) -> Store:
    if settings.use_supabase:
        return SupabaseStore(settings.supabase_url, settings.supabase_key)
    if settings.serverless:
        raise StoreError("SUPABASE_URL and SUPABASE_SECRET_KEY are needed here; local files would be lost")
    return LocalStore(settings.data_dir)

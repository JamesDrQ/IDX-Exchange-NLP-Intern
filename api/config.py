"""API-only configuration. Never load .env or store database secrets here."""
import os
from ipaddress import ip_network
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.2.0"


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    database_enabled: bool = False
    database_required: bool = False
    result_limit: int = Field(default=20, ge=1, le=100)
    max_body_bytes: int = Field(default=262144, ge=1024, le=1048576)
    inference_concurrency: int = Field(default=4, ge=1, le=32)
    cache_enabled: bool = True
    cache_ttl: int = Field(default=300, ge=1, le=86400)
    cache_max_entries: int = Field(default=1024, ge=1, le=100000)
    cache_max_bytes: int = Field(default=33554432, ge=1, le=1073741824)
    cache_max_entry_bytes: int = Field(default=1048576, ge=1, le=16777216)
    rate_max_ips: int = Field(default=10000, ge=1, le=1000000)
    rate_idle_seconds: int = Field(default=60, ge=1, le=3600)
    trusted_proxies: tuple[str, ...] = ()

    @model_validator(mode="after")
    def database_policy(self):
        if self.database_required and not self.database_enabled:
            raise ValueError("A required database must be enabled")
        for network in self.trusted_proxies:
            ip_network(network, strict=False)
        return self

    @classmethod
    def from_env(cls):
        def boolean(name, default="false"):
            value = os.getenv(name, default).lower()
            if value not in {"true", "false", "1", "0"}:
                raise ValueError("Invalid API boolean configuration")
            return value in {"true", "1"}

        try:
            return cls(
                database_enabled=boolean("API_ENABLE_DATABASE"),
                database_required=boolean("API_REQUIRE_DATABASE"),
                result_limit=int(os.getenv("API_RESULT_LIMIT", "20")),
                max_body_bytes=int(os.getenv("API_MAX_BODY_BYTES", "262144")),
                inference_concurrency=int(os.getenv("API_INFERENCE_CONCURRENCY", "4")),
                cache_enabled=boolean("API_CACHE_ENABLED", "true"),
                cache_ttl=int(os.getenv("API_CACHE_TTL", "300")),
                cache_max_entries=int(os.getenv("API_CACHE_MAX_ENTRIES", "1024")),
                cache_max_bytes=int(os.getenv("API_CACHE_MAX_BYTES", "33554432")),
                cache_max_entry_bytes=int(os.getenv("API_CACHE_MAX_ENTRY_BYTES", "1048576")),
                rate_max_ips=int(os.getenv("API_RATE_MAX_IPS", "10000")),
                rate_idle_seconds=int(os.getenv("API_RATE_IDLE_SECONDS", "60")),
                trusted_proxies=tuple(x.strip() for x in os.getenv("API_TRUSTED_PROXIES", "").split(",") if x.strip()),
            )
        except (ValueError, TypeError):
            raise ValueError("Invalid API configuration; check documented settings") from None

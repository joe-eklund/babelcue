"""Settings, read from environment variables (see .env.example)."""

from fnmatch import fnmatchcase
from functools import lru_cache
from typing import Literal
from zoneinfo import available_timezones

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

from app.classify.languages import normalize

DEFAULT_EXTENSIONS = "mkv,mp4,m4v,mov,avi,webm,ts,m2ts,wmv,mpg,mpeg"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    database_url: str = "postgresql://babelcue:babelcue@localhost:5432/babelcue"
    media_paths: str = "/media"
    video_extensions: str = DEFAULT_EXTENSIONS
    ignore_patterns: str = "*-trailer.*"
    my_languages: str = "en"
    prefer_original_audio: bool = False
    storage_profile: Literal["local", "network"] = "local"
    scan_interval_minutes: int = Field(360, ge=0)
    count_packets_enabled: bool = True
    count_packets_timeout_seconds: int = Field(1800, gt=0)
    give_way: bool = True

    # None means "use the storage profile's default" (see the properties below).
    probe_concurrency: int | None = Field(None, ge=1, le=64)
    probe_timeout_seconds: int | None = Field(None, gt=0)

    job_lease_seconds: int = Field(60, ge=5)
    job_max_attempts: int = Field(5, ge=1)

    # Classification thresholds.
    forced_max_ratio: float = Field(0.15, gt=0, lt=1)
    forced_min_frames: int = Field(3, ge=1)
    forced_min_bytes: int = Field(100, ge=1)

    tz: str = ""  # empty: the time zone of each browser

    # Set when the image is built (see Dockerfile), not by users.
    babelcue_version: str = ""  # such as 2026.12.0, or edge
    babelcue_revision: str = ""

    static_dir: str = "frontend/dist"
    ffprobe_path: str = "ffprobe"

    @field_validator(
        "probe_concurrency", "probe_timeout_seconds", mode="before"
    )
    @classmethod
    def _blank_is_default(cls, value):
        # Compose passes unset optional variables through as empty strings.
        return None if value == "" else value

    @field_validator("my_languages")
    @classmethod
    def _known_languages(cls, value: str) -> str:
        codes = []
        for name in filter(None, (part.strip() for part in value.split(","))):
            if not (code := normalize(name)):
                raise ValueError(f"'{name}' is not a language code such as 'en'")
            codes.append(code)
        return ",".join(dict.fromkeys(codes)) or "en"

    @field_validator("tz")
    @classmethod
    def _known_time_zone(cls, value: str) -> str:
        value = value.strip()
        if value and value not in available_timezones():
            raise ValueError(f"'{value}' is not a time zone such as 'America/Los_Angeles'")
        return value

    @property
    def languages(self) -> list[str]:
        return self.my_languages.split(",")

    @property
    def is_network(self) -> bool:
        return self.storage_profile == "network"

    @property
    def effective_probe_concurrency(self) -> int:
        return self.probe_concurrency or (2 if self.is_network else 4)

    @property
    def effective_probe_timeout(self) -> int:
        return self.probe_timeout_seconds or (180 if self.is_network else 60)

    def count_packets_timeout(self, size: int) -> float:
        """Giving way to other programs takes time, so only an average below 0.2 MB per
        second counts as stuck."""
        return self.count_packets_timeout_seconds + size / 200_000

    @property
    def roots(self) -> list[str]:
        paths = (p.strip() for p in self.media_paths.split(","))
        return list(dict.fromkeys(p.rstrip("/") or "/" for p in paths if p))

    @property
    def extensions(self) -> frozenset[str]:
        parts = (e.strip().lower().lstrip(".") for e in self.video_extensions.split(","))
        return frozenset("." + e for e in parts if e)

    @property
    def ignored_names(self) -> list[str]:
        return [p.strip().lower() for p in self.ignore_patterns.split(",") if p.strip()]

    def is_ignored(self, name: str) -> bool:
        """Whether to skip a file or folder with this name."""
        return any(fnmatchcase(name.lower(), p) for p in self.ignored_names)

    @property
    def sqlalchemy_url(self) -> str:
        """DATABASE_URL with the psycopg 3 driver selected."""
        url = make_url(self.database_url)
        if url.drivername in ("postgres", "postgresql"):
            url = url.set(drivername="postgresql+psycopg")
        return url.render_as_string(hide_password=False)

    @property
    def rules_version(self) -> str:
        """Changes whenever stored classifications need recomputing."""
        from app.classify.rules import LOGIC_VERSION

        return (
            f"{LOGIC_VERSION}:{self.my_languages}:{self.prefer_original_audio}:"
            f"{self.forced_max_ratio}:{self.forced_min_frames}:{self.forced_min_bytes}"
        )

    def public_view(self) -> dict:
        """Effective configuration for the settings page, without secrets."""
        return {
            "DATABASE_URL": make_url(self.database_url).render_as_string(hide_password=True),
            "MEDIA_PATHS": self.roots,
            "MY_LANGUAGES": self.languages,
            "PREFER_ORIGINAL_AUDIO": self.prefer_original_audio,
            "VIDEO_EXTENSIONS": sorted(self.extensions),
            "IGNORE_PATTERNS": self.ignored_names,
            "STORAGE_PROFILE": self.storage_profile,
            "PROBE_CONCURRENCY": self.effective_probe_concurrency,
            "PROBE_TIMEOUT_SECONDS": self.effective_probe_timeout,
            "SCAN_INTERVAL_MINUTES": self.scan_interval_minutes,
            "TZ": self.tz or "Not set: your browser's time zone",
            "COUNT_PACKETS_ENABLED": self.count_packets_enabled,
            "GIVE_WAY": self.give_way,
            "COUNT_PACKETS_TIMEOUT_SECONDS": self.count_packets_timeout_seconds,
            "JOB_LEASE_SECONDS": self.job_lease_seconds,
            "JOB_MAX_ATTEMPTS": self.job_max_attempts,
            "FORCED_MAX_RATIO": self.forced_max_ratio,
            "FORCED_MIN_FRAMES": self.forced_min_frames,
            "FORCED_MIN_BYTES": self.forced_min_bytes,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()

"""Configuration comes from environment variables only: no credentials live in the code."""
import os


class ConfigError(RuntimeError):
    pass


def load_config():
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise ConfigError(
            "DATABASE_URL is not set. Example: postgresql://user:password@localhost:5432/tracker"
        )
    return {
        "DATABASE_URL": url,
        # Trainees whose attendance rate is below this percentage are flagged in reports.
        "ATTENDANCE_THRESHOLD": int(os.environ.get("ATTENDANCE_THRESHOLD", "75")),
        "MAX_CONTENT_LENGTH": 1024 * 1024,  # 1 MB upload limit for CSV import
    }

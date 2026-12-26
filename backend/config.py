"""All settings come from environment variables (or a local .env file)."""
import os
from dataclasses import dataclass
from pathlib import Path


def load_env_file(path: Path = Path(".env")) -> None:
    if path.exists():
        for line in path.read_text().splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.lstrip().startswith("#"):
                os.environ.setdefault(key.strip(), value.strip())


@dataclass(frozen=True)
class Settings:
    db_path: str = "ndr.db"
    tms_base_url: str = "https://em6eedf3kv.ap-south-1.awsapprunner.com"
    tms_api_key: str = ""
    eval_hooks: bool = False
    auto_contact: bool = False
    auto_contact_max_age_minutes: int = 120
    reminder_minutes: int = 45
    demo_reminder_minutes: int = 2
    opt_out_scope: str = "awb"          # "phone" in production: sandbox test NDRs all share one phone
    llm_provider: str = "none"          # none | gemini | anthropic
    llm_model: str = ""
    llm_api_key: str = ""
    llm_daily_cap: int = 2000
    llm_timeout: float = 8.0            # seconds to wait before going on with the rules alone
    llm_input_price: float = 0.0        # USD per million tokens
    llm_output_price: float = 0.0
    usd_to_inr: float = 90.0
    demo_login: bool = True
    desk_password: str = "demo-desk-2026"
    admin_password: str = "demo-admin-2026"
    cookie_secure: bool = False
    run_worker: bool = True
    render: bool = False                # Render sets RENDER=true on its servers

    @classmethod
    def from_env(cls) -> "Settings":
        load_env_file()
        values = {}
        for name, field in cls.__dataclass_fields__.items():
            raw = os.environ.get(name.upper())
            if raw is None or raw == "":
                continue
            kind = type(field.default)
            values[name] = raw.lower() in ("1", "true", "yes") if kind is bool else kind(raw)
        return cls(**values)

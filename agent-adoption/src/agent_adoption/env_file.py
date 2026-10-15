"""Load secrets from the project's `.env` (gitignored) into the environment.

Keys such as SERPAPI_API_KEY and ANTHROPIC_API_KEY stay out of the shell
profile and out of git: they live in `agent-adoption/.env` and are read only
when this project runs. Values already set in the shell win over the file.
Template: `.env.example`.
"""

from pathlib import Path

from dotenv import load_dotenv

DEFAULT_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def load_env_file(path: Path) -> bool:
    """True when the file existed and was read."""
    if not path.is_file():
        return False
    return load_dotenv(path, override=False)

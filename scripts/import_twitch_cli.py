"""Prebacuje Twitch kredencijale iz Twitch CLI-ja u .env.

Twitch CLI vec cuva Client ID, Client Secret, access token i refresh token
posle komandi 'twitch configure' i 'twitch token -u'. Ovaj skript ih samo
prepise u .env, da ne moras rucno.

Pokretanje (iz foldera projekta):
    .venv\\Scripts\\python.exe scripts\\import_twitch_cli.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from config import REPO_ROOT, update_env  # noqa: E402
from twitch_api import TOKEN_COMMAND  # noqa: E402

CLI_PATHS = [
    Path(os.environ.get("APPDATA", "")) / "twitch-cli" / ".twitch-cli.env",
    Path.home() / ".config" / "twitch-cli" / ".twitch-cli.env",
]

# Ime u Twitch CLI fajlu -> ime u nasem .env
MAPPING = {
    "CLIENTID": "TWITCH_CLIENT_ID",
    "CLIENTSECRET": "TWITCH_CLIENT_SECRET",
    "ACCESSTOKEN": "TWITCH_BOT_TOKEN",
    "REFRESHTOKEN": "TWITCH_REFRESH_TOKEN",
}


def read_cli_env() -> tuple[Path, dict[str, str]]:
    for path in CLI_PATHS:
        if path.is_file():
            values = {}
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    values[key.strip()] = value.strip()
            return path, values
    raise SystemExit(
        "Nisam nasao Twitch CLI podesavanja. Pokreni prvo:\n"
        "  twitch configure\n"
        f"  {TOKEN_COMMAND}"
    )


def main() -> None:
    path, cli_values = read_cli_env()
    print(f"Citam: {path}")

    updates = {}
    missing = []
    for cli_key, env_key in MAPPING.items():
        value = cli_values.get(cli_key, "")
        if value:
            updates[env_key] = value
        else:
            missing.append(cli_key)

    if missing:
        print("Nema u Twitch CLI fajlu:", ", ".join(missing))
    if not updates:
        raise SystemExit("Nema sta da se prenese.")

    update_env(updates)
    print(f"\nUpisano u {REPO_ROOT / '.env'}:")
    for key in updates:
        print(f"  {key}")
    print("\nSada token moze sam da se osvezava - vise ga ne generises rucno.")


if __name__ == "__main__":
    main()

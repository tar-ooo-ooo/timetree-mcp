import json
import os
import sys
from pathlib import Path


def credentials_path() -> Path:
    if sys.platform == "win32":
        config_dir = Path(os.getenv("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        config_dir = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
    return config_dir / "timetree-mcp" / "credentials.json"


def load_credentials() -> tuple[str, str, str]:
    path = credentials_path()
    try:
        values = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return "", "", ""
    except (OSError, json.JSONDecodeError):
        raise ValueError("本機 TimeTree 憑證檔無法讀取；請執行 `timetree-mcp-setup --reset`。") from None
    if not isinstance(values, dict):
        raise ValueError("本機 TimeTree 憑證檔格式錯誤；請執行 `timetree-mcp-setup --reset`。")
    email, password = values.get("email"), values.get("password")
    session_cookie = values.get("session_cookie", "")
    if not all(isinstance(value, str) for value in (email, password, session_cookie)):
        raise ValueError("本機 TimeTree 憑證檔格式錯誤；請執行 `timetree-mcp-setup --reset`。")
    return email, password, session_cookie


def save_credentials(email: str, password: str, session_cookie: str = "") -> Path:
    path = credentials_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name != "nt":
        path.parent.chmod(0o700)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(
            {"email": email, "password": password, "session_cookie": session_cookie},
            ensure_ascii=False,
        ) + "\n",
        encoding="utf-8",
    )
    if os.name != "nt":
        temporary.chmod(0o600)
    temporary.replace(path)
    return path

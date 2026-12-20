"""Server-only configuration, generation limits and user-facing errors."""
import os
import re
from collections import deque
from pathlib import Path
from threading import Lock
import time
import tomllib

DEFAULT_MODEL = "gemini-helium"


def settings(secrets=None):
    """Support Community Cloud, process variables and the local project file."""
    if secrets is None:
        path = Path(__file__).parent / ".streamlit" / "secrets.toml"
        secrets = tomllib.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}
    key = (os.environ.get("GEMINI_API_KEY") or secrets.get("GEMINI_API_KEY")
           or os.environ.get("GOOGLE_API_KEY") or secrets.get("GOOGLE_API_KEY") or "")
    model = (os.environ.get("GEMINI_MODEL") or secrets.get("GEMINI_MODEL") or DEFAULT_MODEL)
    if not isinstance(model, str) or not re.fullmatch(r"gemini-[A-Za-z0-9._-]{1,75}", model.strip()):
        raise ValueError("Invalid model name")
    if not isinstance(key, str):
        raise ValueError("Invalid key configuration")
    return key.strip(), model.strip()


def connect(key):
    if not key:
        raise ValueError("Missing Gemini credential")
    from google import genai
    from google.genai import types
    return genai.Client(
        api_key=key, vertexai=False,
        http_options=types.HttpOptions(
            timeout=35000, retry_options=types.HttpRetryOptions(attempts=1)
        )
    )


class BudgetExceeded(Exception):
    pass


class CallBudget:
    """Bound all visitors' requests together in this Python process. No student data stored."""
    def __init__(self, minute=6, day=60):
        self.minute, self.day = minute, day
        self.history = deque()
        self.lock = Lock()

    def charge(self):
        with self.lock:
            now = time.monotonic()
            while self.history and self.history[0] <= now - 86400:
                self.history.popleft()
            if len(self.history) >= self.day:
                raise BudgetExceeded("day")
            if len(self.history) >= self.minute and self.history[-self.minute] > now - 60:
                raise BudgetExceeded("minute")
            self.history.append(now)


def public_message(error):
    # Never interpolate the SDK error. It may contain request or account data.
    if isinstance(error, BudgetExceeded):
        return "網站的模型請求已達每日上限。" if str(error) == "day" else "網站目前請求較多，請等一分鐘再重試。"
    code = getattr(error, "code", None)
    if code in (401,403):
        return "Gemini 授權失敗，請網站管理者檢查金鑰與專案權限。"
    if code == 404:
        return "這個專案無法使用指定模型，請網站管理者檢查模型名稱。"
    if code == 429:
        return "Gemini 暫時沒有可用額度，請稍後重試。"
    if code == 400:
        return "Gemini 拒絕請求，請檢查金鑰、模型及回覆格式設定。"
    if isinstance(error, ValueError):
        return "回覆的格式、原句或判定與題庫不符，本輪暫不計分。"
    return "Gemini 未能完成回覆，請稍後重試。"

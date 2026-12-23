"""Thin wrapper around the Gemini API: auth check, rate limiting, retries."""
import threading
import time

from google import genai
from google.genai import errors, types

from .config import Config


class GeminiAuthError(RuntimeError):
    """Raised when the API key is missing or rejected."""


class GeminiClient:
    def __init__(self, cfg: Config, max_retries: int = 4):
        if not cfg.api_key:
            raise GeminiAuthError(
                "GEMINI_API_KEY is empty. Create a key at https://aistudio.google.com/apikey "
                "and put it in .env (see .env.example)."
            )
        self.model = cfg.model
        self.max_retries = max_retries
        # The "-latest" model aliases are only served on v1beta, not on v1.
        self._client = genai.Client(api_key=cfg.api_key,
                                    http_options=types.HttpOptions(api_version="v1beta"))
        self._min_interval = 60.0 / max(cfg.requests_per_minute, 1)
        self._last_call = 0.0
        self._lock = threading.Lock()

    def _wait_for_slot(self) -> None:
        with self._lock:
            delay = self._last_call + self._min_interval - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self._last_call = time.monotonic()

    def generate(self, contents, config: types.GenerateContentConfig | None = None):
        """Call generate_content with rate limiting and retry on 429/5xx."""
        for attempt in range(self.max_retries + 1):
            self._wait_for_slot()
            try:
                return self._client.models.generate_content(
                    model=self.model, contents=contents, config=config
                )
            except errors.ClientError as e:
                if e.code in (401, 403) or (e.code == 400 and "API key" in str(e)):
                    raise GeminiAuthError(f"Gemini rejected the API key: {e}") from e
                if e.code != 429 or attempt == self.max_retries:
                    raise
            except Exception:  # 5xx, timeouts, dropped connections: all temporary
                if attempt == self.max_retries:
                    raise
            time.sleep(min(2 ** attempt * 5, 60))
        raise RuntimeError("unreachable")

    def check_connection(self) -> str:
        """Send a tiny prompt to verify the key and model work. Returns the reply text."""
        resp = self.generate("Reply with the single word: OK")
        return (resp.text or "").strip()

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent

CATEGORIES = ["meal", "transport", "accommodation", "equipment", "software", "services", "other"]
DECISIONS = ["APPROVED", "REJECTED", "MANUAL_REVIEW"]


@dataclass
class Config:
    api_key: str
    model: str
    requests_per_minute: int
    claims_path: Path
    documents_dir: Path
    policy_path: Path
    output_path: Path
    cache_dir: Path


def load_config(claims: str = "claims.csv", documents: str = "documents",
                output: str = "results.csv") -> Config:
    load_dotenv(ROOT / ".env")
    return Config(
        api_key=os.getenv("GEMINI_API_KEY", ""),
        model=os.getenv("GEMINI_MODEL", "gemini-flash-lite-latest"),
        requests_per_minute=int(os.getenv("REQUESTS_PER_MINUTE", "12")),
        claims_path=ROOT / claims,
        documents_dir=ROOT / documents,
        policy_path=ROOT / "policy.md",
        output_path=ROOT / output,
        cache_dir=ROOT / "cache",
    )

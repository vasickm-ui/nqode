"""AI step: read one PDF with Gemini and return structured facts about it.

The model only extracts facts. Policy decisions are made in rules.py, so they are
deterministic, explainable and testable.
"""
import hashlib
import json
from pathlib import Path
from typing import Literal, Optional

from google.genai import types
from pydantic import BaseModel, Field

from .gemini_client import GeminiClient
from .loader import Claim

# Bump this whenever the prompt or schema changes, so cached answers are not reused.
PROMPT_VERSION = "v1"

Category = Literal["meal", "transport", "accommodation", "equipment", "software", "services", "other"]


class LineItem(BaseModel):
    description: str
    amount: float = Field(description="Line total in the document currency. Negative for credits.")
    category: Category
    is_alcohol: bool = Field(description="True if this line is an alcoholic drink (beer, wine, spirits...).")


class DocumentFacts(BaseModel):
    readable: bool = Field(description="False if the document cannot be read or is not an invoice/receipt.")
    document_type: Literal["invoice", "receipt", "credit_note", "other"]
    vendor: str
    document_number: Optional[str] = None
    document_date: Optional[str] = None
    currency: str = Field(description="ISO currency code of the document total, e.g. EUR, RSD, USD.")
    total_amount: float = Field(description="Grand total in the document currency. Negative for credit notes.")
    total_amount_eur: Optional[float] = Field(
        default=None,
        description="Grand total in EUR, only if the currency is EUR or the document itself states the EUR amount.",
    )
    line_items: list[LineItem]
    transport_type: Literal["public_transport", "taxi", "other_transport", "not_transport"]
    nights: Optional[int] = Field(default=None, description="Number of nights for accommodation, if stated.")
    is_client_meal: bool = Field(description="True if the meal was with a client (from document or claim).")
    client_name: Optional[str] = Field(default=None, description="Client name, only if explicitly stated.")
    business_purpose_clear: bool = Field(description="True if the claim description states a clear business purpose.")
    is_personal_expense: bool = Field(description="True if the expense is clearly personal, not for business.")
    notes: str = Field(description="One short sentence on anything unusual; empty string if nothing.")


PROMPT = """You are an assistant that extracts facts from employee expense documents for Example Ltd.
Read the attached PDF (invoice or receipt) together with the employee's claim below.
Extract the facts exactly as they appear in the document. Do not make policy decisions.

Rules for extraction:
- Give every line item exactly one category: meal, transport, accommodation, equipment, software, services, other.
  Food and drinks in restaurants and cafes are "meal". Train, bus, metro, taxi, flights, fuel are "transport".
  Hotels and apartments are "accommodation". Hardware and devices are "equipment". Licences and
  subscriptions are "software". Consulting, courses, repairs and other paid work are "services".
- If the document has no itemisation, return one line item with the grand total.
- Mark alcoholic drinks with is_alcohol = true.
- Credit notes, refunds and cancellations have negative amounts and document_type "credit_note".
- Use the claim description to judge business purpose, client meals and personal expenses.
- Never invent a client name, document number or EUR amount that is not stated.

Claim:
- employee: {employee}
- submitted_date: {submitted_date}
- claimed amount (EUR): {amount_eur}
- description: {description}

Company expense policy (for context only):
{policy}
"""


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Extractor:
    def __init__(self, client: GeminiClient, policy: str, cache_dir: Path):
        self.client = client
        self.policy = policy
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_path(self, pdf_hash: str, claim: Claim) -> Path:
        key = json.dumps([PROMPT_VERSION, self.client.model, pdf_hash, claim.description, claim.amount_eur])
        return self.cache_dir / f"{hashlib.sha256(key.encode()).hexdigest()[:32]}.json"

    def extract(self, pdf_path: Path, claim: Claim) -> DocumentFacts:
        pdf_bytes = pdf_path.read_bytes()
        cache_file = self._cache_path(hashlib.sha256(pdf_bytes).hexdigest(), claim)
        if cache_file.exists():
            return DocumentFacts.model_validate_json(cache_file.read_text(encoding="utf-8"))

        prompt = PROMPT.format(
            employee=claim.employee,
            submitted_date=claim.submitted_date,
            amount_eur=f"{claim.amount_eur:.2f}",
            description=claim.description,
            policy=self.policy,
        )
        response = self.client.generate(
            [types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf"), prompt],
            config=types.GenerateContentConfig(
                temperature=0,
                response_mime_type="application/json",
                response_schema=DocumentFacts,
            ),
        )
        facts = response.parsed
        if not isinstance(facts, DocumentFacts):
            facts = DocumentFacts.model_validate_json(response.text or "")

        cache_file.write_text(facts.model_dump_json(indent=2), encoding="utf-8")
        return facts

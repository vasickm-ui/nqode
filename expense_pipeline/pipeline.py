"""Orchestration: load inputs, extract facts with AI, apply policy, write results.csv."""
import csv
from collections import defaultdict
from pathlib import Path
from typing import Optional

from .config import Config
from .extractor import DocumentFacts, Extractor, file_sha256
from .gemini_client import GeminiAuthError, GeminiClient
from .loader import Claim, load_claims, load_policy
from .rules import Result, evaluate

RESULT_COLUMNS = ["id", "category", "amount_eur", "decision", "reasoning"]


def _duplicate_groups(keys: dict[str, Optional[str]]) -> dict[str, set[str]]:
    """Map each claim id to the other claim ids that share the same non-empty key."""
    by_key: dict[str, list[str]] = defaultdict(list)
    for claim_id, key in keys.items():
        if key:
            by_key[key].append(claim_id)
    out: dict[str, set[str]] = defaultdict(set)
    for ids in by_key.values():
        if len(ids) > 1:
            for claim_id in ids:
                out[claim_id].update(i for i in ids if i != claim_id)
    return out


def _invoice_key(facts: Optional[DocumentFacts]) -> Optional[str]:
    """Same vendor + document number + total = same invoice, even if the PDF files differ."""
    if not facts or not facts.document_number:
        return None
    return f"{facts.vendor.strip().lower()}|{facts.document_number.strip().lower()}|{facts.total_amount:.2f}"


def run(cfg: Config) -> list[Result]:
    claims = load_claims(cfg.claims_path)
    policy = load_policy(cfg.policy_path)
    print(f"Loaded {len(claims)} claims and the expense policy. Model: {cfg.model}, "
          f"limit {cfg.requests_per_minute} requests/minute.")

    extractor = Extractor(GeminiClient(cfg), policy, cfg.cache_dir)

    facts: dict[str, Optional[DocumentFacts]] = {}
    errors: dict[str, str] = {}
    file_keys: dict[str, Optional[str]] = {}

    for n, claim in enumerate(claims, 1):
        pdf = cfg.documents_dir / claim.document
        print(f"[{n}/{len(claims)}] {claim.id} {claim.document} ... ", end="", flush=True)
        if not pdf.is_file():
            facts[claim.id], errors[claim.id], file_keys[claim.id] = None, "the PDF file is missing", None
            print("missing file")
            continue
        file_keys[claim.id] = file_sha256(pdf)
        try:
            facts[claim.id] = extractor.extract(pdf, claim)
            print("ok")
        except GeminiAuthError:
            raise
        except Exception as e:  # keep going: one bad document must not stop the run
            facts[claim.id], errors[claim.id] = None, f"AI extraction failed: {type(e).__name__}"
            print(f"failed ({e})")

    # Rule 9: duplicates by identical file content, same file name, or same invoice number.
    duplicates: dict[str, set[str]] = defaultdict(set)
    for groups in (
        _duplicate_groups(file_keys),
        _duplicate_groups({c.id: c.document.lower() for c in claims}),
        _duplicate_groups({c.id: _invoice_key(facts.get(c.id)) for c in claims}),
    ):
        for claim_id, others in groups.items():
            duplicates[claim_id] |= others

    results = [
        evaluate(claim, facts.get(claim.id), sorted(duplicates.get(claim.id, ())), errors.get(claim.id))
        for claim in claims
    ]
    write_results(results, cfg.output_path)
    return results


def write_results(results: list[Result], path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(RESULT_COLUMNS)
        for r in results:
            writer.writerow([r.id, r.category, f"{r.amount_eur:.2f}", r.decision, r.reasoning])

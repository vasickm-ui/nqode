"""CLI entry point: python main.py"""
import argparse
import sys
from collections import Counter

from expense_pipeline.config import load_config
from expense_pipeline.gemini_client import GeminiAuthError, GeminiClient
from expense_pipeline.pipeline import run


def main() -> None:
    parser = argparse.ArgumentParser(description="Process expense claims with AI.")
    parser.add_argument("--claims", default="claims.csv")
    parser.add_argument("--documents", default="documents")
    parser.add_argument("--output", default="results.csv")
    parser.add_argument("--check-gemini", action="store_true",
                        help="Only verify the Gemini API key and model, then exit.")
    args = parser.parse_args()

    cfg = load_config(args.claims, args.documents, args.output)
    try:
        if args.check_gemini:
            print(f"Gemini OK ({cfg.model}): {GeminiClient(cfg).check_connection()}")
            return
        results = run(cfg)
    except GeminiAuthError as e:
        sys.exit(f"Error: {e}")

    counts = Counter(r.decision for r in results)
    print(f"\nWrote {len(results)} rows to {cfg.output_path.name}: "
          + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))


if __name__ == "__main__":
    main()

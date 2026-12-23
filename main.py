"""CLI entry point: python main.py"""
import argparse

from expense_pipeline.config import load_config
from expense_pipeline.loader import load_claims, load_policy


def main() -> None:
    parser = argparse.ArgumentParser(description="Process expense claims with AI.")
    parser.add_argument("--claims", default="claims.csv")
    parser.add_argument("--documents", default="documents")
    parser.add_argument("--output", default="results.csv")
    args = parser.parse_args()

    cfg = load_config(args.claims, args.documents, args.output)
    claims = load_claims(cfg.claims_path)
    policy = load_policy(cfg.policy_path)
    print(f"Loaded {len(claims)} claims, policy {len(policy)} chars, model {cfg.model}")
    # TODO: AI extraction -> rules -> results.csv


if __name__ == "__main__":
    main()

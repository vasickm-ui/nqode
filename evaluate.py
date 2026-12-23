"""Regression check: run the pipeline on the golden set and compare with the expected results.

Run: python evaluate.py
Exits with code 1 if decision accuracy is below --min-accuracy.
"""
import argparse
import csv
import sys

from expense_pipeline.config import load_config
from expense_pipeline.pipeline import run

GOLDEN = "tests/golden"


def read(path) -> dict[str, dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return {row["id"]: row for row in csv.DictReader(f)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare pipeline output with the golden set.")
    parser.add_argument("--min-accuracy", type=float, default=0.0,
                        help="Fail if decision accuracy is below this value (0-1).")
    args = parser.parse_args()

    cfg = load_config(f"{GOLDEN}/claims.csv", f"{GOLDEN}/documents", f"{GOLDEN}/results.csv")
    run(cfg)
    expected, actual = read(f"{GOLDEN}/expected.csv"), read(cfg.output_path)

    fields = {
        "category": lambda e, a: e["category"] == a["category"],
        "amount_eur": lambda e, a: abs(float(e["amount_eur"]) - float(a["amount_eur"])) <= 0.01,
        "decision": lambda e, a: e["decision"] == a["decision"],
    }
    correct = {name: 0 for name in fields}
    print("\nMismatches:")
    for cid, exp in expected.items():
        act = actual[cid]
        wrong = [name for name, ok in fields.items() if not ok(exp, act)]
        for name in fields:
            correct[name] += name not in wrong
        if wrong:
            diffs = ", ".join(f"{n}: expected {exp[n]}, got {act[n]}" for n in wrong)
            print(f"  {cid} ({exp['case']}): {diffs}\n      reasoning: {act['reasoning']}")

    total = len(expected)
    fully = sum(all(ok(expected[c], actual[c]) for ok in fields.values()) for c in expected)
    print("\nAccuracy:")
    for name, n in correct.items():
        print(f"  {name:<11} {n}/{total} ({n / total:.0%})")
    print(f"  {'all fields':<11} {fully}/{total} ({fully / total:.0%})")

    if correct["decision"] / total < args.min_accuracy:
        sys.exit(f"Decision accuracy below {args.min_accuracy:.0%}")


if __name__ == "__main__":
    main()

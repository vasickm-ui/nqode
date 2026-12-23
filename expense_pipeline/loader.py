import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Claim:
    id: str
    employee: str
    submitted_date: str
    amount_eur: float
    description: str
    document: str


def load_claims(path: Path) -> list[Claim]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [
            Claim(
                id=row["id"].strip(),
                employee=row["employee"].strip(),
                submitted_date=row["submitted_date"].strip(),
                amount_eur=float(row["amount_eur"]),
                description=row["description"].strip(),
                document=row["document"].strip(),
            )
            for row in csv.DictReader(f)
        ]


def load_policy(path: Path) -> str:
    return path.read_text(encoding="utf-8")

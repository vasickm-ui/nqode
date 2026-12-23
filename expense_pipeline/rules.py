"""Deterministic application of the expense policy to the facts extracted by the AI."""
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

from .extractor import DocumentFacts
from .loader import Claim

MEAL_LIMIT = 30.0
CLIENT_MEAL_LIMIT = 80.0
NIGHT_LIMIT = 120.0
PURCHASE_LIMIT = 200.0
AMOUNT_TOLERANCE = 0.01

APPROVED, REJECTED, MANUAL_REVIEW = "APPROVED", "REJECTED", "MANUAL_REVIEW"


@dataclass
class Result:
    id: str
    category: str
    amount_eur: float
    decision: str
    reasoning: str


@dataclass
class Findings:
    """Policy findings for one claim. Rejections win over manual review, which wins over approval."""
    rejections: list[str] = field(default_factory=list)
    reviews: list[str] = field(default_factory=list)
    approvals: list[str] = field(default_factory=list)

    def decide(self) -> tuple[str, str]:
        if self.rejections:
            return REJECTED, " ".join(self.rejections[:2])
        if self.reviews:
            return MANUAL_REVIEW, " ".join(self.reviews[:2])
        return APPROVED, " ".join(self.approvals[:2]) or "Within policy."


def main_category(facts: DocumentFacts) -> str:
    """Category with the largest total amount across line items."""
    totals: dict[str, float] = defaultdict(float)
    for item in facts.line_items:
        totals[item.category] += abs(item.amount)
    if not totals:
        return "other"
    return max(totals, key=totals.get)


def document_amount_eur(facts: DocumentFacts) -> Optional[float]:
    if facts.total_amount_eur is not None:
        return facts.total_amount_eur
    if facts.currency.strip().upper() == "EUR":
        return facts.total_amount
    return None


def fmt(amount: float) -> str:
    return f"{amount:.2f} EUR"


def evaluate(claim: Claim, facts: Optional[DocumentFacts], duplicate_of: list[str],
             error: Optional[str] = None) -> Result:
    """Apply the policy to one claim. `duplicate_of` lists other claim ids with the same document."""
    if facts is None or not facts.readable:
        reason = error or (facts.notes if facts else "") or "the document could not be read"
        return Result(claim.id, "other", round(claim.amount_eur, 2), MANUAL_REVIEW,
                      f"The document could not be processed automatically ({reason}). "
                      f"Reviewer should check the PDF '{claim.document}' by hand.")

    category = main_category(facts)
    doc_eur = document_amount_eur(facts)
    amount = round(doc_eur if doc_eur is not None else claim.amount_eur, 2)
    f = Findings()

    # Rules 9, 10, 8: integrity checks that need a human.
    if duplicate_of:
        f.reviews.append(f"The same document was also submitted in claim(s) {', '.join(duplicate_of)}; "
                         "reviewer should check that it is not reimbursed twice.")
    if facts.document_type == "credit_note" or facts.total_amount < 0:
        f.reviews.append(f"The document is a credit note with a negative amount ({fmt(amount)}); "
                         "reviewer should check which original expense it refers to.")
    if doc_eur is None:
        f.reviews.append(f"The document total is {facts.total_amount:.2f} {facts.currency} with no EUR amount stated; "
                         "reviewer should check the EUR value.")
    elif abs(doc_eur - claim.amount_eur) > AMOUNT_TOLERANCE:
        f.reviews.append(f"The claimed amount ({fmt(claim.amount_eur)}) does not match the document "
                         f"({fmt(doc_eur)}); reviewer should check which amount is correct.")

    # Rules 5, 6, 7: alcohol, personal expenses, business purpose.
    if facts.is_personal_expense:
        f.rejections.append("This is a personal expense, which is not reimbursed.")
    alcohol = sum(abs(i.amount) for i in facts.line_items if i.is_alcohol)
    if alcohol > 0:
        if alcohol >= abs(facts.total_amount) - AMOUNT_TOLERANCE:
            f.rejections.append("The document contains only alcohol, which is not reimbursed.")
        else:
            f.reviews.append(f"The document includes alcohol ({alcohol:.2f} {facts.currency}), which is not "
                             "reimbursed; reviewer should approve only the amount without alcohol.")
    if not facts.business_purpose_clear and not facts.is_personal_expense:
        f.reviews.append("The claim does not state a clear business purpose; "
                         "reviewer should ask the employee what the expense was for.")

    # Rules 1-4: category limits (based on the total excluding alcohol).
    net = abs(amount) - (alcohol if facts.currency.upper() == "EUR" else 0)
    if category == "meal":
        if facts.is_client_meal:
            if net > CLIENT_MEAL_LIMIT:
                f.rejections.append(f"Client meal of {fmt(net)} exceeds the {fmt(CLIENT_MEAL_LIMIT)} limit.")
            elif not facts.client_name:
                f.reviews.append("Client meal within the limit, but the client's name is not stated; "
                                 "reviewer should ask for the client's name.")
            else:
                f.approvals.append(f"Client meal with {facts.client_name} of {fmt(net)} is within the "
                                   f"{fmt(CLIENT_MEAL_LIMIT)} limit.")
        elif net > MEAL_LIMIT:
            f.rejections.append(f"Meal of {fmt(net)} exceeds the {fmt(MEAL_LIMIT)} limit "
                                "and is not a client meal.")
        else:
            f.approvals.append(f"Meal of {fmt(net)} is within the {fmt(MEAL_LIMIT)} limit.")
    elif category == "transport":
        if facts.transport_type == "public_transport":
            f.approvals.append("Public transport is always approved.")
        elif facts.transport_type == "taxi":
            if facts.business_purpose_clear and not facts.is_personal_expense:
                f.approvals.append("Taxi ride with a clear business purpose.")
            else:
                f.rejections.append("Taxi is reimbursed only for business, and no business purpose is given.")
        else:
            f.approvals.append("Business transport expense with a stated purpose.")
    elif category == "accommodation":
        if not facts.nights:
            f.reviews.append(f"Accommodation of {fmt(net)} without a stated number of nights; "
                             "reviewer should check the price per night against the 120 EUR limit.")
        else:
            per_night = net / facts.nights
            if per_night > NIGHT_LIMIT:
                nights = f"{facts.nights} night" + ("s" if facts.nights != 1 else "")
                f.rejections.append(f"Accommodation costs {fmt(per_night)} per night ({nights}), "
                                    f"above the {fmt(NIGHT_LIMIT)} limit.")
            else:
                f.approvals.append(f"Accommodation at {fmt(per_night)} per night is within the "
                                   f"{fmt(NIGHT_LIMIT)} limit.")
    elif category in ("equipment", "software", "services"):
        if net > PURCHASE_LIMIT:
            f.reviews.append(f"{category.capitalize()} purchase of {fmt(net)} is over {fmt(PURCHASE_LIMIT)}; "
                             "reviewer should confirm the purchase was authorised.")
        else:
            f.approvals.append(f"{category.capitalize()} purchase of {fmt(net)} is within the "
                               f"{fmt(PURCHASE_LIMIT)} limit.")
    else:
        f.reviews.append(f"Expense ({facts.vendor}) does not fit a policy category; "
                         "reviewer should decide whether it is reimbursable.")

    decision, reasoning = f.decide()
    return Result(claim.id, category, amount, decision, reasoning)

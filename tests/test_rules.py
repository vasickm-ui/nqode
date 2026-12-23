"""Unit tests for the policy rules. They use hand-written facts, so no API calls are needed.

Run: python -m unittest discover tests
"""
import unittest

from expense_pipeline.extractor import DocumentFacts, LineItem
from expense_pipeline.loader import Claim
from expense_pipeline.rules import APPROVED, MANUAL_REVIEW, REJECTED, evaluate


def claim(amount: float, description: str = "Business trip") -> Claim:
    return Claim("C1", "Ana", "2026-12-01", amount, description, "doc.pdf")


def facts(items, **overrides) -> DocumentFacts:
    data = dict(
        readable=True, document_type="receipt", vendor="Vendor", currency="EUR",
        total_amount=sum(i.amount for i in items), line_items=items,
        transport_type="not_transport", is_client_meal=False, business_purpose_clear=True,
        is_personal_expense=False, notes="",
    )
    data.update(overrides)
    return DocumentFacts(**data)


def item(amount: float, category: str = "meal", alcohol: bool = False) -> LineItem:
    return LineItem(description="x", amount=amount, category=category, is_alcohol=alcohol)


class RulesTest(unittest.TestCase):
    def check(self, c, f, expected, duplicates=()):
        result = evaluate(c, f, list(duplicates))
        self.assertEqual(result.decision, expected, result.reasoning)
        return result

    def test_meal_within_limit(self):
        self.check(claim(25), facts([item(25)]), APPROVED)

    def test_meal_over_limit(self):
        self.check(claim(45), facts([item(45)]), REJECTED)

    def test_client_meal_with_name(self):
        self.check(claim(70), facts([item(70)], is_client_meal=True, client_name="Acme"), APPROVED)

    def test_client_meal_without_name(self):
        self.check(claim(70), facts([item(70)], is_client_meal=True), MANUAL_REVIEW)

    def test_alcohol_only(self):
        self.check(claim(12), facts([item(12, alcohol=True)]), REJECTED)

    def test_public_transport(self):
        self.check(claim(3), facts([item(3, "transport")], transport_type="public_transport"), APPROVED)

    def test_private_taxi(self):
        self.check(claim(20), facts([item(20, "transport")], transport_type="taxi",
                                    business_purpose_clear=False), REJECTED)

    def test_accommodation_per_night(self):
        self.check(claim(200), facts([item(200, "accommodation")], nights=2), APPROVED)
        self.check(claim(300), facts([item(300, "accommodation")], nights=2), REJECTED)

    def test_equipment_boundary(self):
        self.check(claim(200), facts([item(200, "equipment")]), APPROVED)
        self.check(claim(200.01), facts([item(200.01, "equipment")]), MANUAL_REVIEW)

    def test_largest_category_wins(self):
        result = self.check(claim(150), facts([item(20), item(130, "software")]), APPROVED)
        self.assertEqual(result.category, "software")

    def test_amount_mismatch(self):
        self.check(claim(30), facts([item(25)]), MANUAL_REVIEW)

    def test_duplicate(self):
        self.check(claim(25), facts([item(25)]), MANUAL_REVIEW, duplicates=["C2"])

    def test_credit_note(self):
        self.check(claim(-50), facts([item(-50, "equipment")], document_type="credit_note"), MANUAL_REVIEW)

    def test_personal_expense(self):
        self.check(claim(25), facts([item(25)], is_personal_expense=True), REJECTED)

    def test_unreadable_document(self):
        self.check(claim(25), None, MANUAL_REVIEW)


if __name__ == "__main__":
    unittest.main()

"""Generate the golden test set: PDFs, claims.csv and expected.csv from one definition.

Run: python tests/golden/make_documents.py
Each case covers a policy rule or an edge case that the original 40 claims do not.
"""
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
DOCS = HERE / "documents"

# (vendor, document lines, items [(description, amount)], currency, footer lines)
DOCUMENTS = {
    "g01.pdf": ("Trattoria Roma", ["Receipt No. R-1182", "Date: 05.12.2026"],
                [("Pasta carbonara", 14.00), ("Mineral water", 3.00), ("Glass of red wine", 6.00), ("Tiramisu", 5.00)],
                "EUR", []),
    "g02.pdf": ("Bistro Central", ["Receipt No. 5521", "Date: 06.12.2026"],
                [("Grilled fish", 28.00), ("Grilled chicken", 18.00), ("Lemonade x2", 4.00)], "EUR", []),
    "g03.pdf": ("Beo Taxi d.o.o.", ["Receipt No. T-90233", "Date: 07.12.2026", "Belgrade"],
                [("Taxi ride, Knez Mihailova - Novi Beograd", 1200.00)], "RSD", []),
    "g04.pdf": ("Hotel Panorama", ["Invoice No. HP-2026-1410", "Date: 08.12.2026"],
                [("Accommodation services", 200.00)], "EUR", []),
    "g05.pdf": ("Hotel Lipa", ["Invoice No. 7781", "Date: 10.12.2026", "Guest: Marko Ilic",
                               "Check-in 08.12.2026, check-out 10.12.2026 (2 nights)"],
                [("Room, 2 nights x 110.00", 220.00)], "EUR", []),
    "g06.pdf": ("City Cab", ["Receipt No. CC-4410", "Date: Saturday 12.12.2026", "22:40"],
                [("Taxi ride to Cineplex cinema", 18.00)], "EUR", []),
    "g07.pdf": ("TechPoint Store", ["Invoice No. TP-3390", "Date: 09.12.2026"],
                [("27-inch monitor", 150.00), ("Lunch menu, store cafe", 20.00)], "EUR", []),
    "g08.pdf": ("Pekara Klas", ["Receipt No. 1029", "Date: 03.12.2026"],
                [("Sandwich", 18.00), ("Salad", 9.00), ("Juice", 3.00)], "EUR", []),
    "g09.pdf": ("Kafana Most", ["Receipt No. 3341", "Date: 04.12.2026"],
                [("Pork steak", 22.00), ("Salad", 5.50), ("Water", 3.00)], "EUR", []),
    "g10.pdf": ("Restaurant Gamma Lounge", ["Receipt No. 8801", "Date: 11.12.2026", "Table 4, 2 guests"],
                [("Business lunch menu x2", 70.00), ("Mineral water x2", 10.00)], "EUR", []),
    "g11.pdf": ("CodeTools GmbH", ["Invoice No. CT-55102", "Date: 02.12.2026"],
                [("Annual licence, code review tool", 200.00)], "EUR", []),
    "g12.pdf": ("Nova Consulting", ["Invoice No. NC-2026-77", "Date: 14.12.2026"],
                [("Security audit consulting, 5 hours", 250.00)], "EUR", []),
    "g13.pdf": ("Fashion Outlet", ["Receipt No. FO-6612", "Date: 13.12.2026"],
                [("Winter jacket", 85.00)], "EUR", []),
    "g14.pdf": ("Irish Pub Dublin", ["Receipt No. 2210", "Date: 15.12.2026"],
                [("Draft beer 0.5 l x3", 15.00)], "EUR", []),
    "g15.pdf": ("GSP Beograd", ["Ticket No. 77120", "Date: 16.12.2026"],
                [("City bus ticket, zone 1", 4.50)], "EUR", []),
    "g16.pdf": ("CloudNotes Inc.", ["CREDIT NOTE No. CN-0091", "Date: 17.12.2026",
                                    "Refers to invoice INV-4410"],
                [("Refund, cancelled annual plan", -35.00)], "EUR", []),
    "g17.pdf": ("Cafe Dorcol", ["Receipt No. 6610", "Date: 18.12.2026"],
                [("Breakfast menu", 9.00), ("Coffee", 3.00)], "EUR", []),
    "g19.pdf": ("Deutsche Bahn", ["Ticket No. DB-882031", "Date: 19.12.2026",
                                  "ICE Munich - Stuttgart, 2nd class"],
                [("Train ticket", 24.90)], "EUR", []),
    "g20.pdf": ("Hotel Alpenblick", ["Invoice No. AB-3001", "Date: 21.12.2026",
                                     "Check-in 18.12.2026, check-out 21.12.2026 (3 nights)"],
                [("Room, 3 nights x 130.00", 390.00)], "EUR", []),
}

# Duplicate submission: same content as g17 under a different file name.
DUPLICATES = {"g18.pdf": "g17.pdf"}

# (id, employee, claimed EUR, description, document, expected category, expected EUR, expected decision, why)
CASES = [
    ("G01", "Ana", 28.00, "Lunch during the workday", "g01.pdf", "meal", 28.00, "MANUAL_REVIEW", "mixed alcohol"),
    ("G02", "Ivan", 50.00, "Lunch with a client", "g02.pdf", "meal", 50.00, "MANUAL_REVIEW", "client name missing"),
    ("G03", "Sara", 10.25, "Taxi to a client meeting", "g03.pdf", "transport", 10.25, "MANUAL_REVIEW", "no EUR amount"),
    ("G04", "Luka", 200.00, "Hotel for a conference", "g04.pdf", "accommodation", 200.00, "MANUAL_REVIEW", "nights unknown"),
    ("G05", "Marko", 220.00, "Hotel, two nights at a trade fair", "g05.pdf", "accommodation", 220.00, "APPROVED", "110/night"),
    ("G06", "Petar", 18.00, "Taxi to the cinema on Saturday", "g06.pdf", "transport", 18.00, "REJECTED", "personal taxi"),
    ("G07", "Jelena", 170.00, "Monitor for work, lunch while buying", "g07.pdf", "equipment", 170.00, "APPROVED", "largest category"),
    ("G08", "Nikola", 30.00, "Lunch during the workday", "g08.pdf", "meal", 30.00, "APPROVED", "meal limit boundary"),
    ("G09", "Milica", 30.50, "Lunch during the workday", "g09.pdf", "meal", 30.50, "REJECTED", "just over meal limit"),
    ("G10", "Vuk", 80.00, "Lunch with client, Gamma d.o.o.", "g10.pdf", "meal", 80.00, "APPROVED", "client meal boundary"),
    ("G11", "Djordje", 200.00, "Licence for a code review tool", "g11.pdf", "software", 200.00, "APPROVED", "200 inclusive"),
    ("G12", "Tamara", 250.00, "Security audit for the client project", "g12.pdf", "services", 250.00, "MANUAL_REVIEW", "over 200"),
    ("G13", "Teodora", 85.00, "Winter jacket", "g13.pdf", "other", 85.00, "REJECTED", "personal expense"),
    ("G14", "Jovan", 15.00, "Team drinks after work", "g14.pdf", "meal", 15.00, "REJECTED", "alcohol only"),
    ("G15", "Ana", 45.00, "Bus to the office of a client", "g15.pdf", "transport", 4.50, "MANUAL_REVIEW", "amount mismatch"),
    ("G16", "Luka", -35.00, "Refund for cancelled note-taking plan", "g16.pdf", "software", -35.00, "MANUAL_REVIEW", "credit note"),
    ("G17", "Sara", 12.00, "Breakfast, business trip", "g17.pdf", "meal", 12.00, "MANUAL_REVIEW", "duplicate"),
    ("G18", "Sara", 12.00, "Breakfast on a business trip", "g18.pdf", "meal", 12.00, "MANUAL_REVIEW", "duplicate"),
    ("G19", "Marko", 24.90, "Train Munich - Stuttgart, client visit", "g19.pdf", "transport", 24.90, "APPROVED", "public transport"),
    ("G20", "Nikola", 390.00, "Hotel for a three-day workshop", "g20.pdf", "accommodation", 390.00, "REJECTED", "130/night"),
]


def _pdf(lines: list[str]) -> bytes:
    """Build a minimal one-page PDF with plain text lines (Helvetica, ASCII only)."""
    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    text = "BT /F1 11 Tf 15 TL 60 780 Td " + " ".join(f"({esc(l)}) Tj T*" for l in lines) + " ET"
    stream = text.encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def _document_lines(vendor, header, items, currency, footer) -> list[str]:
    lines = [vendor, ""] + header + ["", "Item" + " " * 50 + f"Amount ({currency})"]
    lines += [f"{d:<54}{a:>10.2f}" for d, a in items]
    lines += ["", f"{'TOTAL':<54}{sum(a for _, a in items):>10.2f} {currency}"] + footer
    return lines


def main() -> None:
    DOCS.mkdir(parents=True, exist_ok=True)
    for name, spec in DOCUMENTS.items():
        (DOCS / name).write_bytes(_pdf(_document_lines(*spec)))
    for copy, original in DUPLICATES.items():
        (DOCS / copy).write_bytes((DOCS / original).read_bytes())

    with open(HERE / "claims.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "employee", "submitted_date", "amount_eur", "description", "document"])
        for cid, emp, amount, desc, doc, *_ in CASES:
            w.writerow([cid, emp, "2026-12-22", f"{amount:.2f}", desc, doc])

    with open(HERE / "expected.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "category", "amount_eur", "decision", "case"])
        for cid, *_, cat, eur, decision, why in CASES:
            w.writerow([cid, cat, f"{eur:.2f}", decision, why])

    print(f"Wrote {len(DOCUMENTS) + len(DUPLICATES)} PDFs, {len(CASES)} claims and expected results to {HERE}")


if __name__ == "__main__":
    main()

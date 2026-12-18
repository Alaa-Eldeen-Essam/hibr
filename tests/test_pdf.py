"""The searchable PDF's text layer, read back the way Chrome and Edge read it (pdfium)."""
import pytest

pytest.importorskip("reportlab")
pypdfium2 = pytest.importorskip("pypdfium2")

from PIL import Image  # noqa: E402

from hibr.pdf import searchable_pdf  # noqa: E402
from hibr.result import Line, Page, Result  # noqa: E402

LINES = [  # each on its own row, like most scans
    ("Nile Paper Co.", (40, 20, 300, 60)),
    ("شركة ورق النيل", (700, 80, 1180, 120)),
    ("Customer: Hassan Trading", (40, 140, 500, 175)),
    ("العميل: مؤسسة حسن للتجارة", (600, 200, 1180, 235)),
    ("| Item | Qty |\n|---|---|\n| دفتر ورق A4 | 12 |", (40, 260, 1180, 380)),
    ("ضريبة القيمة المضافة ١٤٪ VAT 14% 634.90 EGP", (200, 400, 1180, 435)),
    ("| A4 paper, 80 g (box) | 12 | دفتر ورق A4 |", (40, 460, 1180, 495)),
    ("الموديل V2 الجديد قلم 0.5mm كود ABC-123-x9", (300, 520, 1180, 555)),
    ("الصفحة No.5 من الكتاب iPhone15 Pro", (300, 580, 1180, 615)),
]


@pytest.fixture(scope="module")
def pdf_text():
    image = Image.new("RGB", (1240, 650), "white")
    result = Result("test", ["ar", "en"], [Page(0, 1240, 650, [Line(t, b) for t, b in LINES])])
    page = pypdfium2.PdfDocument(searchable_pdf(result, [image]))[0]
    return page.get_textpage()


@pytest.mark.parametrize("phrase", ["Nile Paper Co.", "شركة ورق النيل", "Customer: Hassan Trading",
                                    "العميل: مؤسسة حسن للتجارة", "دفتر ورق A4", "ضريبة القيمة المضافة", "634.90 EGP",
                                    "| A4 paper, 80 g (box) | 12 | دفتر ورق A4 |", "الموديل V2 الجديد قلم 0.5mm كود ABC-123-x9",
                                    "الصفحة No.5 من الكتاب iPhone15 Pro"])
def test_phrases_copy_and_search_in_logical_order(pdf_text, phrase):
    assert phrase in " ".join(pdf_text.get_text_range().split())
    assert pdf_text.search(phrase).get_next() is not None


def test_lines_without_boxes_are_still_searchable():
    image = Image.new("RGB", (600, 400), "white")
    result = Result("nuqta", ["ar"], [Page(0, 600, 400, [Line("الإجمالي المستحق"), Line("Total due")])])
    tp = pypdfium2.PdfDocument(searchable_pdf(result, [image]))[0].get_textpage()
    text = " ".join(tp.get_text_range().split())
    assert "الإجمالي المستحق" in text and "Total due" in text


# pdfium decides each row's direction by counting letter runs; rows near the tie are where it goes wrong
ROWS = ["الموديل الجديد للمكتب ABC", "الموديل الجديد ABC DEF", "الموديل ABC DEF GHI", "الموديل الجديد قلم ABCDEFGHIJ",
        "الموديل الجديد قلم ABCDEFGHIJKLMNOPQRST", "الطراز iPhone15 Pro", "Total due الإجمالي المستحق",
        "Invoice No. 2025-117 فاتورة رقم ١١٧"]


@pytest.mark.parametrize("row", ROWS)
def test_mixed_rows_keep_their_order(row):
    image = Image.new("RGB", (1240, 120), "white")
    result = Result("t", ["ar", "en"], [Page(0, 1240, 120, [Line(row, (60, 30, 1180, 70))])])
    tp = pypdfium2.PdfDocument(searchable_pdf(result, [image]))[0].get_textpage()
    assert " ".join(tp.get_text_range().split()) == row


def test_english_and_arabic_lines_on_the_same_row():
    """Bilingual documents put the English and the Arabic version side by side; pdfium joins them into one row."""
    image = Image.new("RGB", (1240, 200), "white")
    lines = [Line("Nile Paper Co.", (40, 20, 300, 60)), Line("شركة ورق النيل", (800, 22, 1180, 58)),
             Line("Customer: Hassan Trading", (40, 100, 420, 130)), Line("العميل: مؤسسة حسن للتجارة", (720, 100, 1180, 130)),
             Line("Invoice No. 2025-117", (40, 150, 420, 180)), Line("رقم الفاتورة: ١١٧", (800, 150, 1180, 180))]
    tp = pypdfium2.PdfDocument(searchable_pdf(Result("t", ["ar", "en"], [Page(0, 1240, 200, lines)]), [image]))[0].get_textpage()
    text = " ".join(tp.get_text_range().split())
    for phrase in ("Nile Paper Co.", "شركة ورق النيل", "Customer: Hassan Trading", "العميل: مؤسسة حسن للتجارة",
                   "Invoice No. 2025-117", "رقم الفاتورة: ١١٧"):
        assert phrase in text, text
        assert tp.search(phrase).get_next() is not None

from hibr.languages import is_rtl_text, normalize, to_tesseract
from hibr.layout import merge_rows
from hibr.postprocess.digits import digit_style, normalize_line
from hibr.result import Line


def test_mixed_digit_styles_become_one_style():
    # Tesseract's real output on the probe image: '١١1' should be '١١١', '١75٠١' -> '١٧٥٠١'.
    assert normalize_line("فاتورة رقم \u200e١١1\u200f") == "فاتورة رقم ١١١"
    assert normalize_line("الإجمالي ١75٠١") == "الإجمالي ١٧٥٠١"


def test_letters_inside_numbers():
    assert normalize_line("Total: 1O5O EGP") == "Total: 1050 EGP"
    assert normalize_line("No. 2l7") == "No. 217"


def test_lines_without_digits_unchanged():
    for text in ("Hello World", "فاتورة رقم", "O l I"):
        assert normalize_line(text) == text


def test_date_spacing():
    assert normalize_line("التاريخ ١٢ / ٠٣ / ٢٠٢٥") == "التاريخ ١٢/٠٣/٢٠٢٥"


def test_persian_digits_follow_arabic():
    assert digit_style("۱۲۳") == "arabic_indic"


def test_languages():
    assert normalize("AR, en") == ["ar", "en"]
    assert normalize(None) == ["en"]
    assert to_tesseract(["ar", "en", "chi_sim"]) == "ara+eng+chi_sim"
    assert is_rtl_text("فاتورة 117") and not is_rtl_text("Invoice ١١٧")


def test_merge_rows_orders_arabic_right_to_left():
    # EasyOCR's real split of the Arabic line, as separate boxes on one row.
    parts = [Line("الإجمالي ١٢٥٠ جنيه", (20, 120, 300, 160), 0.9),
             Line("١١٧", (320, 122, 360, 158), 0.8),
             Line("فاتورة رقم", (380, 120, 560, 160), 0.95),
             Line("Invoice No. 2025-117", (20, 30, 400, 70), 0.99)]
    merged = merge_rows(parts)
    assert [l.text for l in merged] == ["Invoice No. 2025-117", "فاتورة رقم ١١٧ الإجمالي ١٢٥٠ جنيه"]
    assert merged[1].bbox == (20, 120, 560, 160)


def test_pdf_word_runs():
    from hibr.pdf import word_runs

    assert word_runs("Invoice 117") == [("Invoice", False), ("117", False)]
    # Arabic words are stored with their letters reversed (pdfium reads them back); digits and Latin keep order
    assert word_runs("رقم ١١٧ جنيه A4") == [("مقر", True), ("١١٧", False), ("هينج", True), ("4A", False)]
    assert word_runs("A4 paper دفتر") == [("A4", False), ("paper", False), ("رتفد", True)]  # LTR row: as written


def test_table_html_keeps_cells_apart():
    from hibr.engines.vlm import html_to_text

    html = "<table><tr><th>Item</th><th>Qty</th></tr><tr><td>A4 paper</td><td>12</td></tr></table>"
    assert html_to_text(html) == "| Item | Qty |\n|---|---|\n| A4 paper | 12 |"
    assert html_to_text("<p>Hello <b>world</b></p>") == "Hello world"


def test_markdown_rules_survive_digit_cleanup():
    assert normalize_line("| 12 | 180 |\n|---|---|") == "| 12 | 180 |\n|---|---|"
    assert normalize_line("12//03//2025") == "12/03/2025"

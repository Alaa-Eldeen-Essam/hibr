"""Draw the bilingual sample invoice used by the desktop app's "Try the sample" button and the README.

The company, people and numbers are invented. Fonts: Noto Naskh Arabic, Noto Sans (SIL OFL).
    python scripts/make_sample.py
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS = Path("C:/Windows/Fonts")
OUT = Path(__file__).resolve().parent.parent / "desktop" / "public" / "sample-invoice.png"

W, H = 1240, 1340
img = Image.new("RGB", (W, H), "#fdfcf8")
d = ImageDraw.Draw(img)


def f(name, size):
    return ImageFont.truetype(str(FONTS / name), size)


lat, lat_b = f("NotoSans-Regular.ttf", 26), f("NotoSans-Bold.ttf", 30)
ar, ar_b = f("NotoNaskhArabic-Regular.ttf", 30), f("NotoNaskhArabic-Bold.ttf", 40)
title = f("NotoSans-Bold.ttf", 46)


def rtl(x_right, y, text, font, fill="#1f2433"):
    d.text((x_right, y), text, font=font, fill=fill, anchor="ra", direction="rtl")


ink = "#1f2433"
d.rectangle((0, 0, W, 150), fill="#1a2456")
d.text((70, 48), "Nile Paper Co.", font=title, fill="white")
rtl(W - 70, 42, "شركة ورق النيل", ar_b, fill="white")

d.text((70, 200), "TAX INVOICE", font=lat_b, fill=ink)
rtl(W - 70, 192, "فاتورة ضريبية", ar_b)
y = 270
for en, arabic in [("Invoice No. 2025-117", "رقم الفاتورة: ١١٧"), ("Date: 14/03/2025", "التاريخ: ١٤/٠٣/٢٠٢٥"),
                   ("Customer: Hassan Trading", "العميل: مؤسسة حسن للتجارة")]:
    d.text((70, y), en, font=lat, fill=ink)
    rtl(W - 70, y - 6, arabic, ar)
    y += 56

y += 30
d.rectangle((70, y, W - 70, y + 64), fill="#e9ecf7")
cols = [(90, "Item"), (620, "Qty"), (780, "Price"), (960, "Total")]
for x, h in cols:
    d.text((x, y + 16), h, font=lat_b, fill=ink)
rows = [("A4 paper, 80 g (box)", "دفتر ورق A4", "12", "180", "2,160"),
        ("Notebook, 100 pages", "كراسة ١٠٠ ورقة", "40", "25", "1,000"),
        ("Blue pens (pack of 10)", "أقلام زرقاء", "15", "60", "900"),
        ("Stapler", "دباسة", "5", "95", "475")]
y += 80
for en, arabic, q, p, t in rows:
    d.text((90, y), en, font=lat, fill=ink)
    rtl(590, y + 34, arabic, f("NotoNaskhArabic-Regular.ttf", 24), fill="#555b70")
    for x, v in ((620, q), (780, p), (960, t)):
        d.text((x, y), v, font=lat, fill=ink)
    y += 92
    d.line((70, y - 14, W - 70, y - 14), fill="#d8dce8", width=2)

y += 20
for label, arabic, value in [("Subtotal", "المجموع", "4,535 EGP"), ("VAT 14%", "ضريبة القيمة المضافة ١٤٪", "634.90 EGP"),
                             ("Total due", "الإجمالي المستحق", "5,169.90 EGP")]:
    bold = label == "Total due"
    d.text((620, y), label, font=lat_b if bold else lat, fill=ink)
    d.text((960, y), value, font=lat_b if bold else lat, fill=ink)
    rtl(560, y - 6, arabic, ar_b if bold else ar)
    y += 60

y += 50
rtl(W - 70, y, "شكراً لتعاملكم معنا. يرجى السداد خلال ثلاثين يوماً من تاريخ الفاتورة.", ar)
d.text((70, y + 70), "Thank you for your business. Payment is due within 30 days of the invoice date.", font=lat, fill=ink)

OUT.parent.mkdir(parents=True, exist_ok=True)
img.save(OUT, optimize=True)
print(OUT, img.size)

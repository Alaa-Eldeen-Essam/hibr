"""Draw the three invented documents in the README hero (Japanese invoice, Hindi rent receipt, English invoice).

The companies, people and numbers are invented. Fonts: Yu Gothic, Nirmala UI and Noto Sans (Windows).
The hero itself is these pages read in the desktop app, cropped to the page and placed side by side.
    python scripts/make_hero_docs.py <out-folder>
"""
import os, sys
os.chdir(sys.argv[1] if len(sys.argv) > 1 else ".")
from PIL import Image, ImageDraw, ImageFont, ImageFont as F
FD = "C:/Windows/Fonts/"
W, H = 1240, 1260
INK, BAND, HEAD, RULE = "#1f2433", "#1a2456", "#e9ecf7", "#d8dce8"

def font(spec, size):
    name, idx = spec if isinstance(spec, tuple) else (spec, 0)
    return ImageFont.truetype(FD + name, size, index=idx)

def doc(out, fonts, company, title, meta, cols, rows, totals, notes):
    reg, bold = fonts
    img = Image.new("RGB", (W, H), "#fdfcf8"); d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, 150), fill=BAND)
    d.text((70, 44), company, font=font(bold, 46), fill="white")
    d.text((70, 200), title, font=font(bold, 34), fill=INK)
    y = 272
    for m in meta:
        d.text((70, y), m, font=font(reg, 26), fill=INK); y += 54
    y += 30
    d.rectangle((70, y, W - 70, y + 64), fill=HEAD)
    for x, h in cols: d.text((x, y + 14), h, font=font(bold, 28), fill=INK)
    y += 84
    for r in rows:
        for (x, _), v in zip(cols, r): d.text((x, y), v, font=font(reg, 26), fill=INK)
        y += 72; d.line((70, y - 18, W - 70, y - 18), fill=RULE, width=2)
    y += 20
    for i, (label, value) in enumerate(totals):
        b = i == len(totals) - 1
        f = font(bold if b else reg, 28 if b else 26)
        d.text((cols[-2][0] - 160, y), label, font=f, fill=INK); d.text((cols[-1][0], y), value, font=f, fill=INK); y += 60
    y += 50
    for n in notes:
        d.text((70, y), n, font=font(reg, 26), fill=INK); y += 60
    img.save(out, optimize=True); print(out)

JP = ("YuGothR.ttc", "YuGothB.ttc")
doc("ja_invoice.png", JP, "さくら文具株式会社", "請求書",
    ["請求番号：2025-0318", "発行日：2025年3月18日", "山田商事株式会社 御中"],
    [(90, "品名"), (620, "数量"), (780, "単価"), (960, "金額")],
    [("A4コピー用紙（500枚）", "10", "¥450", "¥4,500"), ("ボールペン 黒（10本入）", "6", "¥800", "¥4,800"),
     ("ホッチキス", "3", "¥1,200", "¥3,600"), ("クリアファイル（20枚）", "5", "¥380", "¥1,900")],
    [("小計", "¥14,800"), ("消費税（10%）", "¥1,480"), ("合計", "¥16,280")],
    ["お支払期限：2025年4月30日", "このたびはご注文いただき、誠にありがとうございます。"])

HI = (("Nirmala.ttc", 0), ("Nirmala.ttc", 1))
doc("hi_receipt.png", HI, "शर्मा प्रॉपर्टीज़", "किराया रसीद",
    ["रसीद संख्या: 0457", "दिनांक: 05/04/2025", "प्राप्तकर्ता: श्री राहुल वर्मा, फ्लैट 12, गुलमोहर अपार्टमेंट, जयपुर"],
    [(90, "विवरण"), (620, "माह"), (780, ""), (960, "राशि")],
    [("मासिक किराया", "अप्रैल", "", "₹15,000"), ("रखरखाव शुल्क", "अप्रैल", "", "₹1,200"),
     ("बिजली बिल", "मार्च", "", "₹850"), ("पानी का बिल", "मार्च", "", "₹300")],
    [("उप-योग", "₹17,350"), ("विलंब शुल्क", "₹0"), ("कुल राशि", "₹17,350")],
    ["भुगतान का तरीका: यूपीआई", "धन्यवाद! अगला किराया 5 मई 2025 तक देय है।"])

EN = ("NotoSans-Regular.ttf", "NotoSans-Bold.ttf")
doc("en_invoice.png", EN, "Harbor Supply Co.", "INVOICE",
    ["Invoice No. 2025-204", "Date: March 21, 2025", "Bill to: Greenfield Studio, 18 Elm Street, Portland"],
    [(90, "Item"), (620, "Qty"), (780, "Price"), (960, "Total")],
    [("Printer paper, A4 (box)", "8", "$32.00", "$256.00"), ("Gel pens (pack of 12)", "10", "$9.50", "$95.00"),
     ("Desk organizer", "4", "$18.00", "$72.00"), ("Sticky notes (24 pads)", "6", "$12.00", "$72.00")],
    [("Subtotal", "$495.00"), ("Sales tax 8%", "$39.60"), ("Total due", "$534.60")],
    ["Payment is due within 30 days. Thank you for your business!"])

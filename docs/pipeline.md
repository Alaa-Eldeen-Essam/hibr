# How Hibr reads a page

OCR engines disagree about almost everything: some give boxes, some give Markdown, some give a table as HTML. Hibr turns
every answer into the same small structure and then does the rest of the work once, for all of them. This guide follows a
page from the file to the searchable PDF.

The Python examples run as shown; [tests/test_docs.py](../tests/test_docs.py) checks them on every change.

```mermaid
flowchart TD
    A[Image, PDF, TIFF] -->|inputs.py| B[Page images, PDFs at 200 dpi]
    B -->|cache.py| C{Read before with<br>the same settings?}
    C -->|yes| R[Result]
    C -->|no| D[Clean up, if asked<br>preprocess.py]
    D --> E[Engine reads the page<br>engines/]
    E -->|it failed| F[Next suitable engine]
    E --> G[Lines: text, box, confidence, label]
    F --> G
    G --> H[Reading order, if asked<br>postprocess/layout.py]
    H --> I[Number clean-up<br>postprocess/digits.py]
    I -->|cache.py| R
    R --> J[Text, Markdown, JSON]
    R --> K[Searchable PDF<br>pdf.py]
    R --> L[hOCR, ALTO, PAGE XML<br>export.py]
    R --> M[Named fields<br>fields.py]
```

The loop itself is `OCR.read_images` in [ocr.py](../src/hibr/ocr.py), about 40 lines. The command line, the REST API, the
desktop app, the MCP server and the Python library all go through it.

## 1. One shape for every engine

An engine is a class with one method that matters: `read_image(image)` returns lines. A line is this, and nothing more:

```python
>>> from hibr import Line, Page, Result
>>> page = Page(index=0, width=800, height=200,
...             lines=[Line("Total due 1,250.00", bbox=(100, 40, 700, 80), confidence=0.98)])
>>> result = Result("demo", ["en"], [page])
>>> result.text
'Total due 1,250.00'

```

- **Boxes** are `(x1, y1, x2, y2)` in the pixels of the page image, from the top left. Polygons become the rectangle around
  them, and boxes on a 0-1000 scale (Gemini) are scaled back to pixels.
- **What an engine does not know is `None`**, never a guess. Several vision models return text without positions, so their
  lines have no box, and every later step has to cope with that.
- **A table is one line** whose text is a Markdown table, whether the engine sent HTML, Markdown or cells.

Engines whose libraries clash (PyTorch, PaddlePaddle, NumPy versions) run in their own Python environment and process, and
send lines back as JSON ([isolation.py](../src/hibr/isolation.py)). The rest of Hibr can't tell the difference.

## 2. The cache key

Reading a page can take a minute, or cost money. So before calling the engine Hibr asks: has this page been read with these
settings? The key is a SHA-256 of the page's **pixels** plus everything that changes the answer:

```python
>>> from PIL import Image
>>> from hibr import cache
>>> image = Image.new("RGB", (800, 200), "white")
>>> key = cache.key(image, {"engine": "tesseract", "langs": ["en"]})
>>> key == cache.key(image.copy(), {"engine": "tesseract", "langs": ["en"]})
True
>>> key == cache.key(image, {"engine": "tesseract", "langs": ["fr"]})
False

```

The real settings also hold the model, the prompt, the clean-up, layout and number options, the server's address, and
Hibr's own version, because a new version may read better (`OCR._cache_settings`). Hashing pixels and not the file means a
renamed copy, or the same page inside another PDF, is found too. Each entry is one small JSON file with the lines: no image
and no file name. A page that another engine read as a stand-in is never stored as the chosen engine's answer.

## 3. Reading order

Engines that find text line by line often return it by height on the page, which mixes the columns of a two-column page.
With `layout=True` ([layout.py](../src/hibr/postprocess/layout.py)), Hibr finds the page's regions (title, text, table,
footer) with PP-DocLayoutV3 and:

1. gives each line to the region it overlaps most, if at least half of the line is inside;
2. labels it with that region's type, from a quarter overlap up;
3. orders the regions, then the lines inside each one.

For left-to-right pages the model's own order is used. For right-to-left pages (Hebrew, Arabic, Persian, Urdu) regions that
share a row are read from the right. Two regions share a row when they overlap by at least half of the shorter one's height:

```python
>>> from hibr.postprocess.layout import order_regions
>>> regions = [{"label": "left", "bbox": (0, 0, 40, 10), "order": None},
...            {"label": "right", "bbox": (50, 1, 90, 11), "order": None},
...            {"label": "below", "bbox": (0, 20, 90, 30), "order": None}]
>>> [r["label"] for r in order_regions(regions, rtl=False)]
['left', 'right', 'below']
>>> [r["label"] for r in order_regions(regions, rtl=True)]
['right', 'left', 'below']

```

A line outside every region is not dropped: it becomes a region of its own, placed by its position. Lines without boxes
stay at the end, in the engine's order.

## 4. Numbers

A wrong letter is a typo; a wrong digit is a wrong invoice. [digits.py](../src/hibr/postprocess/digits.py) fixes the mistakes
that are safe to fix from the text alone, and only in lines that have digits:

```python
>>> from hibr.postprocess.digits import normalize_line
>>> normalize_line("Date: 12 / 03 / 2025")      # no spaces inside a date
'Date: 12/03/2025'
>>> normalize_line("Total 1O5.l5")              # O and l inside a number are 0 and 1
'Total 105.15'
>>> normalize_line("Oslo")                      # but not in a word
'Oslo'
>>> normalize_line("٠١٢3٤")                     # one number, one kind of digits: the majority wins
'٠١٢٣٤'

```

It never changes what a number says, only how it is written, and `fix_digits=False` turns it off. **Refine numbers** goes
further when you ask for it: up to 12 lines with numbers, the least certain first, are cropped and
read again as they are, with more contrast, and enlarged and sharpened. A new reading replaces the old one only if it scores clearly better.

## 5. The searchable PDF

A searchable PDF is the page image with invisible text on top, so selecting and searching feel as if the scan were text.
[pdf.py](../src/hibr/pdf.py) places that text from the line boxes:

```python
>>> import pypdfium2
>>> from hibr.pdf import searchable_pdf
>>> pdf = pypdfium2.PdfDocument(searchable_pdf(result, [image]))
>>> pdf[0].get_size()                           # 800 x 200 pixels at 200 dpi, in points of 1/72 inch
(288.0, 72.0)
>>> pdf[0].get_textpage().get_text_range()
'Total due 1,250.00'

```

- **Position.** Pixels become points (`72 / 200`), and y is flipped, because PDF measures from the bottom.
- **Width.** Each word is stretched so that the line fills its box. The hidden font is not the one on the page, and without
  this the selection would drift away from the words.
- **Tables** are one line with several rows, so the box is shared evenly between the rows.
- **No box?** The lines are stacked from the top. Search still works; the highlight is just not on the word.

**Right-to-left text is the hard part.** Chrome, Edge and other viewers built on pdfium rebuild a page's text from where the
letters are, and read a right-to-left word backwards. So Hibr stores the letters of such a word reversed, and places the
words from the right:

```python
>>> from hibr.pdf import word_runs
>>> word_runs("Invoice 2025")
[('Invoice', False), ('2025', False)]
>>> word_runs("שלום")                           # stored reversed, so that it copies in the right order
[('םולש', True)]

```

A row is right to left only when it has more runs of right-to-left letters than of left-to-right ones, because that is how
pdfium decides (measured, not documented). [tests/test_pdf.py](../tests/test_pdf.py) opens the PDFs with pdfium and checks that
phrases copy in their logical order, including rows that mix both directions.

## 6. Other outputs

- **hOCR, ALTO, PAGE XML** ([export.py](../src/hibr/export.py)) want a box for every word, and engines give lines. Hibr shares the
  line's width between its words by their length. That is an estimate, good enough to search and highlight:

```python
>>> from hibr.export import words
>>> words(page.lines[0], page)
[('Total', (100, 40, 267, 80)), ('due', (300, 40, 400, 80)), ('1,250.00', (433, 40, 700, 80))]

```

- **Named fields** ([fields.py](../src/hibr/fields.py)): a vision model picks out the values, and Hibr looks each one up in the
  lines above. That gives its box, and tells you when a value is not on the page at all:

```python
>>> from hibr.fields import locate
>>> locate("1,250.00", "total", page)
(True, (100, 40, 700, 80))
>>> locate("9,999.00", "total", page)
(False, None)

```

  A field list from an [add-on](../README.md#add-ons) can also check the values and give each one in a machine form (`normal`).

## What this does not do

- It does not correct words. What the engine read is what you get, apart from the number rules above.
- It does not mix engines on its own. `auto` picks one, and another steps in only when that one fails on a page.
- It cannot find a box that no engine gave. For exact positions, use an engine that returns them: the app's Models page
  says which do.

To add an engine, see [CONTRIBUTING.md](../CONTRIBUTING.md).

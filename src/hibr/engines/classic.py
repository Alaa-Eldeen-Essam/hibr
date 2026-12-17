"""Classic OCR engines: detector + recognizer, fast, CPU-friendly."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from .. import config
from ..errors import EngineNotInstalled, ModelNotInstalled, UnsupportedLanguage
from ..languages import to_tesseract
from ..layout import merge_rows, poly_to_bbox
from ..result import Line
from .base import Engine


class Tesseract(Engine):
    name = "tesseract"
    description = "Google Tesseract 5: 100+ languages, very fast, weak on Arabic digits"
    modules = ("pytesseract",)
    licence = "Apache-2.0"

    def check(self):
        super().check()
        import pytesseract

        binary = config.tesseract_binary()
        if not binary:
            raise EngineNotInstalled(self.name, "Install Tesseract 5 (https://github.com/UB-Mannheim/tesseract/wiki)")
        pytesseract.pytesseract.tesseract_cmd = binary
        self.lang_arg = to_tesseract(self.langs)
        wanted = self.lang_arg.split("+")
        # Hibr's own tessdata (filled by `hibr pull tesseract:<lang>`) first, then the system install.
        hibr_dir = config.home() / "tesseract" / "tessdata"
        system_dir = Path(binary).parent / "tessdata"
        self.config = ""
        if all((hibr_dir / f"{c}.traineddata").exists() for c in wanted):
            # pytesseract splits config with shlex: forward slashes, and quotes only when there is a space.
            path = hibr_dir.as_posix()
            self.config = f'--tessdata-dir "{path}"' if " " in path else f"--tessdata-dir {path}"
        elif not all((system_dir / f"{c}.traineddata").exists() for c in wanted):
            have = {p.stem for d in (hibr_dir, system_dir) if d.exists() for p in d.glob("*.traineddata")}
            missing = [c for c in wanted if c not in have]
            raise ModelNotInstalled("tesseract:" + "+".join(self.langs), f"missing traineddata: {missing}")

    def read_image(self, image):
        import pytesseract

        data = pytesseract.image_to_data(image, lang=self.lang_arg, config=self.config,
                                         output_type=pytesseract.Output.DICT)
        rows: dict[tuple, list[int]] = {}
        for i, word in enumerate(data["text"]):
            if word.strip():
                rows.setdefault((data["block_num"][i], data["par_num"][i], data["line_num"][i]), []).append(i)
        lines = []
        for idx in rows.values():
            x1 = min(data["left"][i] for i in idx)
            y1 = min(data["top"][i] for i in idx)
            x2 = max(data["left"][i] + data["width"][i] for i in idx)
            y2 = max(data["top"][i] + data["height"][i] for i in idx)
            confs = [float(data["conf"][i]) for i in idx if float(data["conf"][i]) >= 0]
            # Tesseract already orders the words of an Arabic line right to left.
            lines.append(Line(" ".join(data["text"][i] for i in idx), (x1, y1, x2, y2),
                              sum(confs) / len(confs) / 100 if confs else None))
        return lines


class Paddle(Engine):
    name = "paddle"
    description = "PaddleOCR 3 (PP-OCRv5/v6): 80+ languages, strong layout, one script per model"
    modules = ("paddleocr",)
    licence = "Apache-2.0"
    # Hibr code -> PaddleOCR code where they differ.
    _codes = {"zh": "ch", "zh-tw": "chinese_cht", "ja": "japan", "ko": "korean"}

    def check(self):
        super().check()
        # One recognition model per script: use the first non-English language (its models read Latin too).
        primary = next((l for l in self.langs if l != "en"), "en")
        self.lang_arg = self._codes.get(primary, primary)
        if len([l for l in self.langs if l != "en"]) > 1:
            raise UnsupportedLanguage(f"paddle reads one script at a time; got {self.langs}")
        from ..registry.catalog import PaddlePackage

        pkg = PaddlePackage([primary])
        if not pkg.installed():
            raise ModelNotInstalled(pkg.name)

    def read_image(self, image):
        if not hasattr(self, "_ocr"):
            from paddleocr import PaddleOCR

            self._ocr = PaddleOCR(lang=self.lang_arg, use_doc_orientation_classify=False,
                                  use_doc_unwarping=False, use_textline_orientation=False,
                                  device="gpu" if self._paddle_gpu() else "cpu")
        res = self._ocr.predict(np.asarray(image)[:, :, ::-1])[0]  # Paddle expects BGR
        boxes = res.get("rec_boxes")
        return [Line(t, tuple(float(v) for v in boxes[i][:4]) if boxes is not None else None, float(s))
                for i, (t, s) in enumerate(zip(res["rec_texts"], res["rec_scores"])) if t.strip()]


    def _paddle_gpu(self) -> bool:
        import paddle

        return self.device != "cpu" and paddle.device.is_compiled_with_cuda() and paddle.device.cuda.device_count() > 0


class EasyOCR(Engine):
    name = "easyocr"
    description = "EasyOCR: 80+ languages, mixed scripts in one pass (e.g. ar+en)"
    modules = ("easyocr",)
    licence = "Apache-2.0"

    def check(self):
        super().check()
        import easyocr

        self.model_dir = config.engine_dir("easyocr")
        try:
            from ..registry.catalog import EASYOCR_CODES

            codes = [EASYOCR_CODES.get(l, l) for l in self.langs]
            self._reader = easyocr.Reader(codes, gpu=self.use_gpu(), verbose=False,
                                          model_storage_directory=str(self.model_dir), download_enabled=False)
        except FileNotFoundError as e:
            raise ModelNotInstalled(f"easyocr:{','.join(self.langs)}") from e
        except ValueError as e:  # unknown language or incompatible combination
            raise UnsupportedLanguage(str(e)) from e

    def read_image(self, image):
        parts = [Line(text, poly_to_bbox(box), float(conf))
                 for box, text, conf in self._reader.readtext(np.asarray(image))]
        return merge_rows(parts)


class RapidOCR(Engine):
    name = "rapidocr"
    description = "RapidOCR (ONNX PP-OCR): fastest CPU engine; bundled models read Chinese + English"
    modules = ("rapidocr", "onnxruntime")
    languages = frozenset({"en", "zh"})
    licence = "Apache-2.0"

    def check(self):
        super().check()
        bad = [l for l in self.langs if not self.supports(l)]
        if bad:
            raise UnsupportedLanguage(f"rapidocr's bundled models read en/zh only (got {bad})")

    def read_image(self, image):
        if not hasattr(self, "_ocr"):
            from rapidocr import RapidOCR as _R

            self._ocr = _R()
        out = self._ocr(np.asarray(image))
        if out.boxes is None:
            return []
        return merge_rows([Line(t, poly_to_bbox(b), float(s)) for b, t, s in zip(out.boxes, out.txts, out.scores)])


class DocTR(Engine):
    name = "doctr"
    description = "docTR (Mindee): accurate Latin-script documents; no Arabic in its default models"
    modules = ("doctr",)
    # The default 'crnn_vgg16_bn' vocab is Latin ("french" vocab: English, French and other Latin languages).
    languages = frozenset({"en", "fr", "de", "es", "it", "pt", "nl", "da", "fi", "no", "sv", "pl", "cs", "ro"})
    licence = "Apache-2.0"

    def check(self):
        super().check()
        bad = [l for l in self.langs if not self.supports(l)]
        if bad:
            raise UnsupportedLanguage(f"doctr's default models read Latin scripts only (got {bad})")
        from ..registry.catalog import DocTRPackage

        if not DocTRPackage().installed():
            raise ModelNotInstalled("doctr")

    def read_image(self, image):
        if not hasattr(self, "_model"):
            from doctr.models import ocr_predictor

            self._model = ocr_predictor(pretrained=True)
            if self.use_gpu():
                self._model = self._model.cuda()
        page = self._model([np.asarray(image)]).pages[0]
        w, h = image.size
        lines = []
        for block in page.blocks:
            for line in block.lines:
                (x1, y1), (x2, y2) = line.geometry
                confs = [wd.confidence for wd in line.words]
                lines.append(Line(" ".join(wd.value for wd in line.words), (x1 * w, y1 * h, x2 * w, y2 * h),
                                  sum(confs) / len(confs) if confs else None))
        return lines

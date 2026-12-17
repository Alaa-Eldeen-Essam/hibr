"""Phase 0 smoke test: run each OCR engine once on the Arabic + English probe image.

Usage: python smoke.py [engine ...]   (default: every engine)
"""
import contextlib
import os
import sys
import time
import traceback

sys.stdout.reconfigure(encoding="utf-8")  # Windows console is cp1252; Arabic output crashed the old script

IMG = os.path.join(os.path.dirname(__file__), "..", "tests", "data", "invoice_ar_en.png")
TESSERACT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
MODELS = os.environ.get("HIBR_HOME", os.path.expanduser("~/.hibr"))
LLAMA_SERVER = f"{MODELS}/llama.cpp/llama-server.exe"
os.environ.setdefault("HF_HOME", f"{MODELS}/hf")
os.environ.setdefault("HF_HUB_OFFLINE", "1")


def rapidocr():
    from rapidocr import RapidOCR
    return list(RapidOCR()(IMG).txts)


def tesseract():
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = TESSERACT
    return pytesseract.image_to_string(IMG, lang="ara+eng").strip().splitlines()


def paddle():
    from paddleocr import PaddleOCR
    out = {}
    for lang in ("en", "ar"):
        ocr = PaddleOCR(lang=lang, use_doc_orientation_classify=False,
                        use_doc_unwarping=False, use_textline_orientation=False)
        out[lang] = ocr.predict(IMG)[0]["rec_texts"]
    return out


def easyocr():
    import easyocr as e
    return [r[1] for r in e.Reader(["ar", "en"], gpu=False, verbose=False,
                                       model_storage_directory=f"{MODELS}/easyocr", download_enabled=False).readtext(IMG)]


def doctr():
    from doctr.io import DocumentFile
    from doctr.models import ocr_predictor
    return ocr_predictor(pretrained=True)(DocumentFile.from_images(IMG)).render().splitlines()


@contextlib.contextmanager
def llama_server(repo, model_file, mmproj_file, *extra):
    """Start llama-server for a GGUF vision model; yield its base URL. Hibr owns this, not the engines."""
    import socket, subprocess, urllib.request
    from huggingface_hub import hf_hub_download
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    srv = subprocess.Popen([LLAMA_SERVER, "-m", hf_hub_download(repo, model_file),
                            "--mmproj", hf_hub_download(repo, mmproj_file),
                            "-ngl", "99", "--port", str(port), *extra],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(600):
            try:
                if urllib.request.urlopen(f"{url}/health").status == 200: break
            except Exception: time.sleep(0.5)
        yield url
    finally:
        srv.terminate(); srv.wait(30)


def surya():
    from PIL import Image
    with llama_server("datalab-to/surya-ocr-2.5-gguf", "surya-2.5-Q8_0.gguf", "surya-2.5-mmproj.gguf",
                      "-c", "16384", "--special", "--alias", "datalab-to/surya-ocr-2.5") as url:
        os.environ.update(SURYA_INFERENCE_BACKEND="llamacpp", SURYA_INFERENCE_URL=f"{url}/v1",
                          SURYA_INFERENCE_AUTOSTART="0")
        from surya.inference import SuryaInferenceManager
        from surya.recognition import RecognitionPredictor
        page = RecognitionPredictor(SuryaInferenceManager())([Image.open(IMG).convert("RGB")], full_page=True)[0]
        return [f"{b.label}: {b.html}" for b in page.blocks]


def nuqta():
    import base64, json, urllib.request
    with llama_server("SalahALHaismawi/Nuqta-Arabic-OCR-0.8B-GGUF", "nuqta-ocr-0.8b-Q4_K_M.gguf",
                      "nuqta-ocr-0.8b-mmproj-f16.gguf", "-c", "16384", "--jinja", "--reasoning-budget", "0") as url:
        img = base64.b64encode(open(IMG, "rb").read()).decode()
        body = {"temperature": 0, "messages": [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img}"}},
            {"type": "text", "text": "Transcribe the Arabic text in this image exactly as written. "
                                     "Include only the diacritics (tashkeel) that are visible in the image."}]}]}
        req = urllib.request.Request(f"{url}/v1/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        return json.load(urllib.request.urlopen(req, timeout=600))["choices"][0]["message"]["content"].splitlines()


ENGINES = {f.__name__: f for f in (rapidocr, tesseract, paddle, easyocr, doctr, surya, nuqta)}

if __name__ == "__main__":
    for name in sys.argv[1:] or ENGINES:
        t = time.time()
        try:
            out = ENGINES[name]()
            print(f"OK   {name:10} {time.time() - t:6.1f}s  {out}", flush=True)
        except Exception:
            print(f"FAIL {name:10} {time.time() - t:6.1f}s", flush=True)
            traceback.print_exc()

"""Hibr (حبر): pull, run and compare OCR models locally."""
from . import config as _config

_config.apply_env()

from .errors import EngineNotInstalled, HibrError, ModelNotInstalled, NoEngine, UnsupportedLanguage
from .fields import extract as extract_fields
from .ocr import OCR, list_engines, read
from .result import Line, Page, Result

__version__ = "0.10.1"
__all__ = ["OCR", "read", "extract_fields", "list_engines", "Result", "Page", "Line",
           "HibrError", "EngineNotInstalled", "ModelNotInstalled", "UnsupportedLanguage", "NoEngine"]

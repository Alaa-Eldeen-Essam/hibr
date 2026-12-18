"""Hibr (حبر): pull, run and compare OCR models locally."""
from . import config as _config

_config.apply_env()

from .errors import EngineNotInstalled, HibrError, ModelNotInstalled, NoEngine, UnsupportedLanguage
from .ocr import OCR, list_engines, read
from .result import Line, Page, Result

__version__ = "0.4.2"
__all__ = ["OCR", "read", "list_engines", "Result", "Page", "Line",
           "HibrError", "EngineNotInstalled", "ModelNotInstalled", "UnsupportedLanguage", "NoEngine"]

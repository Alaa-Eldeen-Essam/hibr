"""Engine interface. One subclass per OCR engine; each turns one page image into Lines."""
from __future__ import annotations

import importlib.util
from abc import ABC, abstractmethod
from typing import ClassVar

from PIL import Image

from ..errors import EngineNotInstalled
from ..result import Line


class Engine(ABC):
    name: ClassVar[str]
    description: ClassVar[str]
    #: Python modules the engine needs; checked by `available()`.
    modules: ClassVar[tuple[str, ...]] = ()
    #: ISO 639-1 codes the engine can read, or None for "many / model decides".
    languages: ClassVar[frozenset[str] | None] = None
    #: The default prompt for engines that read with one (vision-language models); None for classic OCR.
    #: Users can replace it (hibr.prompts); the engine reads `self.prompt`.
    prompt: str | None = None
    #: True when the engine returns layout labels and reading order itself.
    layout_aware: ClassVar[bool] = False
    licence: ClassVar[str] = ""
    #: True for engines that upload the page to an online service (gemini, mistral).
    cloud: ClassVar[bool] = False

    #: Default model tag for engines with several model sizes (e.g. nuqta:4b).
    default_variant: ClassVar[str | None] = None

    #: The provider's own response for the last page (JSON-safe), for engines that have one.
    last_raw = None

    def __init__(self, langs: list[str], device: str = "auto", variant: str | None = None):
        self.langs = langs
        self.device = device
        self.variant = variant or self.default_variant
        self.check()

    @classmethod
    def importable(cls) -> bool:
        """Do the engine's libraries import in this Python?"""
        return all(importlib.util.find_spec(m) is not None for m in cls.modules)

    @classmethod
    def available(cls) -> bool:
        """Can the engine run: here, or in its engine pack's own environment (hibr.isolation)?"""
        if cls.importable():
            return True
        from .. import isolation

        return isolation.ready(isolation.pack_for_engine(cls.name))

    @classmethod
    def supports(cls, lang: str) -> bool:
        return cls.languages is None or lang in cls.languages

    def check(self) -> None:
        """Raise EngineNotInstalled / ModelNotInstalled if the engine cannot run."""
        if not self.importable():  # built in this process: its libraries must import here
            raise EngineNotInstalled(self.name)

    @abstractmethod
    def read_image(self, image: Image.Image) -> list[Line]:
        """OCR one page image. Lines in reading order, bboxes in image pixels."""

    def use_gpu(self) -> bool:
        if self.device == "cpu":
            return False
        if self.device in ("cuda", "gpu"):
            return True
        try:
            import torch
            return torch.cuda.is_available()
        except ImportError:
            return False

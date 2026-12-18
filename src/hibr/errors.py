class HibrError(Exception):
    pass


class EngineNotInstalled(HibrError):
    def __init__(self, engine: str, hint: str = ""):
        super().__init__(f"Engine '{engine}' is not installed. {hint or f'Try: pip install hibr[{engine}]'}")
        self.engine = engine


class ModelNotInstalled(HibrError):
    def __init__(self, model: str, source: str = ""):
        super().__init__(f"Model '{model}' is not downloaded{f' ({source})' if source else ''}. "
                         f"Run: hibr pull {model}")
        self.model = model


class UnsupportedLanguage(HibrError):
    pass


class NoEngine(HibrError):
    """"auto" found no installed engine for these languages; see hibr.recommend for what to download."""

    def __init__(self, langs: list[str], details: str = ""):
        super().__init__(f"No installed engine reads {', '.join(langs)}." + (f"\n{details}" if details else ""))
        self.langs = langs

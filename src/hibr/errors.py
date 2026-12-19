class HibrError(Exception):
    pass


class EngineNotInstalled(HibrError):
    def __init__(self, engine: str, hint: str = ""):
        if not hint:
            import os  # the desktop app installs engines as packs, not with pip
            pack = engine.split("-")[0]  # paddle-vl runs on the paddle pack
            hint = (f"Install its engine pack in Models → Engine packs ({pack})." if os.environ.get("HIBR_BUNDLED") == "1"
                    else f"Try: pip install hibr[{pack}]")
        super().__init__(f"Engine '{engine}' is not installed. {hint}")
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

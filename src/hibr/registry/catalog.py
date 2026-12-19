"""Everything `hibr pull` can fetch. A package knows its files offline (paths) and online (sizes, hashes, URLs).

Names:  surya | nuqta[:0.8b|:0.8b-q8|:4b] | llama.cpp | doctr
        tesseract:<lang>[+<lang>]  easyocr:<lang>[,<lang>]  paddle:<lang>     (ISO 639-1 codes)
"""
from __future__ import annotations

import glob
import os
import platform
import shutil
import re
from dataclasses import dataclass
from pathlib import Path

from .. import config, isolation
from ..isolation import in_pack
from ..errors import HibrError
from ..languages import TESSERACT, normalize
from .download import FileSpec, head_size, http_json


class Package:
    name: str
    engine: str
    description: str
    licence: str = ""

    def paths(self) -> list[Path]:
        """Files that must exist for the package to count as installed (offline)."""
        raise NotImplementedError

    def specs(self) -> list[FileSpec]:
        """Full download plan (may use the network for sizes and hashes)."""
        raise NotImplementedError

    def installed(self) -> bool:
        return all(p.exists() for p in self.paths())

    def disk_size(self) -> int:
        return sum(p.stat().st_size for p in self.paths() if p.exists())

    def post_install(self) -> None:
        pass

    def remove(self) -> None:
        for p in self.paths():
            if p.exists():
                p.unlink()


# ------------------------------------------------------------------ GGUF vision models (Hugging Face)


@dataclass(frozen=True)
class GGUFSpec:
    repo: str
    model_file: str
    mmproj_file: str
    alias: str
    extra_args: tuple[str, ...] = ()


GGUF = {
    "surya": GGUFSpec("datalab-to/surya-ocr-2.5-gguf", "surya-2.5-Q8_0.gguf", "surya-2.5-mmproj.gguf",
                      "datalab-to/surya-ocr-2.5", ("--special",)),
    "surya:2.5-f16": GGUFSpec("datalab-to/surya-ocr-2.5-gguf", "surya-2.5.gguf", "surya-2.5-mmproj.gguf",
                              "datalab-to/surya-ocr-2.5", ("--special",)),
    "nuqta": GGUFSpec("SalahALHaismawi/Nuqta-Arabic-OCR-0.8B-GGUF", "nuqta-ocr-0.8b-Q4_K_M.gguf",
                      "nuqta-ocr-0.8b-mmproj-f16.gguf", "nuqta", ("--jinja", "--reasoning-budget", "0")),
    "nuqta:0.8b-q8": GGUFSpec("SalahALHaismawi/Nuqta-Arabic-OCR-0.8B-GGUF", "nuqta-ocr-0.8b-Q8_0.gguf",
                              "nuqta-ocr-0.8b-mmproj-f16.gguf", "nuqta", ("--jinja", "--reasoning-budget", "0")),
    "nuqta:4b": GGUFSpec("SalahALHaismawi/Nuqta-Arabic-OCR-4B-GGUF", "nuqta-ocr-4b-Q4_K_M.gguf",
                         "nuqta-ocr-4b-mmproj-f16.gguf", "nuqta", ("--jinja", "--reasoning-budget", "0")),
}
# Document OCR models published as GGUF by ggml-org (the llama.cpp team) or by their own makers.
GGUF.update({
    "glm-ocr": GGUFSpec("ggml-org/GLM-OCR-GGUF", "GLM-OCR-Q8_0.gguf", "mmproj-GLM-OCR-Q8_0.gguf", "glm-ocr"),
    "lighton-ocr": GGUFSpec("ggml-org/LightOnOCR-2-1B-GGUF", "LightOnOCR-2-1B-Q8_0.gguf",
                            "mmproj-LightOnOCR-2-1B-Q8_0.gguf", "lighton-ocr"),
    "minicpm-ocr": GGUFSpec("openbmb/MiniCPM-OCR-1.0-gguf", "MiniCPM-OCR-1_0-Q4_K_M.gguf", "mmproj-model-f16-4x.gguf",
                            "minicpm-ocr"),
    "minicpm-ocr:q8": GGUFSpec("openbmb/MiniCPM-OCR-1.0-gguf", "MiniCPM-OCR-1_0-Q8_0.gguf", "mmproj-model-f16-4x.gguf",
                               "minicpm-ocr"),
    "typhoon-ocr": GGUFSpec("typhoon-ai/typhoon-ocr2-2b-GGUF", "typhoon-ocr2-2b-Q4_K_M.gguf",
                            "mmproj-typhoon-ocr2-2b-f16.gguf", "typhoon-ocr"),
    "typhoon-ocr:q8": GGUFSpec("typhoon-ai/typhoon-ocr2-2b-GGUF", "typhoon-ocr2-2b-Q8_0.gguf",
                               "mmproj-typhoon-ocr2-2b-f16.gguf", "typhoon-ocr"),
    "dots-ocr": GGUFSpec("ggml-org/dots.ocr-GGUF", "dots.ocr-Q8_0.gguf", "mmproj-dots.ocr-Q8_0.gguf", "dots-ocr"),
    "deepseek-ocr": GGUFSpec("ggml-org/DeepSeek-OCR-GGUF", "DeepSeek-OCR-Q8_0.gguf", "mmproj-DeepSeek-OCR-Q8_0.gguf",
                             "deepseek-ocr"),
    "qianfan-ocr": GGUFSpec("ggml-org/Qianfan-OCR-GGUF", "Qianfan-OCR-Q8_0.gguf", "mmproj-Qianfan-OCR-Q8_0.gguf",
                            "qianfan-ocr"),
})
GGUF["surya:2.5-q8"] = GGUF["surya"]
GGUF["nuqta:0.8b"] = GGUF["nuqta"]

GGUF_INFO = {
    "surya": ("Surya 2.5: layout + reading order + text, 90+ languages",
              "weights: modified OpenRAIL-M (limits some commercial use)"),
    "nuqta": ("Nuqta Arabic OCR: best published Arabic accuracy", "Apache-2.0"),
    "glm-ocr": ("GLM-OCR (Zhipu AI, 0.9B): documents in Chinese, English, French, Spanish, Russian, German, Japanese, "
                "Korean", "MIT"),
    "lighton-ocr": ("LightOnOCR-2 (LightOn, 1B): fast end-to-end document OCR, European languages, Chinese, Japanese",
                    "Apache-2.0"),
    "minicpm-ocr": ("MiniCPM-OCR 1.0 (OpenBMB): Chinese and English documents", "Apache-2.0"),
    "typhoon-ocr": ("Typhoon OCR 2 (2B): Thai and English documents, layout with text", "Apache-2.0"),
    "dots-ocr": ("dots.ocr (rednote, 1.7B): multilingual document parsing", "MIT"),
    "deepseek-ocr": ("DeepSeek-OCR: multilingual document OCR", "MIT"),
    "qianfan-ocr": ("Qianfan-OCR (Baidu, 4B): documents to Markdown", "Apache-2.0"),
}


class GGUFPackage(Package):
    def __init__(self, name: str):
        self.name, self.spec = name, GGUF[name]
        self.engine = name.split(":")[0]
        self.description, self.licence = GGUF_INFO[self.engine]
        self.dir = config.home() / "gguf" / self.spec.repo.split("/")[1]

    def paths(self):
        return [self.dir / self.spec.model_file, self.dir / self.spec.mmproj_file]

    def specs(self):
        tree = {f["path"]: f for f in http_json(f"https://huggingface.co/api/models/{self.spec.repo}/tree/main")}
        out = []
        for path in self.paths():
            info = tree[path.name]
            cached = glob.glob(str(config.hf_cache() / f"models--{self.spec.repo.replace('/', '--')}"
                                   / "snapshots" / "*" / path.name))
            out.append(FileSpec(path, f"https://huggingface.co/{self.spec.repo}/resolve/main/{path.name}",
                                size=info.get("size"), sha256=(info.get("lfs") or {}).get("oid"),
                                local_sources=[Path(os.path.realpath(c)) for c in cached]))
        return out

    def remove(self):
        # The mmproj file can be shared by two quantisations of the same model: keep it if a sibling uses it.
        siblings = [n for n, s in GGUF.items() if s.repo == self.spec.repo and s.model_file != self.spec.model_file
                    and (self.dir / s.model_file).exists()]
        (self.dir / self.spec.model_file).unlink(missing_ok=True)
        if not siblings:
            (self.dir / self.spec.mmproj_file).unlink(missing_ok=True)


class HFGGUFPackage(Package):
    """Any GGUF vision model on Hugging Face: hf:<org>/<repo> (Hibr picks a Q4_K_M or Q8_0 file and the vision
    projector), or hf:<org>/<repo>/<file.gguf> to choose the file. The choice is saved next to the files, so the
    model runs offline after the pull. Hibr has not checked these models: quality and licences vary."""
    engine = "hf"
    PREFERRED = ("Q4_K_M", "Q4_K", "Q5_K_M", "Q8_0", "Q6_K", "Q4_0")

    def __init__(self, ref: str):
        parts = ref.strip("/").split("/")
        if len(parts) < 2:
            raise HibrError("Name a Hugging Face repo: e.g. `hibr pull hf:ggml-org/GLM-OCR-GGUF`")
        self.repo, self.file = "/".join(parts[:2]), "/".join(parts[2:]) or None
        self.name = f"hf:{self.repo}" + (f"/{self.file}" if self.file else "")
        self.dir = config.home() / "gguf" / ("hf--" + self.repo.replace("/", "--"))
        meta = self._meta()
        self.description = f"Hugging Face model {self.repo} (GGUF, run by llama.cpp; not checked by Hibr)"
        self.licence = meta.get("licence", "see the model card")
        self.spec = GGUFSpec(self.repo, meta.get("model_file", self.file or ""), meta.get("mmproj_file", ""), "hf",
                             ("--jinja",))

    def _meta(self) -> dict:
        try:
            import json

            return json.loads((self.dir / "hibr.json").read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return {}

    def paths(self):
        if not self.spec.model_file or not self.spec.mmproj_file:
            return [self.dir / "hibr.json"]
        return [self.dir / self.spec.model_file, self.dir / self.spec.mmproj_file, self.dir / "hibr.json"]

    def specs(self):
        import json

        info = http_json(f"https://huggingface.co/api/models/{self.repo}?blobs=true")
        files = {s["rfilename"]: s for s in info.get("siblings", []) if s["rfilename"].endswith(".gguf")}
        mmproj = sorted((f for f in files if "mmproj" in f.lower()), key=lambda f: ("f16" not in f.lower(), f))
        models = [f for f in files if "mmproj" not in f.lower()]
        if not mmproj:
            raise HibrError(f"{self.repo} has no mmproj (vision) file: it is not a vision model llama.cpp can run")
        if self.file:
            if self.file not in files:
                raise HibrError(f"{self.repo} has no file {self.file}. GGUF files: {', '.join(sorted(models))}")
            model = self.file
        else:
            ranked = [f for q in self.PREFERRED for f in models if q.lower() in f.lower()]
            model = (ranked or sorted(models, key=lambda f: files[f].get("size") or 0))[0] if models else None
        if not model:
            raise HibrError(f"{self.repo} has no GGUF model file")
        licence = (info.get("cardData") or {}).get("license") or "see the model card"
        self.spec = GGUFSpec(self.repo, model, mmproj[0], "hf", ("--jinja",))
        self.licence = licence
        out = []
        for f in (model, mmproj[0]):
            lfs = files[f].get("lfs") or {}
            out.append(FileSpec(self.dir / f, f"https://huggingface.co/{self.repo}/resolve/main/{f}",
                                size=files[f].get("size") or lfs.get("size"), sha256=lfs.get("sha256")))
        return out

    def post_install(self):
        """Remember which files were chosen, so the model runs offline from now on."""
        import json

        (self.dir / "hibr.json").write_text(json.dumps({"repo": self.repo, "model_file": self.spec.model_file,
                                                        "mmproj_file": self.spec.mmproj_file,
                                                        "licence": self.licence}), encoding="utf-8")

    def remove(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    @classmethod
    def installed_ones(cls) -> list["HFGGUFPackage"]:
        root = config.home() / "gguf"
        out = []
        for meta in sorted(root.glob("hf--*/hibr.json")) if root.exists() else []:
            try:
                import json

                pkg = cls(json.loads(meta.read_text(encoding="utf-8"))["repo"])
            except (ValueError, KeyError, HibrError):
                continue
            if pkg.installed():
                out.append(pkg)
        return out


# ------------------------------------------------------------------ llama.cpp runtime (GitHub releases)


class LlamaCppPackage(Package):
    name = engine = "llama.cpp"
    description = "llama.cpp server: runs the GGUF vision models (Surya, Nuqta) on GPU (Vulkan/Metal) or CPU"
    licence = "MIT"

    def __init__(self):
        self.dir = config.home() / "llama.cpp"

    def paths(self):
        return [self.dir / ("llama-server.exe" if os.name == "nt" else "llama-server")]

    def _asset_suffix(self) -> str:
        system, machine = platform.system(), platform.machine().lower()
        arm = machine in ("arm64", "aarch64")
        if system == "Windows":
            return "bin-win-vulkan-arm64.zip" if arm else "bin-win-vulkan-x64.zip"
        if system == "Darwin":
            return "bin-macos-arm64.tar.gz" if arm else "bin-macos-x64.tar.gz"
        return "bin-ubuntu-vulkan-arm64.tar.gz" if arm else "bin-ubuntu-vulkan-x64.tar.gz"

    def specs(self):
        api = "https://api.github.com/repos/ggml-org/llama.cpp/releases"
        release = http_json(f"{api}/latest")
        suffix = self._asset_suffix()
        asset = next((a for a in release["assets"] if a["name"].endswith(suffix)), None)
        nightly = re.search(r"releases/tag/(b\d+)", release.get("body") or "")
        if asset is None and nightly:  # versioned releases (v1.x) link to the nightly build that has the binaries
            release = http_json(f"{api}/tags/{nightly.group(1)}")
            asset = next((a for a in release["assets"] if a["name"].endswith(suffix)), None)
        if asset is None:
            raise HibrError(f"No llama.cpp build '{suffix}' in release {release['tag_name']}"
                            + (" (llama.cpp no longer publishes Intel Mac builds; use an Apple silicon Mac or "
                               "your own model server)" if suffix == "bin-macos-x64.tar.gz" else ""))
        digest = (asset.get("digest") or "").removeprefix("sha256:") or None
        self._tag = release["tag_name"]
        return [FileSpec(self.dir / "_download" / asset["name"], asset["browser_download_url"],
                         size=asset["size"], sha256=digest)]

    def post_install(self):
        archive = next((self.dir / "_download").iterdir())
        shutil.unpack_archive(str(archive), str(self.dir))
        found = next(self.dir.rglob(self.paths()[0].name))
        if found.parent != self.dir:  # tarballs keep a build/bin folder: flatten it
            for item in found.parent.iterdir():
                shutil.move(str(item), str(self.dir / item.name))
        shutil.rmtree(self.dir / "_download")
        (self.dir / "VERSION").write_text(getattr(self, "_tag", "unknown"))

    def disk_size(self):
        return sum(p.stat().st_size for p in self.dir.rglob("*") if p.is_file()) if self.dir.exists() else 0

    def remove(self):
        shutil.rmtree(self.dir, ignore_errors=True)


# ------------------------------------------------------------------ Tesseract language data (GitHub)


class TesseractPackage(Package):
    engine = "tesseract"
    licence = "Apache-2.0"

    def __init__(self, langs: list[str]):
        self.codes = [TESSERACT.get(l, l) for l in langs]
        self.name = "tesseract:" + "+".join(langs)
        self.description = f"Tesseract language data: {', '.join(self.codes)} (tessdata, standard models)"
        self.dir = config.home() / "tesseract" / "tessdata"

    def paths(self):
        return [self.dir / f"{c}.traineddata" for c in self.codes]

    def specs(self):
        system = Path(config.tesseract_binary() or "").parent / "tessdata"
        out = []
        for path in self.paths():
            meta = http_json(f"https://api.github.com/repos/tesseract-ocr/tessdata/contents/{path.name}")
            out.append(FileSpec(path, meta["download_url"], size=meta["size"],
                                local_sources=[system / path.name]))
        return out


# ------------------------------------------------------------------ EasyOCR (GitHub releases)


EASYOCR_CODES = {"zh": "ch_sim", "zh-tw": "ch_tra", "sr": "rs_cyrillic"}


@in_pack("easyocr", "easyocr")
def easyocr_model_keys(langs: list[str]) -> list[tuple[str, str]]:
    """Mirror of easyocr.Reader's own choice: [(group, model_key)] for the detector and recogniser."""
    from easyocr import config as ec

    lang_list = [EASYOCR_CODES.get(l, l) for l in langs]
    order = [("th", "gen1", "thai_g1"), ("ch_tra", "gen1", "zh_tra_g1"), ("ch_sim", "gen2", "zh_sim_g2"),
             ("ja", "gen2", "japanese_g2"), ("ko", "gen2", "korean_g2"), ("ta", "gen1", "tamil_g1"),
             ("te", "gen2", "telugu_g2"), ("kn", "gen2", "kannada_g2")]
    if lang_list == ["en"]:
        rec = ("gen2", "english_g2")
    else:
        rec = next(((g, k) for code, g, k in order if code in lang_list), None)
        if rec is None:
            groups = [(ec.bengali_lang_list, "gen1", "bengali_g1"), (ec.arabic_lang_list, "gen1", "arabic_g1"),
                      (ec.devanagari_lang_list, "gen1", "devanagari_g1"), (ec.cyrillic_lang_list, "gen2", "cyrillic_g2")]
            rec = next(((g, k) for codes, g, k in groups if set(lang_list) & set(codes)), ("gen2", "latin_g2"))
    unknown = set(lang_list) - set(ec.all_lang_list)
    if unknown:
        raise HibrError(f"EasyOCR does not read {sorted(unknown)}")
    return [("detection", "craft"), rec]


class EasyOCRPackage(Package):
    engine = "easyocr"
    licence = "Apache-2.0"

    def __init__(self, langs: list[str]):
        self.langs = langs
        self.name = "easyocr:" + ",".join(langs)
        self.dir = config.home() / "easyocr"
        self.description = "EasyOCR detector + recogniser for " + ", ".join(langs)

    def _models(self):
        return _easyocr_models(self.langs)

    def paths(self):
        return [self.dir / m["filename"] for m in self._models()]

    def specs(self):
        return [FileSpec(self.dir / m["filename"], m["url"], size=head_size(m["url"]), md5=m["md5sum"],
                         unzip_member=m["filename"],
                         local_sources=[Path.home() / ".EasyOCR" / "model" / m["filename"]])
                for m in self._models()]

    def remove(self):
        # The CRAFT detector is shared by every EasyOCR language pack; remove only the recogniser.
        for p in self.paths()[1:]:
            p.unlink(missing_ok=True)


# ------------------------------------------------------------------ PaddleOCR (Hugging Face: PaddlePaddle/<model>)


PADDLE_CODES = {"zh": "ch", "zh-tw": "chinese_cht", "ja": "japan", "ko": "korean", "sr": "rs_cyrillic"}

# Extra Paddle model sets beyond the per-language detector + recogniser.
PADDLE_SETS = {
    "paddle-server": (["PP-OCRv5_server_det", "PP-OCRv5_server_rec"],
                      "PaddleOCR server models: most accurate Chinese, English and Japanese (use paddle:server)"),
    "paddle-fix": (["PP-LCNet_x1_0_doc_ori", "PP-LCNet_x1_0_textline_ori", "UVDoc"],
                   "Turn and straighten photos: page orientation, text-line orientation, unwarping (use paddle:fix)"),
    "paddle-layout": (["PP-DocLayoutV3"],
                      "Layout model: titles, headers, tables, figures and reading order for every engine (--layout)"),
    "paddle-vl": (["PaddleOCR-VL-1.5", "PP-DocLayoutV3"],
                  "PaddleOCR-VL 1.5: 0.9B vision-language document parser (needs paddlex[ocr])"),
}


@in_pack("paddle", "paddleocr")
def paddle_model_names(lang: str, version: str | None = None) -> tuple[str, str]:
    from paddleocr._pipelines.ocr import PaddleOCR

    det, rec = PaddleOCR._get_ocr_model_names(None, PADDLE_CODES.get(lang, lang), version)
    if not det:
        raise HibrError(f"PaddleOCR has no {version or ''} model for '{lang}'".replace("  ", " "))
    return det, rec


def paddle_model_dir(model: str) -> Path:
    return config.home() / "paddle" / "official_models" / model


class PaddleModels(Package):
    """Any list of PaddleX models, fetched from huggingface.co/PaddlePaddle/<model>."""
    engine = "paddle"
    licence = "Apache-2.0"

    def __init__(self, name: str, models: list[str], description: str, shared: int = 0):
        self.name, self.models, self.description = name, models, description
        self.shared = shared  # how many leading models other packages also use (kept on remove)
        self.dir = config.home() / "paddle" / "official_models"

    def _files(self, model: str) -> list[dict]:
        return [f for f in http_json(f"https://huggingface.co/api/models/PaddlePaddle/{model}/tree/main?recursive=true")
                if f["type"] == "file" and not f["path"].startswith(".") and f["path"].lower() != "readme.md"]

    def paths(self):
        # Offline marker: every PaddleX model folder holds an inference.yml (VL models: config.json).
        return [self.dir / m / ("config.json" if "-VL" in m else "inference.yml") for m in self.models]

    def specs(self):
        out = []
        for model in self.models:
            for f in self._files(model):
                dest = self.dir / model / f["path"]
                out.append(FileSpec(dest, f"https://huggingface.co/PaddlePaddle/{model}/resolve/main/{f['path']}",
                                    size=f.get("size"), sha256=(f.get("lfs") or {}).get("oid"),
                                    local_sources=[Path.home() / ".paddlex" / "official_models" / model / f["path"]]))
        return out

    def disk_size(self):
        return sum(p.stat().st_size for m in self.models if (self.dir / m).exists()
                   for p in (self.dir / m).rglob("*") if p.is_file())

    def remove(self):
        for m in self.models[self.shared:]:
            shutil.rmtree(self.dir / m, ignore_errors=True)


class PaddlePackage(PaddleModels):
    """paddle:<lang> (detector + recogniser for one language); paddle-v3:<lang> for the older PP-OCRv3 models."""

    def __init__(self, langs: list[str], version: str | None = None):
        if len(langs) != 1:
            raise HibrError("paddle packs hold one language: e.g. `hibr pull paddle:ar`")
        self.lang = langs[0]
        det, rec = paddle_model_names(self.lang, version)
        prefix = "paddle-v3" if version == "PP-OCRv3" else "paddle"
        super().__init__(f"{prefix}:{self.lang}", [det, rec], "PaddleOCR detector + recogniser: " + f"{det} + {rec}",
                         shared=1)  # detection models are shared across languages


# ------------------------------------------------------------------ docTR (Mindee)


class DocTRPackage(Package):
    name = engine = "doctr"
    description = "docTR FAST detector + CRNN recogniser (Latin scripts)"
    licence = "Apache-2.0"
    FILES = [("fast_base-688a8b34.pt", "https://doctr-static.mindee.com/models?id=v0.8.1/fast_base-688a8b34.pt&src=0"),
             ("crnn_vgg16_bn-0417f351.pt",
              "https://doctr-static.mindee.com/models?id=v0.12.0/crnn_vgg16_bn-0417f351.pt&src=0")]

    def __init__(self):
        self.dir = config.home() / "doctr" / "models"

    def paths(self):
        return [self.dir / name for name, _ in self.FILES]

    def specs(self):
        return [FileSpec(self.dir / name, url, size=head_size(url), sha256_prefix=name.rsplit("-", 1)[1][:8],
                         local_sources=[Path.home() / ".cache" / "doctr" / "models" / name])
                for name, url in self.FILES]


# ------------------------------------------------------------------ lookup


def resolve(name: str) -> Package:
    if name.strip().lower().startswith("hf:"):  # Hugging Face ids keep their case
        return HFGGUFPackage(name.strip()[3:])
    name = name.strip().lower()
    base, _, tag = name.partition(":")
    if name in GGUF:
        return GGUFPackage(name)
    if base == "hf":
        return HFGGUFPackage(name.split(":", 1)[1])
    if base in ("llama.cpp", "llamacpp", "llama"):
        return LlamaCppPackage()
    if base == "doctr":
        return DocTRPackage()
    if name in PADDLE_SETS:
        models, description = PADDLE_SETS[name]
        return PaddleModels(name, models, description, shared=1 if name == "paddle-vl" else 0)
    if base == "paddle-v3":
        if not tag:
            raise HibrError("Name a language: e.g. `hibr pull paddle-v3:ar`")
        return PaddlePackage(normalize(tag), "PP-OCRv3")
    if base in ("tesseract", "easyocr", "paddle"):
        if not tag:
            raise HibrError(f"Name a language: e.g. `hibr pull {base}:ar`")
        langs = normalize(tag.replace("+", ","))
        return {"tesseract": TesseractPackage, "easyocr": EasyOCRPackage, "paddle": PaddlePackage}[base](langs)
    raise HibrError(f"Unknown model '{name}'. See `hibr catalog`.")


CATALOG = [
    ("surya", "Surya 2.5 Q8 (layout + text, 90+ languages)", "~0.84 GB"),
    ("surya:2.5-f16", "Surya 2.5 full precision", "~1.39 GB"),
    ("lighton-ocr", "LightOnOCR-2 1B: fast end-to-end document OCR", "~1.09 GB"),
    ("glm-ocr", "GLM-OCR 0.9B: documents in 8 languages", "~1.43 GB"),
    ("dots-ocr", "dots.ocr 1.7B: multilingual document parsing", "~3.24 GB"),
    ("deepseek-ocr", "DeepSeek-OCR: multilingual document OCR", "~3.57 GB"),
    ("qianfan-ocr", "Qianfan-OCR 4B: documents to Markdown", "~5.05 GB"),
    ("minicpm-ocr", "MiniCPM-OCR 1.0 Q4 (Chinese and English); minicpm-ocr:q8 for full quality", "~1.43 GB"),
    ("typhoon-ocr", "Typhoon OCR 2 Q4: Thai and English, layout with text; typhoon-ocr:q8", "~1.94 GB"),
    ("nuqta", "Nuqta Arabic OCR 0.8B Q4 (alias nuqta:0.8b)", "~0.77 GB"),
    ("nuqta:0.8b-q8", "Nuqta Arabic OCR 0.8B Q8", "~1.08 GB"),
    ("nuqta:4b", "Nuqta Arabic OCR 4B Q4 (most accurate, needs ~5 GB VRAM)", "~3.57 GB"),
    ("llama.cpp", "Runtime for the GGUF models above", "~0.03 GB"),
    ("paddle:<lang>", "PaddleOCR: one pack per language, e.g. paddle:ar, paddle:fr", "~0.07-0.2 GB"),
    ("easyocr:<langs>", "EasyOCR: several languages in one pass, e.g. easyocr:ar,en", "~0.1-0.3 GB"),
    ("tesseract:<langs>", "Tesseract language data, e.g. tesseract:ar+en", "~1-20 MB each"),
    ("paddle-server", "PaddleOCR server models, most accurate zh/en/ja (paddle:server)", "~0.17 GB"),
    ("paddle-fix", "Turn and straighten phone photos (paddle:fix)", "~0.04 GB"),
    ("paddle-layout", "Layout + reading order for every engine (--layout)", "~0.13 GB"),
    ("paddle-vl", "PaddleOCR-VL 1.5 document parser, 0.9B (needs paddlex[ocr])", "~1.9 GB"),
    ("paddle-v3:<lang>", "Older, smaller PP-OCRv3 models, one pack per language, e.g. paddle-v3:ar", "~0.01 GB"),
    ("doctr", "docTR (Latin scripts)", "~0.13 GB"),
]


class FilesPackage(Package):
    """Model files on disk whose engine package is not installed (paddle, easyocr): listed so the user sees them and
    their size; using them needs the engine pack."""

    def __init__(self, name: str, engine: str, paths: list[Path], description: str, licence: str = "Apache-2.0"):
        self.name, self.engine, self._paths, self.licence = name, engine, paths, licence
        self.description = description

    def paths(self):
        return self._paths

    def disk_size(self):
        return sum((sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.is_dir() else p.stat().st_size)
                   for p in self._paths if p.exists())

    def remove(self):
        for p in self._paths:
            shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)


def _has(module: str, pack: str | None = None) -> bool:
    """Can Hibr use this library: here, or in its engine pack's own environment?"""
    import importlib.util

    return importlib.util.find_spec(module) is not None or isolation.ready(pack)


@in_pack("easyocr", "easyocr")
def _easyocr_models(langs: list[str]) -> list[dict]:
    """EasyOCR's own entries (filename, url, ...) for the detector and recogniser these languages use."""
    from easyocr import config as ec

    return [ec.detection_models[key] if group == "detection" else ec.recognition_models[group][key]
            for group, key in easyocr_model_keys(langs)]


@in_pack("easyocr", "easyocr")
def _easyocr_installed_keys(files: list[str]) -> list[str]:
    """EasyOCR recogniser keys whose files (and the shared detector) are in the models folder."""
    from easyocr import config as ec

    have = set(files)
    return [key for group in ("gen1", "gen2") for key, m in ec.recognition_models[group].items()
            if m["filename"] in have and "craft_mlt_25k.pth" in have]


def installed_packages() -> list[Package]:
    """Scan HIBR_HOME and return every installed package."""
    home = config.home()
    found: list[Package] = []
    seen_files = set()
    for name in GGUF:  # aliases (surya:2.5-q8 = surya) point at the same file and are listed once
        pkg = GGUFPackage(name)
        if pkg.installed() and pkg.paths()[0] not in seen_files:
            seen_files.add(pkg.paths()[0])
            found.append(pkg)
    found += HFGGUFPackage.installed_ones()
    for pkg in (LlamaCppPackage(), DocTRPackage()):
        if pkg.installed():
            found.append(pkg)
    tess = home / "tesseract" / "tessdata"
    inv = {v: k for k, v in TESSERACT.items()}
    if tess.exists():
        for f in sorted(tess.glob("*.traineddata")):
            found.append(TesseractPackage([inv.get(f.stem, f.stem)]))
    for set_name, (models, description) in PADDLE_SETS.items():
        pkg = PaddleModels(set_name, models, description)
        if pkg.installed():
            found.append(pkg)
    set_models = {m for models, _ in PADDLE_SETS.values() for m in models}
    paddle_dir = home / "paddle" / "official_models"
    if paddle_dir.exists() and not _has("paddleocr", "paddle"):  # the app without the paddle pack: list the files as they are
        for d in sorted(p for p in paddle_dir.iterdir() if p.is_dir() and "_rec" in p.name and p.name not in set_models):
            lang = _paddle_lang_for(d.name) or d.name
            v3 = "_PP-OCRv3_" in d.name
            found.append(FilesPackage(f"paddle{'-v3' if v3 else ''}:{lang}", "paddle", [d],
                                      "PaddleOCR model files (install the paddle engine pack to use them)"))
    elif paddle_dir.exists():
        for model in sorted(p.name for p in paddle_dir.iterdir() if p.is_dir() and "_PP-OCRv3_" in p.name):
            lang = _paddle_lang_for(model)
            try:
                pkg = PaddlePackage([lang], "PP-OCRv3") if lang else None
            except HibrError:
                pkg = None
            if pkg and pkg.installed() and pkg.name not in {p.name for p in found}:
                found.append(pkg)
        for model in sorted(p.name for p in paddle_dir.iterdir()
                            if p.is_dir() and "_rec" in p.name and p.name not in set_models and "_PP-OCRv3_" not in p.name):
            lang = _paddle_lang_for(model)
            if lang:
                try:
                    pkg = PaddlePackage([lang])
                except HibrError:
                    continue
                if pkg.installed() and pkg.name not in {p.name for p in found}:
                    found.append(pkg)
    easy = home / "easyocr"
    if easy.exists() and not _has("easyocr", "easyocr"):
        for f in sorted(p for p in easy.glob("*.pth") if p.name != "craft_mlt_25k.pth"):
            found.append(FilesPackage(f"easyocr:{f.stem}", "easyocr", [f],
                                      "EasyOCR model file (install the easyocr engine pack to use it)"))
    elif easy.exists():
        for key in _easyocr_installed_keys(sorted(p.name for p in easy.glob("*.pth"))):
            found.append(_easyocr_pack_for(key))
    return found


_PADDLE_REC_LANG = {"arabic": "ar", "eslav": "ru", "cyrillic": "ru", "devanagari": "hi", "korean": "ko",
                    "japan": "ja", "latin": "fr", "en": "en", "ta": "ta", "te": "te", "th": "th", "el": "el"}


def _paddle_lang_for(rec_model: str) -> str | None:
    prefix = rec_model.split("_PP-OCR")[0]
    if prefix.startswith("PP-OCR"):
        return "en"  # PP-OCRv6 multi-language Chinese + English model
    return _PADDLE_REC_LANG.get(prefix)


_EASYOCR_KEY_LANG = {"english_g2": "en", "arabic_g1": "ar", "latin_g2": "fr", "cyrillic_g2": "ru",
                     "devanagari_g1": "hi", "bengali_g1": "bn", "thai_g1": "th", "zh_tra_g1": "zh-tw",
                     "zh_sim_g2": "zh", "japanese_g2": "ja", "korean_g2": "ko", "tamil_g1": "ta",
                     "telugu_g2": "te", "kannada_g2": "kn"}


def _easyocr_pack_for(key: str) -> Package:
    pkg = EasyOCRPackage([_EASYOCR_KEY_LANG.get(key, "en")])
    pkg.name = f"easyocr:{pkg.langs[0]}"
    return pkg

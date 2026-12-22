# Contributing to Hibr

Thanks for helping. Hibr is young, so issues with a sample image and the command you ran are the most useful
contribution right now.

## Set up

```bash
git clone https://github.com/Alaa-Eldeen-Essam/hibr && cd hibr
pip install -e ".[all,server,pdf,dev]"
pytest -m "not slow"          # fast tests, no models needed
pytest -m slow                # real engines; needs models in HIBR_HOME (hibr pull ...)
```

Desktop app: `cd desktop && npm install && npx tauri dev`.

## Adding an engine

1. Subclass `hibr.engines.base.Engine` and implement `read_image(image) -> list[Line]` (boxes in page pixels).
2. Register it in `hibr/engines/__init__.py`.
3. If it needs model files, add a package to `hibr/registry/catalog.py` so `hibr pull` can show its files and sizes
   before downloading. Engines must never download models on their own.
4. Add a test in `tests/test_engines.py` (marked `slow`).
5. Add it to the engines table in `README.md` and to `CHANGELOG.md`.

## Extending Hibr without changing it

Field lists, clean-ups, app pages and API routes can live in a package of their own: see
[Add-ons](README.md#add-ons) and the top of [addons.py](src/hibr/addons.py).

## Rules of thumb

- Models are never downloaded silently; every download goes through `hibr pull`.
- Cloud engines are never used by `auto`.
- Report only measured numbers in docs and pull requests.
- Docs ship with the change: update `README.md` (it is also the page on PyPI, so use full links, not relative ones)
  and add a line to `CHANGELOG.md` in the same pull request. Never write a version number into the README text; the
  badges show it.

"""``python -m salad_studio`` starts the studio's server and opens the page."""
from __future__ import annotations

import sys
from pathlib import Path

for _p in (Path(__file__).resolve().parents[1], Path(__file__).resolve().parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import run_salad_studio  # noqa: E402; F401  the loader binds the stores first
from salad_studio.web import app  # noqa: E402


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--prefetch-cutout" in args:
        from salad_studio import cutout

        print(f"Background-removal model {cutout.DEFAULT_MODEL} is in {cutout.prefetch()}")
        return
    port = 0
    for idx, arg in enumerate(args):
        if arg == "--port" and idx + 1 < len(args) and args[idx + 1].isdigit():
            port = int(args[idx + 1])
        elif arg.isdigit() and "--port" not in args[:idx]:
            port = int(arg)
    headless = "--headless" in args
    if headless:
        app.run(port=port, open_browser=False, dist=None, launched_by="cli")
    else:
        app.run(port=port, open_browser="--no-open" not in args)


if __name__ == "__main__":
    main()

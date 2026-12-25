"""Persisted Prompt Editor request JSON so you can reuse earlier jobs.

Stored under ``~/.config/salad/studio-prompt-history.json`` (not git).
Table UI shows prompt text + a stats column; reuse restores the full request.
"""
from __future__ import annotations

import copy
import json
import secrets
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import atomic  # noqa: E402  the leaf modules are imported top-level

HISTORY_PATH = (Path(__import__("os").environ["SACLI_STORE_ROOT"]).expanduser() if __import__("os").environ.get("SACLI_STORE_ROOT") else Path.home() / ".config" / "salad") / "studio-prompt-history.json"
THUMBS_DIR = (Path(__import__("os").environ["SACLI_STORE_ROOT"]).expanduser() if __import__("os").environ.get("SACLI_STORE_ROOT") else Path.home() / ".config" / "salad") / "studio-prompt-thumbs"
MAX_ENTRIES = 100
THUMB_SIZE = (48, 48)


# Parsed rows keyed by the file's identity. A page read is a copy, so a
# caller's edit cannot mutate the cache; a save clears it.
_CACHE: tuple[str, int, int, list[dict[str, Any]]] | None = None
_LOCK = threading.RLock()


def _load() -> list[dict[str, Any]]:
    global _CACHE
    with _LOCK:
        try:
            stat = HISTORY_PATH.stat()
        except OSError:
            return []
        key = (str(HISTORY_PATH), stat.st_mtime_ns, stat.st_size)
        if _CACHE is not None and _CACHE[:3] == key:
            return copy.deepcopy(_CACHE[3])
        try:
            data = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        if not isinstance(data, list):
            return []
        out: list[dict[str, Any]] = []
        for row in data:
            if not isinstance(row, dict):
                continue
            text = str(row.get("text") or "").strip()
            req = row.get("request")
            if not isinstance(req, dict):
                req = None
            if not text and req is not None:
                text = prompt_text_of(req)
            if not text and req is None:
                continue
            entry: dict[str, Any] = {"text": text, "ts": int(row.get("ts") or 0)}
            if row.get("key"):
                entry["key"] = str(row.get("key"))
            if req is not None:
                entry["request"] = req
            if row.get("profile"):
                entry["profile"] = str(row.get("profile"))
            if row.get("gateway"):
                entry["gateway"] = str(row.get("gateway"))
            if row.get("image"):
                entry["image"] = str(row.get("image"))
            if rating_of(row):
                entry["rating"] = rating_of(row)
            out.append(entry)
        _CACHE = (*key, out)
        return out


def _save(rows: list[dict[str, Any]]) -> None:
    global _CACHE
    with _LOCK:
        atomic.write_text(HISTORY_PATH, json.dumps(rows, indent=2) + "\n")
        _CACHE = None


def list_prompts() -> list[dict[str, Any]]:
    return _load()


def _canon(req: dict[str, Any] | None) -> str:
    if not isinstance(req, dict):
        return ""
    return json.dumps(req, sort_keys=True, separators=(",", ":"))


def prompt_text_of(body: dict[str, Any] | None) -> str:
    prompt = body.get("prompt") if isinstance(body, dict) else None
    if not isinstance(prompt, dict):
        return ""
    best = ""
    for node in prompt.values():
        if not isinstance(node, dict) or node.get("class_type") != "CLIPTextEncode":
            continue
        text = str((node.get("inputs") or {}).get("text") or "")
        if len(text.strip()) > len(best.strip()):
            best = text
    return best


def _redact_request(body: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(body)
    # The documented Salad request shape carries a ``credentials`` block with a
    # Bearer token. It is a secret, and nothing in the history needs it.
    out.pop("credentials", None)
    prompt = out.get("prompt")
    if not isinstance(prompt, dict):
        return out
    try:
        from lora_store import strip_civitai_token
    except ImportError:
        strip_civitai_token = None  # type: ignore[assignment]
    for node in prompt.values():
        if not isinstance(node, dict):
            continue
        inputs = node.get("inputs")
        if not isinstance(inputs, dict):
            continue
        for key, value in list(inputs.items()):
            if isinstance(value, str) and strip_civitai_token is not None:
                inputs[key] = strip_civitai_token(value)
    return out


def redact_request(body: dict[str, Any]) -> dict[str, Any]:
    """Copy of a request body with Civitai tokens stripped from LoRA URLs.

    Public so every store that persists a request (history, prompt catalog)
    strips tokens the same way.
    """
    return _redact_request(body)


def _lora_label(name: str, strength: Any) -> str:
    raw = (name or "").strip()
    if "civitai.com" in raw.lower() and "/download/models/" in raw.lower():
        vid = raw.split("/download/models/", 1)[-1].split("?", 1)[0].strip("/")
        label = f"civitai:{vid}" if vid else "civitai"
    else:
        path = urlparse(raw).path if "://" in raw else raw.replace("\\", "/")
        label = path.rsplit("/", 1)[-1] or raw
        if label.lower().endswith(".safetensors"):
            label = label[: -len(".safetensors")]
    try:
        st = float(strength)
    except (TypeError, ValueError):
        st = 1.0
    if st != 1.0:
        return f"{label}@{st:g}"
    return label


def request_stats(body: dict[str, Any] | None) -> str:
    """Compact graph fingerprint for the history table."""
    if not isinstance(body, dict):
        return ""
    prompt = body.get("prompt")
    if not isinstance(prompt, dict):
        return ""
    n = len(prompt)
    loras: list[str] = []
    width = height = steps = cfg = None
    sampler = sched = None
    for node in prompt.values():
        if not isinstance(node, dict):
            continue
        cls = str(node.get("class_type") or "")
        inputs = node.get("inputs") if isinstance(node.get("inputs"), dict) else {}
        if cls == "LoraLoader":
            loras.append(
                _lora_label(
                    str(inputs.get("lora_name") or ""),
                    inputs.get("strength_model"),
                )
            )
        elif cls in (
            "EmptyFlux2LatentImage",
            "EmptyLatentImage",
            "EmptySD3LatentImage",
        ):
            width = inputs.get("width", width)
            height = inputs.get("height", height)
        elif cls == "Flux2Scheduler":
            steps = inputs.get("steps", steps)
            width = inputs.get("width", width)
            height = inputs.get("height", height)
            sched = "flux2"
        elif cls == "BasicScheduler":
            steps = inputs.get("steps", steps)
            sched = str(inputs.get("scheduler") or "simple")
        elif cls == "KSampler":
            steps = inputs.get("steps", steps)
            sampler = inputs.get("sampler_name") or sampler
        elif cls == "CFGGuider":
            cfg = inputs.get("cfg")
        elif cls == "KSamplerSelect":
            sampler = inputs.get("sampler_name") or sampler
    bits = [f"{n} nodes"]
    if loras:
        shown = ", ".join(loras[:3])
        extra = f"+{len(loras) - 3}" if len(loras) > 3 else ""
        noun = "LoRA" if len(loras) == 1 else "LoRAs"
        bits.append(f"{len(loras)} {noun} ({shown}{extra})")
    else:
        bits.append("no LoRA")
    if width not in (None, "") and height not in (None, ""):
        bits.append(f"{width}×{height}")
    if steps not in (None, ""):
        bits.append(f"{steps} steps")
    if cfg not in (None, ""):
        bits.append(f"cfg {cfg}")
    if sampler:
        bits.append(str(sampler))
    if sched:
        bits.append(str(sched))
    return " · ".join(bits)


def add_prompt(text: str) -> dict[str, Any] | None:
    raw = (text or "").strip()
    if not raw:
        return None
    rows = _load()
    if rows and rows[0].get("text") == raw and "request" not in rows[0]:
        return rows[0]
    entry = {"text": raw, "ts": int(time.time())}
    rows.insert(0, entry)
    _save(rows[:MAX_ENTRIES])
    return entry


def add_request(
    body: dict[str, Any],
    *,
    profile: str = "",
    gateway: str = "",
) -> dict[str, Any] | None:
    """Newest-first. Consecutive identical request JSON is not duplicated."""
    if not isinstance(body, dict) or "prompt" not in body:
        return None
    req = _redact_request(body)
    text = prompt_text_of(req).strip()
    if not text:
        return None
    rows = _load()
    if rows and _canon(rows[0].get("request") if isinstance(rows[0].get("request"), dict) else None) == _canon(req):
        return rows[0]
    entry: dict[str, Any] = {"text": text, "request": req, "ts": int(time.time()),
                             "key": secrets.token_hex(6)}
    if profile:
        entry["profile"] = profile
    if gateway:
        entry["gateway"] = gateway
    rows.insert(0, entry)
    _save(rows[:MAX_ENTRIES])
    return entry


def rate(index: int, stars: int) -> bool:
    """Set a row's 0-5 star rating. 0 clears it; False when the row is gone.

    The rating is the only judgement the studio keeps about a render, so it
    travels with the row (and its thumbnail), not in a separate file that can
    drift from the history it describes.
    """
    rows = _load()
    try:
        row = rows[int(index)]
    except (IndexError, TypeError, ValueError):
        return False
    value = max(0, min(int(stars), 5))
    if value:
        row["rating"] = value
    else:
        row.pop("rating", None)
    _save(rows)
    return True


def rating_of(row: dict[str, Any]) -> int:
    """0-5. Any junk in the store reads as unrated rather than raising."""
    try:
        return max(0, min(int(row.get("rating") or 0), 5))
    except (TypeError, ValueError):
        return 0


def remove_at(index: int) -> None:
    rows = _load()
    if 0 <= index < len(rows):
        _unlink_thumb(rows[index].get("image"))
        rows.pop(index)
        _save(rows)


def clear_thumbs() -> int:
    """Delete Prompt History thumbnail JPEGs and drop ``image`` fields. Keep rows."""
    n = 0
    if THUMBS_DIR.is_dir():
        for path in THUMBS_DIR.glob("*.jpg"):
            try:
                path.unlink()
                n += 1
            except OSError:
                continue
    rows = _load()
    changed = False
    for row in rows:
        if row.get("image"):
            row["image"] = ""
            changed = True
    if changed:
        _save(rows)
    return n


def _unlink_thumb(path: Any) -> None:
    raw = str(path or "").strip()
    if not raw:
        return
    p = Path(raw)
    try:
        if p.is_file() and THUMBS_DIR.resolve() in p.resolve().parents:
            p.unlink()
    except OSError:
        return


def write_thumb(src: Path, *, ts: int | None = None, key: str = "") -> Path | None:
    """Save a 48×48 JPEG under THUMBS_DIR. None if the source cannot be read."""
    path = Path(src)
    if not path.is_file():
        return None
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        im = Image.open(path)
        if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
            # A black subject on a dark plate leaves no silhouette once a cutout's
            # alpha is dropped. RGB keeps one, as the plain renders always did.
            im = im.convert("RGBA")
            box = im.getbbox() or (0, 0, *im.size)
            bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
            bg.paste(im, mask=im.getchannel("A"))
            im = bg.crop(box)
        im = im.convert("RGB")
        im.thumbnail(THUMB_SIZE)
        canvas = Image.new("RGB", THUMB_SIZE, (20, 30, 40))
        x = (THUMB_SIZE[0] - im.size[0]) // 2
        y = (THUMB_SIZE[1] - im.size[1]) // 2
        canvas.paste(im, (x, y))
        THUMBS_DIR.mkdir(parents=True, exist_ok=True)
        dest = THUMBS_DIR / f"{key or int(ts or time.time())}.jpg"
        canvas.save(dest, "JPEG", quality=80)
        return dest
    except OSError:
        return None


def image_of(key: str) -> Path | None:
    """The image file recorded on the row ``key`` names, when it is still there."""
    for row in _load():
        if str(row.get("key") or "") != str(key):
            continue
        image = Path(str(row.get("image") or ""))
        return image if image.is_file() else None
    return None


def forget_images(keys: set[str]) -> tuple[int, int]:
    """Drop the image from each named row and delete that row's thumbnail.

    Returns ``(rows changed, thumbnails removed)``. The rows stay: the render is
    still history, and hidden only by its thumbnail going.
    """
    rows = _load()
    changed = 0
    removed = 0
    for row in rows:
        if str(row.get("key") or "") not in keys or not row.get("image"):
            continue
        image = Path(str(row.get("image") or ""))
        try:
            if image.is_file() and THUMBS_DIR.resolve() in image.resolve().parents:
                image.unlink()
                removed += 1
        except OSError:
            pass
        row["image"] = ""
        changed += 1
    if changed:
        _save(rows)
    return changed, removed


def attach_image(src: Path, *, ts: int | None = None, key: str = "") -> Path | None:
    """Attach a generated plate to the row ``key`` or ``ts`` names.

    ``key`` is the row's own id, so two renders in one second still name
    different rows. Without either the newest row is the one, which is what a
    fresh render wants. A value that matches no row returns None: falling back
    to the newest row would hand this plate to a different render.
    """
    rows = _load()
    if not rows:
        return None
    idx = 0
    if key:
        match = [i for i, row in enumerate(rows) if str(row.get("key") or "") == str(key)]
        if not match:
            return None
        idx = match[0]
    elif ts is not None:
        match = [
            i for i, row in enumerate(rows) if int(row.get("ts") or 0) == int(ts)
        ]
        if not match:
            return None
        idx = match[0]
    stamp = rows[idx].get("key") or int(rows[idx].get("ts") or time.time())
    thumb = write_thumb(Path(src), key=str(stamp))
    if thumb is None:
        return None
    old = rows[idx].get("image")
    if str(old) != str(thumb):
        _unlink_thumb(old)
    rows[idx]["image"] = str(thumb)
    _save(rows)
    return thumb


def preview(text: str, n: int = 90) -> str:
    one = " ".join((text or "").split())
    if len(one) <= n:
        return one
    return one[: n - 1] + "…"


"""Read the visible Instagram handle and action button locally."""

from __future__ import annotations

import io
import logging
import os
import shutil
import subprocess
from dataclasses import dataclass

from PIL import Image, ImageOps, ImageStat

log = logging.getLogger(__name__)
UNAVAILABLE = "Automatic text reading is unavailable. Staff will check the profile."


@dataclass(frozen=True)
class Word:
    text: str
    x: float
    y: float
    height: float


def _read_words(tsv: str, width: int, height: int) -> list[Word]:
    words = []
    for row in tsv.splitlines():
        fields = row.split("\t", 11)
        if len(fields) != 12 or fields[0] != "5":
            continue
        left, top, w, h = map(int, fields[6:10])
        text = fields[11].strip().casefold()
        if text and float(fields[10]) >= 30:
            words.append(Word(text, (left + w / 2) / width, (top + h / 2) / height, h / height))
    return words


def _check_words(words: list[Word], target: str) -> str | None:
    handle = target.strip().lstrip("@").casefold()
    headers = [w for w in words if w.y <= 0.22 and w.text.lstrip("@") == handle]
    if not headers:
        return f"Couldn't confirm @{handle} in the profile header."
    header = min(headers, key=lambda word: word.y)
    standalone = False
    for word in words:
        if word.text not in {"following", "follow", "requested"} or word.x > 0.55 or word.y <= header.y:
            continue
        # The statistic beside 'followers' can also say 'following'.
        same_row = [w for w in words if abs(w.y - word.y) < max(word.height, w.height) * 0.8]
        if any(w.text in {"posts", "followers"} for w in same_row):
            continue
        if any(w.text == "message" and w.x > word.x for w in same_row):
            if word.text == "following":
                return None
            return "The profile may show Follow or Requested. Staff will check the button."
        if word.text == "following" and len(same_row) == 1 and any(
            w.text == "followers" and header.y < w.y < word.y - word.height * 2 for w in words
        ):
            standalone = True
    if standalone:
        return None
    return "Couldn't confirm the Following button below the profile details."


def read_proof(raw_bytes: bytes, target: str) -> str | None:
    """Return a reason for manual review, or None when both checks pass."""
    executable = shutil.which("tesseract")
    if not executable:
        return UNAVAILABLE
    with Image.open(io.BytesIO(raw_bytes)) as original:
        gray = ImageOps.exif_transpose(original).convert("L")
    gray.thumbnail((1250, 2600), Image.Resampling.LANCZOS)
    width, height = gray.size
    # Exclude the post grid. Keep coordinates relative to the original screenshot.
    header = gray.crop((0, 0, width, round(height * 0.67)))
    if ImageStat.Stat(header).median[0] < 128:
        header = ImageOps.invert(header)
    buffer = io.BytesIO()
    header.save(buffer, format="PNG", compress_level=1)
    try:
        run = subprocess.run(
            [executable, "stdin", "stdout", "-l", "eng", "--psm", "11", "-c", "tessedit_create_tsv=1"],
            input=buffer.getvalue(), capture_output=True, timeout=12, check=True,
            env={**os.environ, "OMP_THREAD_LIMIT": "1"},
        )
        words = _read_words(run.stdout.decode("utf-8", errors="replace"), width, height)
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        log.warning("Local text recognition failed (%s)", type(error).__name__)
        return UNAVAILABLE
    return _check_words(words, target)

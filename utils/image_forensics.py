"""Separate unreadable uploads, staff review signals and image diagnostics."""

from __future__ import annotations

import hashlib
import io
import re
import struct
from dataclasses import dataclass, field
from typing import Iterable
from xml.etree import ElementTree

from PIL import Image, ImageChops, ImageStat

MAX_PIXELS = 16_000_000

EDITING_SOFTWARE_SIGNATURES: tuple[str, ...] = (
    "photoshop",
    "gimp",
    "picsart",
    "canva",
    "snapseed",
    "lightroom",
    "pixlr",
    "remini",
    "photopea",
    "polarr",
    "ibispaint",
    "affinity",
    "corel",
    "inshot",
    "meitu",
    "facetune",
    "fotor",
    "photoroom",
    "capcut",
    "paint.net",
    "krita",
    "procreate",
    "sketchbook",
)

EDITOR_NAME = re.compile(
    r"(?<![a-z])(?:" + "|".join(map(re.escape, EDITING_SOFTWARE_SIGNATURES)) + r")(?![a-z])",
    re.IGNORECASE,
)
SOFTWARE_FIELDS = {"software", "creatortool", "softwareagent"}


@dataclass(frozen=True)
class ForensicReport:
    """Result of forensic inspection on an uploaded screenshot."""

    valid_image: bool
    width: int
    height: int
    image_format: str
    sha256: str
    pixel_sha256: str
    dhash: str
    ahash: str
    ela_mean: float
    ela_max_block: float
    ela_anomaly_ratio: float
    detected_software: str | None
    metadata_flags: list[str] = field(default_factory=list)
    suspicious_reasons: list[str] = field(default_factory=list)
    hard_reject_reasons: list[str] = field(default_factory=list)
    metadata_summary: dict[str, str] = field(default_factory=dict)
    full_pixel_sha256: str | None = None

    @property
    def risk_level(self) -> str:
        if self.hard_reject_reasons:
            return "rejected"
        if self.suspicious_reasons:
            return "suspicious"
        return "clean"


def hamming_distance_hex(hex_a: str, hex_b: str) -> int:
    """Return Hamming distance between two equal-length hex hash strings."""
    if not isinstance(hex_a, str) or not isinstance(hex_b, str) or len(hex_a) != len(hex_b):
        return 64
    if not re.fullmatch(r"[a-fA-F0-9]{1,16}", hex_a) or not re.fullmatch(r"[a-fA-F0-9]{1,16}", hex_b):
        return 64
    xor_val = int(hex_a, 16) ^ int(hex_b, 16)
    return xor_val.bit_count()


def _gray_pixels(gray: Image.Image) -> list[int]:
    if hasattr(gray, "get_flattened_data"):
        return list(gray.get_flattened_data())
    return list(gray.getdata())


def compute_dhash(img: Image.Image, hash_size: int = 8) -> str:
    """Compute a 64-bit difference hash (resilient to resize/recompression)."""
    gray = img.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
    pixels = _gray_pixels(gray)
    bits = 0
    for row in range(hash_size):
        row_offset = row * (hash_size + 1)
        for col in range(hash_size):
            left = pixels[row_offset + col]
            right = pixels[row_offset + col + 1]
            bits = (bits << 1) | (1 if left > right else 0)
    return f"{bits:0{(hash_size * hash_size) // 4}x}"


def compute_ahash(img: Image.Image, hash_size: int = 8) -> str:
    """Compute a 64-bit average hash."""
    gray = img.convert("L").resize((hash_size, hash_size), Image.Resampling.LANCZOS)
    pixels = _gray_pixels(gray)
    avg = sum(pixels) / len(pixels)
    bits = 0
    for px in pixels:
        bits = (bits << 1) | (1 if px >= avg else 0)
    return f"{bits:0{(hash_size * hash_size) // 4}x}"


def compute_ela(rgb_img: Image.Image, quality: int = 90) -> tuple[float, float, float]:
    """Perform Error Level Analysis and return (mean_diff, max_block_diff, anomaly_ratio)."""
    # Avoid copying the full-resolution image just to downscale it.
    work = rgb_img
    if max(work.size) > 1200:
        scale = 1200 / max(work.size)
        size = tuple(max(1, round(n * scale)) for n in work.size)
        work = work.resize(size, Image.Resampling.LANCZOS, reducing_gap=2.0)

    buf = io.BytesIO()
    work.save(buf, format="JPEG", quality=quality)
    buf.seek(0)
    recompressed = Image.open(buf).convert("RGB")

    diff = ImageChops.difference(work, recompressed)
    stat = ImageStat.Stat(diff)
    mean_diff = sum(stat.mean) / 3.0

    # Text edges and ordinary recompression can also produce local spikes.
    w, h = diff.size
    cols, rows = 8, 8
    bw = max(1, w // cols)
    bh = max(1, h // rows)
    block_means: list[float] = []
    for r in range(rows):
        for c in range(cols):
            x0, y0 = c * bw, r * bh
            x1 = w if c == cols - 1 else (c + 1) * bw
            y1 = h if r == rows - 1 else (r + 1) * bh
            if x1 <= x0 or y1 <= y0:
                continue
            crop_stat = ImageStat.Stat(diff.crop((x0, y0, x1, y1)))
            block_means.append(sum(crop_stat.mean) / 3.0)

    max_block = max(block_means) if block_means else mean_diff
    sorted_blocks = sorted(block_means)
    median_block = sorted_blocks[len(sorted_blocks) // 2] if sorted_blocks else mean_diff
    anomaly_ratio = max_block / max(median_block, 0.75)
    return round(mean_diff, 3), round(max_block, 3), round(anomaly_ratio, 3)


def _extract_metadata(img: Image.Image) -> tuple[dict[str, str], str | None, list[str]]:
    """Only named software fields provide evidence of which tool wrote the file."""
    summary: dict[str, str] = {}
    flags: list[str] = []
    detected: str | None = None

    def software(field: str, value: object) -> None:
        nonlocal detected
        if not isinstance(value, str):
            return
        value = " ".join(value[:200].split())
        if not value:
            return
        summary[field] = value
        if not detected and EDITOR_NAME.search(value):
            detected = value

    for key, value in img.info.items():
        if isinstance(key, str) and key.lower().split(":")[-1] in SOFTWARE_FIELDS:
            software(key, value)

    try:
        exif = img.getexif()
        software("EXIF Software", exif.get(305))
        details = exif.get_ifd(34665) if 34665 in exif else {}
        width = details.get(40962, exif.get(40962, exif.get(256)))
        height = details.get(40963, exif.get(40963, exif.get(257)))
        if isinstance(width, int) and isinstance(height, int) and (width, height) != img.size:
            flags.append(f"EXIF dimensions {width}×{height} differ from the decoded image.")
    except (KeyError, IndexError, ValueError, TypeError, OSError, SyntaxError, struct.error):
        flags.append("EXIF data could not be read.")

    xmp = img.info.get("xmp") or img.info.get("XML:com.adobe.xmp")
    if isinstance(xmp, (bytes, str)) and len(xmp) <= 256 * 1024:
        if isinstance(xmp, bytes):
            xmp = xmp.decode("utf-8", errors="replace")
        if "<!DOCTYPE" not in xmp:
            try:
                root = ElementTree.fromstring(xmp)
            except (ElementTree.ParseError, ValueError):
                flags.append("XMP data could not be read.")
            else:
                for node in root.iter():
                    for tag, value in [(node.tag, node.text), *node.attrib.items()]:
                        name = tag.rsplit("}", 1)[-1]
                        if name.lower() in SOFTWARE_FIELDS:
                            software(f"XMP {name}", value)
    return summary, detected, flags


def _hash_rgb(rgb: Image.Image) -> str:
    """Hash the dimensions and every RGB pixel without another full image copy."""
    digest = hashlib.sha256(struct.pack(">II", rgb.width, rgb.height))
    rows = max(1, 262144 // rgb.width)
    for top in range(0, rgb.height, rows):
        with rgb.crop((0, top, rgb.width, min(top + rows, rgb.height))) as strip:
            digest.update(strip.tobytes())
    return digest.hexdigest()


def _invalid(sha256: str, reason: str) -> ForensicReport:
    return ForensicReport(
        valid_image=False,
        width=0,
        height=0,
        image_format="INVALID",
        sha256=sha256,
        pixel_sha256="",
        dhash="",
        ahash="",
        ela_mean=0.0,
        ela_max_block=0.0,
        ela_anomaly_ratio=0.0,
        detected_software=None,
        hard_reject_reasons=[reason],
    )


def analyze_screenshot(
    raw_bytes: bytes,
    *,
    ela_suspicious_threshold: float = 18.5,
) -> ForensicReport:
    """Run complete forensic analysis on raw image bytes."""
    sha256 = hashlib.sha256(raw_bytes).hexdigest()
    try:
        with Image.open(io.BytesIO(raw_bytes)) as opened:
            width, height = opened.size
            if width * height > MAX_PIXELS:
                return _invalid(sha256, "Image exceeds 16 megapixels. Upload a smaller screenshot.")
            if min(width, height) < 100 or max(width, height) < 200:
                return _invalid(sha256, "Image is too small to read. Upload the original screenshot.")
            img_format = (opened.format or "UNKNOWN").upper()
            opened.load()
            meta_summary, detected_software, meta_flags = _extract_metadata(opened)
            rgb = opened.convert("RGB")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return _invalid(sha256, "File is not a readable image. Please upload a PNG or JPEG.")

    # Preserve this thumbnail fingerprint only for comparing legacy submissions.
    norm_thumb = rgb.resize((256, 256), Image.Resampling.BILINEAR)
    pixel_sha256 = hashlib.sha256(norm_thumb.tobytes()).hexdigest()

    dhash = compute_dhash(rgb)
    ahash = compute_ahash(rgb)
    ela_mean, ela_max_block, ela_anomaly_ratio = compute_ela(rgb)

    hard_rejects: list[str] = []
    suspicious: list[str] = []

    if detected_software:
        suspicious.append(f"Software tag lists {detected_software}. Staff should check the screenshot.")

    aspect = height / width
    if aspect < 1.35 or aspect > 2.65:
        meta_flags.append(f"Unusual aspect ratio {aspect:.2f}.")

    if all(low == high for low, high in rgb.getextrema()):
        hard_rejects.append("Image is a single solid color. Upload a screenshot of the profile.")

    if ela_max_block >= ela_suspicious_threshold or (ela_anomaly_ratio >= 5.5 and ela_max_block >= 8.0):
        meta_flags.append(f"JPEG recompression difference (peak {ela_max_block}, spike {ela_anomaly_ratio}×).")

    return ForensicReport(
        valid_image=True,
        width=width,
        height=height,
        image_format=img_format,
        sha256=sha256,
        pixel_sha256=pixel_sha256,
        full_pixel_sha256=_hash_rgb(rgb),
        dhash=dhash,
        ahash=ahash,
        ela_mean=ela_mean,
        ela_max_block=ela_max_block,
        ela_anomaly_ratio=ela_anomaly_ratio,
        detected_software=detected_software,
        metadata_flags=meta_flags,
        suspicious_reasons=suspicious,
        hard_reject_reasons=hard_rejects,
        metadata_summary=meta_summary,
    )


def find_perceptual_match(
    report: ForensicReport,
    existing_rows: Iterable[dict],
    max_distance: int = 6,
) -> tuple[dict | None, int]:
    """Find closest near-duplicate in existing DB rows using combined dHash + aHash distance."""
    best_row: dict | None = None
    best_dist = 999
    for row in existing_rows:
        d_dist = hamming_distance_hex(report.dhash, row.get("dhash", ""))
        a_dist = hamming_distance_hex(report.ahash, row.get("ahash", ""))
        combined_min = min(d_dist, a_dist)
        avg_dist = (d_dist + a_dist) // 2
        if combined_min <= max_distance and avg_dist <= max_distance + 2:
            if avg_dist < best_dist:
                best_dist = avg_dist
                best_row = row
    return best_row, best_dist

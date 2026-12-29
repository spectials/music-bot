"""Regression tests for the screenshot evidence and review policy."""

import io
import struct
from hashlib import sha256

import pytest
from PIL import Image, PngImagePlugin

from utils import image_forensics as checks


def sample_image() -> Image.Image:
    return Image.linear_gradient("L").resize((384, 600)).convert("RGB")


def png(image: Image.Image, **fields: str) -> bytes:
    buf = io.BytesIO()
    info = PngImagePlugin.PngInfo()
    for key, value in fields.items():
        info.add_text(key, value)
    image.save(buf, format="PNG", pnginfo=info)
    return buf.getvalue()


def test_explicit_png_and_exif_editor_fields_trigger_review_only():
    image = sample_image()
    tagged = png(image, Software="Adobe Photoshop CC")
    exif = Image.Exif()
    exif[305] = "Adobe Photoshop CC"
    jpeg = io.BytesIO()
    image.save(jpeg, format="JPEG", exif=exif)
    for data in [tagged, jpeg.getvalue()]:
        report = checks.analyze_screenshot(data)
        assert report.detected_software == "Adobe Photoshop CC"
        assert report.suspicious_reasons
        assert not report.hard_reject_reasons


@pytest.mark.parametrize("field", ["CreatorTool", "softwareAgent"])
def test_structured_xmp_fields(field):
    xml = f'<rdf xmlns:xmp="http://ns.adobe.com/xap/1.0/" xmp:{field}="PicsArt"/>'
    report = checks.analyze_screenshot(png(sample_image(), **{"XML:com.adobe.xmp": xml}))
    assert report.detected_software == "PicsArt"
    assert report.risk_level == "suspicious"


def test_header_keywords_exif_geometry_and_ela_are_advisory():
    image = sample_image().transpose(Image.Transpose.ROTATE_90)
    data = png(image, Comment="Adobe Photoshop", Description="Canva", Software="Adobe")
    report = checks.analyze_screenshot(data, ela_suspicious_threshold=0)
    assert report.risk_level == "clean"
    assert report.detected_software is None
    assert any("aspect ratio" in flag for flag in report.metadata_flags)
    assert any("recompression" in flag for flag in report.metadata_flags)

    exif = Image.Exif()
    exif[256] = 1440
    exif[257] = 900
    exif[270] = "Canva"
    buf = io.BytesIO()
    image.save(buf, format="JPEG", exif=exif)
    result = checks.analyze_screenshot(buf.getvalue())
    assert result.risk_level == "clean"
    assert any("EXIF dimensions" in flag for flag in result.metadata_flags)


def test_pixel_hash_distinguishes_changes_lost_in_thumbnail():
    image = sample_image()
    original = checks.analyze_screenshot(png(image))
    tagged = checks.analyze_screenshot(png(image, Software="Android"))
    assert original.risk_level == "clean"
    assert original.sha256 != tagged.sha256
    assert original.full_pixel_sha256 == tagged.full_pixel_sha256
    assert original.full_pixel_sha256 == sha256(struct.pack(">II", *image.size) + image.tobytes()).hexdigest()
    image.putpixel((0, 0), (1, 0, 0))
    changed = checks.analyze_screenshot(png(image))
    assert original.pixel_sha256 == changed.pixel_sha256
    assert original.full_pixel_sha256 != changed.full_pixel_sha256
    assert checks.find_perceptual_match(original, [{"dhash": None, "ahash": "x" * 16}])[0] is None


def test_unreadable_blank_tiny_and_over_limit(monkeypatch):
    assert checks.analyze_screenshot(b"broken").risk_level == "rejected"
    assert checks.analyze_screenshot(png(Image.new("RGB", (500, 700)))).risk_level == "rejected"
    assert checks.analyze_screenshot(png(sample_image().resize((35, 80)))).risk_level == "rejected"
    data = png(sample_image())
    monkeypatch.setattr(checks, "MAX_PIXELS", 100)
    monkeypatch.setattr(PngImagePlugin.PngImageFile, "load", lambda *_: pytest.fail("decoded before checking limit"))
    assert checks.analyze_screenshot(data).risk_level == "rejected"

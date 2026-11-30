"""Tests for the crop-loss record (utils/crop_loss.py)."""
from __future__ import annotations

import io
import json
import sys
from datetime import datetime
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from utils import crop_loss as cl  # noqa: E402

NOW = datetime(2026, 10, 27, 10, 0, tzinfo=cl.IST)


def leaf_jpeg(gps: tuple | None = None, taken: str | None = None, accuracy: float | None = None) -> bytes:
    """A small JPEG; gps = (lat, lon) written as EXIF degrees/minutes/seconds."""
    img = Image.new("RGB", (320, 240), (40, 140, 50))
    ImageDraw.Draw(img).ellipse((60, 40, 260, 200), fill=(70, 170, 60))
    exif = img.getexif()
    if gps:
        def dms(x):
            x = abs(x)
            d, rem = int(x), (abs(x) - int(x)) * 60
            return (float(d), float(int(rem)), round((rem - int(rem)) * 60, 4))

        ifd = exif.get_ifd(0x8825)
        ifd.update({1: "N" if gps[0] >= 0 else "S", 2: dms(gps[0]), 3: "E" if gps[1] >= 0 else "W", 4: dms(gps[1])})
        if accuracy is not None:
            ifd[31] = accuracy
    if taken:
        exif.get_ifd(0x8769)[36867] = taken
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


def record(tmp_path, **kw):
    args = dict(image_bytes=leaf_jpeg(), crop="rice", label="rice_bacterial_leaf_blight", confidence=0.87,
                health_before=73.0, cause_name="Rice Bacterial Leaf Blight", state="Chhattisgarh",
                district="Raipur", output_dir=tmp_path, now=NOW)
    args.update(kw)
    return cl.build_loss_record(**args)


# ── Location priority ────────────────────────────────────────────────────────
def test_location_photo_gps_first(tmp_path):
    rec = record(tmp_path, image_bytes=leaf_jpeg(gps=(21.2417, 81.6375), accuracy=12.0),
                 device={"lat": 21.30, "lon": 81.70, "accuracy": 30})
    loc = rec["location"]
    assert loc["source"] == "photo" and loc["accuracy_m"] == 12.0
    assert loc["lat"] == pytest.approx(21.2417, abs=1e-4) and loc["lon"] == pytest.approx(81.6375, abs=1e-4)


def test_location_device_then_district(tmp_path):
    rec = record(tmp_path, device={"lat": 21.30, "lon": 81.70, "accuracy": 30})
    assert rec["location"] == {"lat": 21.3, "lon": 81.7, "source": "device", "accuracy_m": 30.0}
    rec = record(tmp_path, device={"lat": "bad", "lon": None})
    assert rec["location"] == {"lat": 21.25, "lon": 81.63, "source": "district", "accuracy_m": None}
    rec = record(tmp_path, district="Nowhere")
    assert rec["location"]["source"] is None and rec["location"]["lat"] is None


def test_southern_and_western_gps_refs():
    info = cl.photo_info(leaf_jpeg(gps=(-12.5, -45.25)))
    assert info["gps"]["lat"] == pytest.approx(-12.5) and info["gps"]["lon"] == pytest.approx(-45.25)


# ── Season, damage, deadline ─────────────────────────────────────────────────
@pytest.mark.parametrize("month,season", [(6, "kharif"), (10, "kharif"), (11, "rabi"), (1, "rabi"),
                                          (3, "rabi"), (4, "zaid"), (5, "zaid")])
def test_season(month, season):
    assert cl.season_for(datetime(2026, month, 15)) == season


def test_damage_range():
    assert cl.damage_range(73) == {"low": 20, "high": 34}
    assert cl.damage_range(3) == {"low": 90, "high": 100}     # clamped at 100
    assert cl.damage_range(98) == {"low": 0, "high": 9}       # clamped at 0


def test_damage_only_for_confident_disease_or_pest(tmp_path):
    assert record(tmp_path)["damage_pct"] == {"low": 20, "high": 34}
    assert record(tmp_path)["cause"] == {"type": "disease", "name": "Rice Bacterial Leaf Blight"}
    pest = record(tmp_path, label="tomato_spider_mites_two_spotted_spider_mite", confidence=0.8, health_before=50)
    assert pest["cause"]["type"] == "pest" and pest["damage_pct"] == {"low": 43, "high": 57}
    for label, conf in [("uncertain_detection", 0.9), ("rice_bacterial_leaf_blight", 0.30), ("rice_healthy", 0.95)]:
        rec = record(tmp_path, label=label, confidence=conf)
        assert rec["damage_pct"] is None and rec["cause"] == {"type": "unknown", "name": None}, label
    hail = record(tmp_path, label="uncertain_detection", confidence=0.2, user_text="ओला गिरा, फसल बिछ गई")
    assert hail["cause"]["type"] == "weather" and hail["damage_pct"] is None


def test_report_by_is_72_hours_after_capture(tmp_path):
    rec = record(tmp_path, image_bytes=leaf_jpeg(taken="2026:10:26 09:15:00"))
    assert rec["photo"]["taken_at"] == "2026-10-26T09:15:00+05:30"
    assert rec["report_by"] == "2026-10-29T09:15:00+05:30"
    assert rec["season"] == "kharif"
    no_exif = record(tmp_path)  # no capture time in the photo: from when the record was made
    assert no_exif["photo"]["taken_at"] is None and no_exif["created_at"] == "2026-10-27T10:00:00+05:30"
    assert no_exif["report_by"] == "2026-10-30T10:00:00+05:30"


# ── Outputs ──────────────────────────────────────────────────────────────────
def test_pdf_and_cropic_json_written(tmp_path):
    raw = leaf_jpeg(gps=(21.2417, 81.6375), taken="2026:10:26 09:15:00")
    rec = record(tmp_path, image_bytes=raw, cause_name="धान के झुलसा", cause_name_en="Rice Bacterial Leaf Blight",
                 model="efficientnet_b4")
    assert rec["record_id"].startswith("FC-20261027-") and len(rec["record_id"]) == 18
    assert rec["helpline"] == "14447" and rec["ai_confidence"] == 0.87
    assert rec["photo"]["width"] == 320 and rec["photo"]["height"] == 240
    import hashlib
    assert rec["photo"]["sha256"] == hashlib.sha256(raw).hexdigest()

    pdf, js = Path(rec["files"]["pdf"]), Path(rec["files"]["json"])
    assert pdf.name == f"claim_{rec['record_id']}.pdf" and js.name == f"claim_{rec['record_id']}.json"
    assert pdf.read_bytes()[:4] == b"%PDF" and pdf.stat().st_size > 3000  # includes the photo thumbnail
    cropic = json.loads(js.read_text(encoding="utf-8"))
    assert cropic["record_id"] == rec["record_id"] and cropic["geo"]["source"] == "photo"
    assert cropic["damage"] == {"cause_type": "disease", "cause_name": "धान के झुलसा",
                                "extent_pct": {"low": 20, "high": 34}}
    assert cropic["crop"] == {"name": "rice", "season": "kharif"}
    assert cropic["crop_health"] == {"status": "affected", "health_score": 73.0}
    assert cropic["ai"]["model"] == "efficientnet_b4" and cropic["disclaimer"] == cl.DISCLAIMER


def test_no_photo_no_record(tmp_path):
    assert record(tmp_path, image_bytes=None) is None


def test_pil_image_without_raw_bytes(tmp_path):
    rec = record(tmp_path, image_bytes=None, image=Image.new("RGB", (50, 40), (30, 120, 40)))
    assert rec["photo"]["width"] == 50 and rec["photo"]["taken_at"] is None
    assert rec["location"]["source"] == "district"

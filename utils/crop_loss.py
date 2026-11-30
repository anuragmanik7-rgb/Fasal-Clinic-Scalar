"""
Crop-loss record (docs/MARKET_AND_LOSS.md, section 3).

A geo-tagged, time-stamped photo record that mirrors the purpose of PMFBY's
CROPIC photo verification (photo + location + crop health + cause), written as
an evidence PDF and a CROPIC-style JSON in models/outputs/. It is not an
official loss assessment.

Location: photo EXIF GPS, else the device GPS the page sent, else the district
centre. report_by = time of capture + 72 h (PMFBY's window for reporting
localized damage); crop insurance helpline 14447.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))
HELPLINE = "14447"
REPORT_WINDOW = timedelta(hours=72)
DAMAGE_SPREAD = 7
CONFIDENT_MIN = 0.45  # agents/vision_agent.CONFIDENCE_THRESHOLD: below it a diagnosis is "uncertain"
DISCLAIMER = "This is an AI estimate, not an official loss assessment."
REPORT_NOTE = "Tell your insurer within 72 hours of the damage."

NO_DIAGNOSIS = {"uncertain_detection", "unknown", "error", "model_error", "model_not_loaded",
                "model_unavailable", "invalid_image"}
PEST_WORDS = ("mite", "aphid", "whitefly", "borer", "hopper", "armyworm", "worm", "caterpillar",
              "beetle", "weevil", "thrips", "insect", "locust", "pest", "bug")
WEATHER_WORDS = ("flood", "hail", "drought", "storm", "cyclone", "waterlog", "frost", "heavy rain",
                 "unseasonal rain", "बाढ़", "बाढ", "ओला", "सूखा", "तूफान", "आंधी", "पाला")

_GPS_IFD, _EXIF_IFD = 0x8825, 0x8769


# ── Photo metadata ───────────────────────────────────────────────────────────
def _dms(value: Any, ref: Any) -> float | None:
    try:
        d, m, s = (float(x) for x in value)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    deg = d + m / 60 + s / 3600
    if str(ref or "").strip().upper()[:1] in ("S", "W"):
        deg = -deg
    return deg if math.isfinite(deg) else None


def _valid_coords(lat: Any, lon: Any) -> tuple[float, float] | None:
    try:
        lat_f, lon_f = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(lat_f) and math.isfinite(lon_f)) or abs(lat_f) > 90 or abs(lon_f) > 180:
        return None
    if abs(lat_f) < 1e-6 and abs(lon_f) < 1e-6:  # 0,0 means "no fix"
        return None
    return lat_f, lon_f


def _exif_time(text: Any, offset: Any) -> datetime | None:
    try:
        dt = datetime.strptime(str(text).strip().rstrip("\x00")[:19], "%Y:%m:%d %H:%M:%S")
    except (TypeError, ValueError):
        return None
    tz = IST  # phones write local time; our farmers are in India
    try:
        if offset:
            sign = -1 if str(offset).strip().startswith("-") else 1
            hh, mm = str(offset).strip().lstrip("+-").split(":")[:2]
            tz = timezone(sign * timedelta(hours=int(hh), minutes=int(mm)))
    except (TypeError, ValueError):
        pass
    return dt.replace(tzinfo=tz)


def photo_info(image_bytes: bytes) -> dict[str, Any]:
    """sha256, size and EXIF GPS / capture time of the uploaded photo (missing fields are None)."""
    info: dict[str, Any] = {"sha256": hashlib.sha256(image_bytes).hexdigest(), "width": None, "height": None,
                            "taken_at": None, "gps": None}
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(image_bytes))
        width, height = img.size
        exif = img.getexif()
        if exif.get(0x0112) in (5, 6, 7, 8):  # rotated 90 degrees: report the upright size
            width, height = height, width
        info["width"], info["height"] = width, height
        gps = exif.get_ifd(_GPS_IFD) or {}
        coords = _valid_coords(_dms(gps.get(2), gps.get(1)), _dms(gps.get(4), gps.get(3)))
        if coords:
            acc = gps.get(31)  # GPSHPositioningError, metres
            try:
                acc = round(float(acc), 1) if acc is not None else None
            except (TypeError, ValueError, ZeroDivisionError):
                acc = None
            info["gps"] = {"lat": round(coords[0], 6), "lon": round(coords[1], 6), "accuracy_m": acc}
        sub = exif.get_ifd(_EXIF_IFD) or {}
        info["taken_at"] = _exif_time(sub.get(36867) or exif.get(306), sub.get(36881) or sub.get(36880))
    except Exception as e:  # noqa: BLE001 - metadata is best effort
        logger.warning(f"Photo metadata unreadable: {e}")
    return info


# ── Record fields ────────────────────────────────────────────────────────────
def season_for(when: datetime) -> str:
    """kharif Jun-Oct, rabi Nov-Mar, zaid Apr-May."""
    m = when.month
    if 6 <= m <= 10:
        return "kharif"
    if m in (4, 5):
        return "zaid"
    return "rabi"


def damage_range(health_before: float) -> dict[str, int]:
    centre = 100.0 - float(health_before)
    clamp = lambda x: int(max(0, min(100, round(x))))  # noqa: E731
    return {"low": clamp(centre - DAMAGE_SPREAD), "high": clamp(centre + DAMAGE_SPREAD)}


def choose_location(photo_gps: dict | None, device: dict | None, district: str | None) -> dict[str, Any]:
    """Photo EXIF GPS, then device GPS, then the district centre."""
    if photo_gps:
        return {**photo_gps, "source": "photo"}
    device = device or {}
    coords = _valid_coords(device.get("lat"), device.get("lon"))
    if coords:
        acc = device.get("accuracy")
        try:
            acc = round(float(acc), 1) if acc is not None and float(acc) >= 0 else None
        except (TypeError, ValueError):
            acc = None
        return {"lat": round(coords[0], 6), "lon": round(coords[1], 6), "source": "device", "accuracy_m": acc}
    try:
        from utils.locations import find_coords

        centre = find_coords(district)
    except Exception:  # noqa: BLE001
        centre = None
    if centre:
        return {"lat": float(centre[0]), "lon": float(centre[1]), "source": "district", "accuracy_m": None}
    return {"lat": None, "lon": None, "source": None, "accuracy_m": None}


def classify_cause(label: str, confidence: float, user_text: str = "") -> str:
    """disease | pest | weather | unknown (disease/pest only for a confident diagnosis)."""
    if is_confident(label, confidence):
        return "pest" if any(w in label.lower() for w in PEST_WORDS) else "disease"
    text = (user_text or "").lower()
    return "weather" if any(w in text for w in WEATHER_WORDS) else "unknown"


def is_confident(label: str, confidence: float) -> bool:
    label_l = (label or "").lower()
    return (bool(label_l) and label_l not in NO_DIAGNOSIS and "healthy" not in label_l
            and "invalid" not in label_l and float(confidence or 0) >= CONFIDENT_MIN)


# ── Outputs ──────────────────────────────────────────────────────────────────
def _cropic_json(record: dict[str, Any], label: str, model: str | None, health_before: float | None) -> dict:
    status = "affected" if record["cause"]["type"] in ("disease", "pest", "weather") else "unclear"
    if "healthy" in (label or "").lower():
        status = "healthy"
    return {
        "format": "CROPIC-style crop photo observation (Fasal Clinic)",
        "record_id": record["record_id"],
        "created_at": record["created_at"],
        "photo": record["photo"],
        "geo": record["location"],
        "admin": {"state": record["state"], "district": record["district"]},
        "crop": {"name": record["crop"], "season": record["season"]},
        "crop_health": {"status": status, "health_score": health_before},
        "damage": {"cause_type": record["cause"]["type"], "cause_name": record["cause"]["name"],
                   "extent_pct": record["damage_pct"]},
        "ai": {"label": label, "confidence": record["ai_confidence"], "model": model},
        "report_by": record["report_by"],
        "helpline": record["helpline"],
        "disclaimer": DISCLAIMER,
    }


def _fmt_time(iso: str | None) -> str:
    if not iso:
        return "Not in photo"
    try:
        return datetime.fromisoformat(iso).strftime("%d %b %Y, %H:%M (UTC%z)").replace("(UTC+0530)", "IST")
    except ValueError:
        return iso


def write_evidence_pdf(record: dict[str, Any], image_bytes: bytes | None, path: Path,
                       cause_name_en: str | None = None) -> Path:
    """Evidence PDF: photo thumbnail, every field, the 72-hour note and the disclaimer."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import cm
    from reportlab.platypus import Image as RLImage, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from utils.pdf_audit import AGRI_GREEN, _UNICODE_FONT, _create_custom_styles

    styles = _create_custom_styles()
    loc, cause, dmg = record["location"], record["cause"], record["damage_pct"]
    story: list = [
        Paragraph("Fasal Clinic", styles["CustomTitle"]),
        Paragraph("Crop Loss Record: photo evidence for crop insurance (PMFBY)", styles["CustomSubtitle"]),
    ]
    if image_bytes:
        try:
            from PIL import Image, ImageOps

            img = ImageOps.exif_transpose(Image.open(io.BytesIO(image_bytes))).convert("RGB")
            img.thumbnail((900, 900))
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=85)
            buf.seek(0)
            scale = min(9 * cm / img.width, 7 * cm / img.height)
            story += [RLImage(buf, width=img.width * scale, height=img.height * scale), Spacer(1, 12)]
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Evidence PDF: photo thumbnail failed: {e}")

    where = "Unknown"
    if loc.get("lat") is not None:
        src = {"photo": "from photo GPS", "device": "from the farmer's phone",
               "district": "district centre (approximate)"}.get(loc.get("source"), "")
        acc = f", ±{loc['accuracy_m']:.0f} m" if loc.get("accuracy_m") is not None else ""
        where = f"{loc['lat']:.5f}, {loc['lon']:.5f} ({src}{acc})"
    cause_text = (cause.get("name") or "") + (f" / {cause_name_en}" if cause_name_en and cause_name_en != cause.get("name") else "")
    cause_text = f"{cause['type'].title()}" + (f": {cause_text}" if cause_text else "")
    rows = [
        ["Record number", record["record_id"]],
        ["Record created", _fmt_time(record["created_at"])],
        ["Photo taken", _fmt_time(record["photo"].get("taken_at"))],
        ["Location", where],
        ["State / District", f"{record.get('state') or '-'} / {record.get('district') or '-'}"],
        ["Crop / Season", f"{(record.get('crop') or '-').title()} / {record['season'].title()}"],
        ["Cause", cause_text],
        ["Estimated damage", f"{dmg['low']}-{dmg['high']}% of the crop" if dmg else "Not estimated"],
        ["AI confidence", f"{record['ai_confidence']:.0%}" if record.get("ai_confidence") is not None else "-"],
        ["Photo size", f"{record['photo'].get('width')} x {record['photo'].get('height')} px"],
        ["Photo SHA-256", Paragraph(record["photo"]["sha256"], styles["FieldLabel"])],
        ["Report by", _fmt_time(record["report_by"])],
        ["Crop insurance helpline", record["helpline"]],
    ]
    table = Table(rows, colWidths=[5 * cm, 13 * cm])
    table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), _UNICODE_FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("TEXTCOLOR", (0, 0), (0, -1), AGRI_GREEN),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story += [
        Paragraph("Record", styles["SectionHeader"]), table, Spacer(1, 14),
        Paragraph(f"<b>Report by {_fmt_time(record['report_by'])}.</b> {REPORT_NOTE} "
                  f"Call the crop insurance helpline {HELPLINE} or your insurance company / bank.",
                  styles["WarningText"]),
        Paragraph(f"{DISCLAIMER} The damage range is estimated from the leaf photo by the Fasal Clinic model; "
                  "the insurer's field assessment decides any claim. The SHA-256 fingerprint identifies the "
                  "exact photo file this record was made from.", styles["Disclaimer"]),
        Paragraph(f"Fasal Clinic | Record {record['record_id']}", styles["Footer"]),
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    SimpleDocTemplate(str(path), pagesize=A4, rightMargin=1.5 * cm, leftMargin=1.5 * cm,
                      topMargin=1.5 * cm, bottomMargin=1.5 * cm,
                      title=f"Crop loss record {record['record_id']}").build(story)
    return path


def build_loss_record(
    *,
    image_bytes: bytes | None,
    image: Any = None,
    crop: str | None,
    label: str,
    confidence: float,
    health_before: float | None,
    cause_name: str | None = None,
    cause_name_en: str | None = None,
    model: str | None = None,
    state: str | None = None,
    district: str | None = None,
    device: dict | None = None,
    user_text: str = "",
    output_dir: str | Path = "models/outputs",
    now: datetime | None = None,
) -> dict[str, Any] | None:
    """The loss_record block (docs/MARKET_AND_LOSS.md section 4); None without a photo.

    The returned dict also has "files": {"pdf": path, "json": path} (the server turns them into URLs).
    """
    if not image_bytes and image is not None:  # no raw upload (e.g. the classic UI): no EXIF to read
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        image_bytes = buf.getvalue()
    if not image_bytes:
        return None

    created = (now or datetime.now(IST)).astimezone(IST).replace(microsecond=0)
    photo = photo_info(image_bytes)
    taken = photo["taken_at"]
    captured = taken or created
    cause_type = classify_cause(label, confidence, user_text)
    damage = (damage_range(health_before) if cause_type in ("disease", "pest") and health_before is not None
              else None)
    token = hashlib.sha256(f"{photo['sha256']}|{created.isoformat()}".encode()).hexdigest()[:6].upper()
    record_id = f"FC-{created:%Y%m%d}-{token}"
    record: dict[str, Any] = {
        "record_id": record_id,
        "created_at": created.isoformat(),
        "location": choose_location(photo["gps"], device, district),
        "state": state or None,
        "district": district or None,
        "crop": crop or None,
        "season": season_for(captured),
        "cause": {"type": cause_type, "name": cause_name if cause_type in ("disease", "pest") else None},
        "damage_pct": damage,
        "ai_confidence": round(float(confidence), 4) if confidence is not None else None,
        "photo": {"sha256": photo["sha256"], "taken_at": taken.isoformat() if taken else None,
                  "width": photo["width"], "height": photo["height"]},
        "report_by": (captured + REPORT_WINDOW).isoformat(),
        "helpline": HELPLINE,
    }
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"claim_{record_id}.json"
    json_path.write_text(json.dumps(_cropic_json(record, label, model, health_before), ensure_ascii=False, indent=2),
                         encoding="utf-8")
    files = {"json": str(json_path), "pdf": None}
    try:
        files["pdf"] = str(write_evidence_pdf(record, image_bytes, out / f"claim_{record_id}.pdf", cause_name_en))
    except Exception as e:  # noqa: BLE001 - the JSON record is still useful
        logger.error(f"Evidence PDF failed for {record_id}: {e}", exc_info=True)
    record["files"] = files
    logger.info(f"Crop loss record {record_id}: location={record['location']['source']} cause={cause_type}")
    return record


__all__ = ["build_loss_record", "photo_info", "season_for", "damage_range", "choose_location",
           "classify_cause", "is_confident", "HELPLINE", "DISCLAIMER"]

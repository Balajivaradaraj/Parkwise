"""Fixed-camera parking occupancy via calibrated reference differencing."""
from __future__ import annotations
import io
import math
from PIL import Image, ImageOps, UnidentifiedImageError
import numpy as np

MAX_PIXELS = 16_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS

def decode_photo(data: bytes) -> Image.Image:
    if not data or len(data) > 12_000_000:
        raise ValueError("Choose a JPEG, PNG or WebP image under 12 MB.")
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format not in {"JPEG", "PNG", "WEBP"}:
                raise ValueError("Only JPEG, PNG and WebP images are supported.")
            if im.width * im.height > MAX_PIXELS:
                raise ValueError("Image exceeds the 16-megapixel limit.")
            im = ImageOps.exif_transpose(im).convert("RGB")
            if min(im.size) < 120:
                raise ValueError("Image must be at least 120 × 120 pixels.")
            im.thumbnail((1600, 1600))
            return im
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("The selected file is not a readable supported image.") from exc

def jpeg(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=92, optimize=True)
    return buf.getvalue()

def validate_slots(slots):
    if not isinstance(slots,list) or not 1 <= len(slots) <= 100:
        raise ValueError("Draw between 1 and 100 parking spaces.")
    clean, names = [], set()
    for s in slots:
        if not isinstance(s,dict):
            raise ValueError("Invalid parking space.")
        name = str(s.get("id","")).strip()
        if not name or len(name) > 18 or name in names:
            raise ValueError("Each space must have a unique ID (1–18 characters).")
        names.add(name)
        try:
            x,y,w,h,distance = (float(s[k]) for k in ("x","y","w","h","distance"))
        except (KeyError, TypeError, ValueError):
            raise ValueError("Space coordinates and distance must be numbers.") from None
        if not all(map(math.isfinite,(x,y,w,h,distance))):
            raise ValueError("Space values must be finite.")
        if min(x,y) < 0 or min(w,h) < 0.025 or x+w > 1.000001 or y+h > 1.000001 or not 0 <= distance <= 10000:
            raise ValueError("Draw spaces inside the image, at least 2.5% wide/high, with distance 0–10000 m.")
        kind = s.get("kind","standard")
        if kind not in {"standard","accessible","ev"}:
            raise ValueError("Unrecognized space type.")
        clean.append(dict(id=name,x=x,y=y,w=w,h=h,distance=distance,kind=kind))
    return clean

def analyze(reference: Image.Image, frame: Image.Image, slots, threshold: float = .22):
    """Return measured change fractions, NOT calibrated probabilities.

    Same fixed camera / resolution / angle required. The median whole-frame
    brightness shift is removed before per-region residual measurement.
    """
    if not math.isfinite(threshold) or not .03 <= threshold <= .8:
        raise ValueError("Detection threshold must be between 0.03 and 0.80.")
    if abs(reference.width/reference.height-frame.width/frame.height) > .015:
        raise ValueError("Frame aspect ratio must match the reference image.")
    width = min(960, reference.width)
    height = round(width * reference.height/reference.width)
    a = np.asarray(reference.resize((width,height))).astype(np.float32)
    b = np.asarray(frame.resize((width,height))).astype(np.float32)
    difference = b-a
    # Remove a global per-channel illumination shift, clipped conservatively.
    shift = np.clip(np.median(difference,axis=(0,1)), -45,45)
    residual = np.mean(np.abs(difference-shift),axis=2)
    out = []
    for s in slots:
        x0,y0 = round(s["x"]*width),round(s["y"]*height)
        x1,y1 = round((s["x"]+s["w"])*width),round((s["y"]+s["h"])*height)
        # Avoid painted borders and minor adjacent-space spill.
        dx,dy = max(1,round((x1-x0)*.07)),max(1,round((y1-y0)*.07))
        roi = residual[y0+dy:y1-dy,x0+dx:x1-dx]
        score = float(np.mean(roi > 16)) if roi.size else 0.0
        out.append(dict(id=s["id"],score=round(score,4),occupied=score>=threshold,
                        uncertain=abs(score-threshold)<.035))
    return out

# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Image metrics and pixel gate for the P0-07 visual review pack (SETUP-06, PRODUCT-07).

Reuses CIEDE2000 from tools/kyoushvi/qa/q24_look.py and the near-black/magenta pixel definitions
from tools/kyoushvi/qa/q20_look.py. Includes a stdlib 8-bit PNG reader/writer (zero external
dependencies) and automatically bridges numpy-backed ΔE2000/SSIM comparisons to Blender's bundled
Python when invoked from a system Python that lacks numpy.
"""
import argparse
import json
import os
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

BLENDER_PYTHON = os.environ.get(
    "BLENDER_PYTHON", r"C:\Program Files\Blender Foundation\Blender 5.2\5.2\python\bin\python.exe"
)

# Pixel gate thresholds calibrated against tools/kyoushvi/qa/q20_look.py (SETUP-01 / SETUP-06).
NEAR_BLACK = 40.0 / 255.0
NEAR_BLACK_U8 = 40
MAGENTA_HIGH = 0.8
MAGENTA_HIGH_U8 = 204
MAGENTA_LOW = 0.2
MAGENTA_LOW_U8 = 51
MASK_ALPHA = 0.5
MASK_ALPHA_U8 = 128

# Default pixel gate fail bars: missing-texture magenta > 0.5 % or near-black silhouette > 35 %.
DEFAULT_MAX_BLACK_SHARE = 0.35
DEFAULT_MAX_MAGENTA_SHARE = 0.005

try:
    import numpy as np
    from tools.kyoushvi.qa import q24_look
    HAVE_NUMPY = True
except ImportError:
    np = None
    q24_look = None
    HAVE_NUMPY = False

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


# ---------------------------------------------------------------- stdlib PNG I/O
def _paeth(a, b, c):
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _png_chunk(chunk_type, data):
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def write_png(path, width, height, raw_bytes, channels=4):
    """Write an 8-bit RGB (channels=3) or RGBA (channels=4) PNG using only Python stdlib."""
    if channels not in (3, 4):
        raise ValueError("channels must be 3 or 4, got %r" % (channels,))
    stride = width * channels
    expected = stride * height
    data = bytes(raw_bytes)
    if len(data) != expected:
        raise ValueError("expected %d bytes for %dx%dx%d, got %d" % (expected, width, height, channels, len(data)))

    color_type = 6 if channels == 4 else 2
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    rows = bytearray()
    for y in range(height):
        rows.append(0)  # Filter type 0 (None)
        start = y * stride
        rows.extend(data[start:start + stride])
    compressed = zlib.compress(bytes(rows), level=6)

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "wb") as handle:
        handle.write(_PNG_SIGNATURE)
        handle.write(_png_chunk(b"IHDR", ihdr))
        handle.write(_png_chunk(b"IDAT", compressed))
        handle.write(_png_chunk(b"IEND", b""))
    return target


def read_png(path):
    """Read a PNG into (width, height, channels, bytes_rgb_or_rgba).

    Supports 8-bit non-interlaced grayscale/GA/RGB/RGBA via stdlib zlib; falls back to Pillow when
    available for other formats (e.g. 16-bit, palette, or JPEG).
    """
    raw_file = Path(path).read_bytes()
    if raw_file[:8] != _PNG_SIGNATURE:
        return _read_with_pillow(path)

    pos = 8
    width = height = bit_depth = color_type = interlace = None
    idat_parts = []
    while pos + 8 <= len(raw_file):
        length = struct.unpack(">I", raw_file[pos:pos + 4])[0]
        ctype = raw_file[pos + 4:pos + 8]
        chunk_data = raw_file[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            width, height, bit_depth, color_type, _comp, _filt, interlace = struct.unpack(">IIBBBBB", chunk_data)
        elif ctype == b"IDAT":
            idat_parts.append(chunk_data)
        elif ctype == b"IEND":
            break

    if width is None or bit_depth != 8 or interlace != 0 or color_type not in (0, 2, 4, 6):
        return _read_with_pillow(path)

    bpp_map = {0: 1, 2: 3, 4: 2, 6: 4}
    bpp = bpp_map[color_type]
    stride = width * bpp
    decompressed = zlib.decompress(b"".join(idat_parts))
    if len(decompressed) < height * (stride + 1):
        raise ValueError("corrupt PNG data in %s" % path)

    out = bytearray(height * stride)
    prev_row = bytearray(stride)
    src = 0
    for y in range(height):
        ftype = decompressed[src]
        src += 1
        row = bytearray(decompressed[src:src + stride])
        src += stride
        if ftype == 0:
            pass
        elif ftype == 1:  # Sub
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif ftype == 2:  # Up
            for i in range(stride):
                row[i] = (row[i] + prev_row[i]) & 0xFF
        elif ftype == 3:  # Average
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((left + prev_row[i]) >> 1)) & 0xFF
        elif ftype == 4:  # Paeth
            for i in range(stride):
                a = row[i - bpp] if i >= bpp else 0
                b = prev_row[i]
                c = prev_row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + _paeth(a, b, c)) & 0xFF
        else:
            raise ValueError("unsupported PNG filter %d in %s" % (ftype, path))
        out[y * stride:(y + 1) * stride] = row
        prev_row = row

    if color_type in (2, 6):
        return width, height, bpp, bytes(out)

    # Expand grayscale / grayscale+alpha to RGB / RGBA
    out_ch = 4 if color_type == 4 else 3
    expanded = bytearray(width * height * out_ch)
    dst = 0
    if color_type == 0:
        for val in out:
            expanded[dst] = val
            expanded[dst + 1] = val
            expanded[dst + 2] = val
            dst += 3
    else:
        for i in range(0, len(out), 2):
            val, alpha = out[i], out[i + 1]
            expanded[dst] = val
            expanded[dst + 1] = val
            expanded[dst + 2] = val
            expanded[dst + 3] = alpha
            dst += 4
    return width, height, out_ch, bytes(expanded)


def _read_with_pillow(path):
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("unsupported image format for %s without Pillow" % path) from exc
    with Image.open(path) as img:
        mode = "RGBA" if "A" in img.getbands() else "RGB"
        converted = img.convert(mode)
        return converted.width, converted.height, len(mode), converted.tobytes()


def load_image_array(path):
    """Load an image file into a numpy uint8 array of shape (H, W, 3|4)."""
    if not HAVE_NUMPY:
        raise RuntimeError("load_image_array requires numpy")
    w, h, ch, data = read_png(path)
    return np.frombuffer(data, dtype=np.uint8).reshape((h, w, ch))


# ---------------------------------------------------------------- pixel gate
def pixel_gate_from_bytes(width, height, channels, raw_bytes, *,
                          max_black_share=DEFAULT_MAX_BLACK_SHARE,
                          max_magenta_share=DEFAULT_MAX_MAGENTA_SHARE,
                          alpha_min_u8=MASK_ALPHA_U8):
    """Evaluate the black/magenta pixel gate on raw 8-bit RGB or RGBA bytes (pure Python or numpy)."""
    if HAVE_NUMPY:
        arr = np.frombuffer(raw_bytes, dtype=np.uint8).reshape((height, width, channels))
        return evaluate_pixel_gate(
            arr,
            max_black_share=max_black_share,
            max_magenta_share=max_magenta_share,
            alpha_min=alpha_min_u8 / 255.0,
        )

    mask = black = magenta = 0
    step = channels
    total = len(raw_bytes)
    if channels == 4:
        for i in range(0, total, 4):
            if raw_bytes[i + 3] < alpha_min_u8:
                continue
            mask += 1
            r, g, b = raw_bytes[i], raw_bytes[i + 1], raw_bytes[i + 2]
            if r <= NEAR_BLACK_U8 and g <= NEAR_BLACK_U8 and b <= NEAR_BLACK_U8:
                black += 1
            elif r >= MAGENTA_HIGH_U8 and b >= MAGENTA_HIGH_U8 and g <= MAGENTA_LOW_U8:
                magenta += 1
    else:
        for i in range(0, total, step):
            mask += 1
            r, g, b = raw_bytes[i], raw_bytes[i + 1], raw_bytes[i + 2]
            if r <= NEAR_BLACK_U8 and g <= NEAR_BLACK_U8 and b <= NEAR_BLACK_U8:
                black += 1
            elif r >= MAGENTA_HIGH_U8 and b >= MAGENTA_HIGH_U8 and g <= MAGENTA_LOW_U8:
                magenta += 1
    return _format_gate_result(mask, black, magenta, max_black_share, max_magenta_share)


def _format_gate_result(mask_pixels, black_pixels, magenta_pixels, max_black_share, max_magenta_share):
    if mask_pixels <= 0:
        return {
            "passed": False,
            "mask_pixels": 0,
            "black_pixels": 0,
            "magenta_pixels": 0,
            "black_share": 0.0,
            "magenta_share": 0.0,
            "bad_share": 0.0,
            "max_black_share": float(max_black_share),
            "max_magenta_share": float(max_magenta_share),
            "reason": "empty silhouette (0 character pixels rendered)",
        }
    black_share = black_pixels / mask_pixels
    magenta_share = magenta_pixels / mask_pixels
    bad_share = (black_pixels + magenta_pixels) / mask_pixels
    reasons = []
    if magenta_share > max_magenta_share:
        reasons.append("magenta missing-texture pixels %.1f%% > %.1f%%" % (
            magenta_share * 100.0, max_magenta_share * 100.0
        ))
    if black_share > max_black_share:
        reasons.append("near-black pixels %.1f%% > %.1f%%" % (
            black_share * 100.0, max_black_share * 100.0
        ))
    passed = not reasons
    return {
        "passed": passed,
        "mask_pixels": int(mask_pixels),
        "black_pixels": int(black_pixels),
        "magenta_pixels": int(magenta_pixels),
        "black_share": round(float(black_share), 5),
        "magenta_share": round(float(magenta_share), 5),
        "bad_share": round(float(bad_share), 5),
        "max_black_share": float(max_black_share),
        "max_magenta_share": float(max_magenta_share),
        "reason": "ok" if passed else "; ".join(reasons),
    }


def evaluate_pixel_gate(image, *,
                        max_black_share=DEFAULT_MAX_BLACK_SHARE,
                        max_magenta_share=DEFAULT_MAX_MAGENTA_SHARE,
                        alpha_min=MASK_ALPHA):
    """Vectorized numpy black/magenta pixel gate on an (H, W, 3|4) uint8 or float 0..1 image."""
    if not HAVE_NUMPY:
        raise RuntimeError("evaluate_pixel_gate requires numpy")
    arr = q24_look.as_float(image)
    if arr.shape[-1] >= 4:
        mask = arr[..., 3] >= alpha_min
    else:
        mask = np.ones(arr.shape[:2], dtype=bool)
    mask_pixels = int(mask.sum())
    if mask_pixels <= 0:
        return _format_gate_result(0, 0, 0, max_black_share, max_magenta_share)
    rgb = arr[..., :3][mask]
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    is_black = np.maximum(np.maximum(r, g), b) <= NEAR_BLACK
    is_magenta = (~is_black) & (r >= MAGENTA_HIGH) & (b >= MAGENTA_HIGH) & (g <= MAGENTA_LOW)
    return _format_gate_result(
        mask_pixels, int(is_black.sum()), int(is_magenta.sum()), max_black_share, max_magenta_share
    )


def evaluate_pixel_gate_file(path, *,
                             max_black_share=DEFAULT_MAX_BLACK_SHARE,
                             max_magenta_share=DEFAULT_MAX_MAGENTA_SHARE):
    """Read a PNG/image file and run the black/magenta pixel gate."""
    w, h, ch, data = read_png(path)
    return pixel_gate_from_bytes(
        w, h, ch, data, max_black_share=max_black_share, max_magenta_share=max_magenta_share
    )


# ---------------------------------------------------------------- CIEDE2000 & SSIM
def srgb_to_lab(image):
    if not HAVE_NUMPY:
        raise RuntimeError("srgb_to_lab requires numpy")
    return q24_look.srgb_to_lab(image)


def delta_e00(lab1, lab2):
    if not HAVE_NUMPY:
        raise RuntimeError("delta_e00 requires numpy")
    return q24_look.delta_e00(lab1, lab2)


def _box_mean(grid, window):
    """Fast 2D uniform box mean via summed-area table (valid convolution of size window x window)."""
    h, w = grid.shape
    k = max(1, min(int(window), h, w))
    sat = np.zeros((h + 1, w + 1), dtype=np.float64)
    sat[1:, 1:] = np.cumsum(np.cumsum(grid, axis=0), axis=1)
    total = sat[k:, k:] - sat[:-k, k:] - sat[k:, :-k] + sat[:-k, :-k]
    return total / float(k * k)


def _channel_ssim(chan_a, chan_b, window):
    mu_a = _box_mean(chan_a, window)
    mu_b = _box_mean(chan_b, window)
    mu_a2 = mu_a * mu_a
    mu_b2 = mu_b * mu_b
    mu_ab = mu_a * mu_b

    sigma_a2 = np.maximum(0.0, _box_mean(chan_a * chan_a, window) - mu_a2)
    sigma_b2 = np.maximum(0.0, _box_mean(chan_b * chan_b, window) - mu_b2)
    sigma_ab = _box_mean(chan_a * chan_b, window) - mu_ab

    c1 = 0.01 ** 2
    c2 = 0.03 ** 2
    num = (2.0 * mu_ab + c1) * (2.0 * sigma_ab + c2)
    den = (mu_a2 + mu_b2 + c1) * (sigma_a2 + sigma_b2 + c2)
    return float(np.mean(num / den))


def ssim(image_a, image_b, window=8):
    """Mean RGB Structural Similarity Index (Wang et al. 2004, averaged over R, G, B)."""
    if not HAVE_NUMPY:
        raise RuntimeError("ssim requires numpy")
    a = q24_look.as_float(image_a)
    b = q24_look.as_float(image_b)
    if a.shape[:2] != b.shape[:2]:
        raise ValueError("pictures differ in size: %s vs %s" % (a.shape[:2], b.shape[:2]))
    scores = [_channel_ssim(a[..., c], b[..., c], window) for c in range(3)]
    return float(sum(scores) / 3.0)


def compare_arrays(image_a, image_b):
    """Compute CIEDE2000 (mean, p95, changed_share >= 2.0) and SSIM between two images."""
    if not HAVE_NUMPY:
        raise RuntimeError("compare_arrays requires numpy")
    a = q24_look.as_float(image_a)
    b = q24_look.as_float(image_b)
    if a.shape[:2] != b.shape[:2]:
        raise ValueError("pictures differ in size: %s vs %s" % (a.shape[:2], b.shape[:2]))
    mask = None
    if a.shape[-1] >= 4 and b.shape[-1] >= 4:
        union = (a[..., 3] >= MASK_ALPHA) | (b[..., 3] >= MASK_ALPHA)
        if union.any():
            mask = union
    de = q24_look.delta_e(a, b)
    sel = de[mask] if mask is not None else de.ravel()
    mean_de = float(sel.mean())
    p95_de = float(np.percentile(sel, 95))
    changed = float((sel >= q24_look.DELTA_E_VISIBLE).mean())
    ssim_val = ssim(a, b)
    return {
        "mean_delta_e": round(mean_de, 4),
        "p95_delta_e": round(p95_de, 4),
        "changed_share": round(changed, 4),
        "ssim": round(ssim_val, 5),
    }


def compare_image_pairs(pairs, *, blender_python=None):
    """Compare a dict of {key: (path_a, path_b)} -> {key: {mean_delta_e, p95_delta_e, changed_share, ssim}}.

    Runs directly in-process when numpy is available; otherwise dispatches a single fast batch call
    to Blender's bundled Python (no GPU, no Blender startup).
    """
    if not pairs:
        return {}
    if HAVE_NUMPY:
        results = {}
        for key, (pa, pb) in pairs.items():
            results[key] = compare_arrays(load_image_array(pa), load_image_array(pb))
        return results

    py_exe = blender_python or BLENDER_PYTHON
    if not os.path.isfile(py_exe):
        raise RuntimeError("numpy is not installed and Blender Python was not found at %s" % py_exe)
    payload = {key: [str(Path(pa)), str(Path(pb))] for key, (pa, pb) in pairs.items()}
    with tempfile.TemporaryDirectory(prefix="p0_07_cmp_") as tmp:
        req_path = Path(tmp) / "pairs.json"
        out_path = Path(tmp) / "out.json"
        req_path.write_text(json.dumps(payload), encoding="utf-8")
        done = subprocess.run(
            [py_exe, str(Path(__file__).resolve()), "--compare-batch", str(req_path), "--out", str(out_path)],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if done.returncode != 0 or not out_path.is_file():
            raise RuntimeError(
                "Blender Python metrics batch failed (code %s): %s" % (done.returncode, done.stderr or done.stdout)
            )
        return json.loads(out_path.read_text(encoding="utf-8"))


def compare_image_files(path_a, path_b, *, blender_python=None):
    """Compare two PNG files and return {mean_delta_e, p95_delta_e, changed_share, ssim}."""
    return compare_image_pairs({"single": (path_a, path_b)}, blender_python=blender_python)["single"]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Batch image comparison worker (CIEDE2000 + SSIM).")
    parser.add_argument("--compare-batch", required=True, help="JSON mapping key -> [path_a, path_b]")
    parser.add_argument("--out", required=True, help="Output JSON path")
    args = parser.parse_args(argv)
    pairs = json.loads(Path(args.compare_batch).read_text(encoding="utf-8"))
    results = compare_image_pairs({k: (v[0], v[1]) for k, v in pairs.items()})
    Path(args.out).write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

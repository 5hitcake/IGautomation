import subprocess

import numpy as np
from PIL import Image, ImageFilter

W, H, FPS = 1080, 1920, 30


class Writer:
    def __init__(self, path):
        self.p = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
             "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-g", "30",
             "-pix_fmt", "yuv420p", "-movflags", "+faststart", path], stdin=subprocess.PIPE)

    def add(self, frame):
        if isinstance(frame, np.ndarray):
            frame = Image.fromarray((np.clip(frame, 0, 1) * 255).astype(np.uint8))
        self.p.stdin.write(frame.convert("RGB").tobytes())

    def close(self):
        self.p.stdin.close()
        self.p.wait()


def glow(img, s1=2, s2=12, k1=1.0, k2=2.0):
    """Leuchten: Unschaerfe auf halber Aufloesung (schneller), aufaddiert."""
    small = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).resize((W // 2, H // 2), Image.BILINEAR)  # noqa: E501
    g1 = np.asarray(small.filter(ImageFilter.GaussianBlur(s1 / 2)).resize((W, H), Image.BILINEAR), np.float32) / 255  # noqa: E501
    g2 = np.asarray(small.filter(ImageFilter.GaussianBlur(s2 / 2)).resize((W, H), Image.BILINEAR), np.float32) / 255  # noqa: E501
    return img + g1 * k1 + g2 * k2


def ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def splat(canvas, xs, ys, cols):
    px = xs.astype(int)
    py = ys.astype(int)
    ok = (px >= 0) & (px < W) & (py >= 0) & (py < H)
    np.add.at(canvas, (py[ok], px[ok]), cols[ok])

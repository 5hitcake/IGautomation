"""Huginn and Muninn, Odin's ravens: the raven atlas with golden eyes instead of the pale blue ones (and the red dive
eye of frame 3 golden too). Writes assets/raven_gold.webp; its frames are those of 'raven' in sprites.json.
Usage: python3 mjolnir/tools/raven_gold.py
"""
import pathlib

import numpy as np
from PIL import Image

ASSETS = pathlib.Path(__file__).resolve().parent.parent / 'assets'
a = np.asarray(Image.open(ASSETS / 'raven.webp').convert('RGBA')).astype(float)
rgb = a[..., :3]; r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]; lum = rgb.mean(-1)
import json
meta = json.loads((ASSETS / 'sprites.json').read_text())['raven']
EYES = [[.781, .542], [.777, .439], [.795, .13], [.765, .72]]   # the eye in each frame (measured)
box = np.zeros(lum.shape, bool); yy, xx = np.mgrid[:lum.shape[0], :lum.shape[1]]
for (fx, fy, fw, fh, _), (eu, ev) in zip(meta['frames'], EYES):
    box |= np.hypot(xx - (fx + eu * fw), yy - (fy + ev * fh)) < 7.5
eye = box & (a[..., 3] > 60) & (((b > r + 15) & (lum > 130)) | (lum > 175) | ((r > g + 60) & (r > 120)))
v = (lum / 255)[..., None]
gold = np.clip(np.concatenate([v * 0 + 1.0, v * .55 + .35, v * .15 + .05], -1) * np.clip(v * 1.3, .55, 1.15), 0, 1) * 255
rgb[eye] = gold[eye]
a[..., :3] = rgb
Image.fromarray(a.round().astype(np.uint8)).save(ASSETS / 'raven_gold.webp', 'WEBP', lossless=True)
print('raven_gold: eye px', int(eye.sum()))

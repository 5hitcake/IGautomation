"""White-tailed eagle (havørn), not a bald eagle: the pale heads of assets/eagle.webp are toned a warm buff-brown
around each beak (EAGLE_BEAK points of the game, frames 0-3), so in the game they no longer read as white.
usage: python3 tools/havorn_heads.py"""
import json, pathlib
import numpy as np
from PIL import Image
A = pathlib.Path(__file__).resolve().parent.parent / 'assets'
BEAK = [[.988, .645], [.988, .688], [.986, .126], [.979, .734]]   # same as EAGLE_BEAK in index.html
m = json.loads((A / 'sprites.json').read_text())['eagle']
im = np.array(Image.open(A / 'eagle.webp').convert('RGBA')).astype(float)
for fi, (bu, bv) in enumerate(BEAK):
    x, y, w, h = m['frames'][fi][:4]
    cx, cy, r = x + bu * w - .16 * w, y + bv * h, .17 * w
    yy, xx = np.mgrid[0:im.shape[0], 0:im.shape[1]]
    near = (xx - cx) ** 2 + (yy - cy) ** 2 < r * r
    rgb = im[..., :3]; light = (rgb.min(-1) > 140) & ((rgb.max(-1) - rgb.min(-1)) < 70) & (im[..., 3] > 0)
    sel = near & light
    im[sel, :3] = rgb[sel] * np.array([.78, .68, .55])
Image.fromarray(im.clip(0, 255).astype(np.uint8)).save(A / 'eagle.webp', 'WEBP', quality=88, method=6)
print('eagle heads toned')

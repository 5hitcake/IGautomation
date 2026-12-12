"""Cut the torch's flame cleanly out of its white background (props frame 3): in the top part of the frame each pixel
is un-mixed from white (alpha from how far its darkest channel is below white, colour divided back out), so the
flame keeps its soft glow but no pale halo or white rim is left.
usage: python3 tools/torch_unwhite.py   (run after tools/prepare_sprite.py props ... and tools/props_fix.py)"""
import json, pathlib
import numpy as np
from PIL import Image
A = pathlib.Path(__file__).resolve().parent.parent / 'assets'
f = json.loads((A / 'sprites.json').read_text())['props']['frames'][3]
im = np.array(Image.open(A / 'props.webp').convert('RGBA')).astype(float)
x, y, w, h = f[:4]; top = h
reg = im[y:y + top, x:x + w]; rgb = reg[..., :3]; a0 = reg[..., 3] / 255
mn = rgb.min(-1)
chroma = rgb.max(-1) - mn
# white and the pale glow round the flame -> 0; dark wood and saturated flame (its yellow core too) -> 1
alpha = np.clip(np.maximum((255 - mn - 35) / 115, (chroma - 55) / 55), 0, 1) * a0
safe = np.maximum(alpha, 1e-3)[..., None]
fg = np.clip((rgb - (1 - alpha[..., None]) * 255) / safe, 0, 255)
reg[..., :3] = np.where(alpha[..., None] > 0, fg, rgb); reg[..., 3] = alpha * 255
im[y:y + top, x:x + w] = reg
Image.fromarray(im.astype(np.uint8)).save(A / 'props.webp', 'WEBP', quality=90, method=6)
print('torch flame unwhitened')

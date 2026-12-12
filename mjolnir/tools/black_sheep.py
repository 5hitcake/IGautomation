"""The black sheep of the dark realms: the same sheep sprite (assets/critters.webp, frames 0 and 1) with only its wool
recoloured. Wool = the light, nearly colourless pixels; each keeps its shading, mapped into a charcoal range, so face,
horns, eyes and legs stay exactly as painted. Writes assets/sheep_black.webp (same layout as critters.webp).
usage: python3 tools/black_sheep.py"""
import json, pathlib
import numpy as np
from PIL import Image
A = pathlib.Path(__file__).resolve().parent.parent / 'assets'
M = json.loads((A / 'sprites.json').read_text())['critters']['frames']
im = np.array(Image.open(A / 'critters.webp').convert('RGBA')).astype(float)
out = im.copy()
for x, y, w, h, _ in M[:2]:
    reg = out[y:y + h, x:x + w]; rgb = reg[..., :3]
    L = rgb.mean(-1); C = rgb.max(-1) - rgb.min(-1)
    wool = (L > 128) & (C < 48) & (reg[..., 3] > 0)
    # keep the wool's own light and shade: bright curls become charcoal highlights, shadows near black
    v = ((L - 128) / 127).clip(0, 1)[..., None]
    dark = np.concatenate([18 + v * 62, 17 + v * 58, 20 + v * 62], -1)
    rgb[wool] = dark[wool]
    reg[..., :3] = rgb
Image.fromarray(out.clip(0, 255).astype(np.uint8)).save(A / 'sheep_black.webp', 'WEBP', quality=90, method=6)
print('black sheep written')

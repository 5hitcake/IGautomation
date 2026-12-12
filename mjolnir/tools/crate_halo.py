"""Clear the cream glow halo round the golden rune crate (assets/blocks.webp, frame 0): starting from the transparent
outside, every light pixel that can be reached without crossing the crate's dark outline is background and goes, with
the last ring un-mixed from white so the edge stays soft.
usage: python3 tools/crate_halo.py"""
import json, pathlib
from collections import deque
import numpy as np
from PIL import Image
A = pathlib.Path(__file__).resolve().parent.parent / 'assets'
x, y, w, h = json.loads((A / 'sprites.json').read_text())['blocks']['frames'][0][:4]
im = np.array(Image.open(A / 'blocks.webp').convert('RGBA')).astype(float)
reg = im[y:y + h, x:x + w]; rgb = reg[..., :3]; al = reg[..., 3]
light = (rgb.min(-1) > 150) | (al < 30)
seen = np.zeros((h, w), bool); q = deque()
for yy in range(h):
    for xx in (0, w - 1): q.append((yy, xx))
for xx in range(w):
    for yy in (0, h - 1): q.append((yy, xx))
while q:
    yy, xx = q.popleft()
    if seen[yy, xx] or not light[yy, xx]: continue
    seen[yy, xx] = True
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        ny, nx = yy + dy, xx + dx
        if 0 <= ny < h and 0 <= nx < w and not seen[ny, nx]: q.append((ny, nx))
al[seen] = 0
# soften the new edge: pixels next to the cleared area lose alpha by how light they are
edge = np.zeros_like(seen)
edge[1:] |= seen[:-1]; edge[:-1] |= seen[1:]; edge[:, 1:] |= seen[:, :-1]; edge[:, :-1] |= seen[:, 1:]
edge &= ~seen
k = np.clip((255 - rgb.min(-1)) / 140, 0, 1)
al[edge] = al[edge] * k[edge]
reg[..., 3] = al; im[y:y + h, x:x + w] = reg
Image.fromarray(im.astype(np.uint8)).save(A / 'blocks.webp', 'WEBP', quality=90, method=6)
print('crate halo cleared', int(seen.sum()))

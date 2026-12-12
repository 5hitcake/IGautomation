"""Pull poses that overlap in columns (long tails reaching under a neighbour) apart by connected shapes instead of
by columns: the raw sheet is keyed, every connected blot of pixels is found, the N largest are the poses, every smaller
blot (a stray tail tip, a star) joins the pose whose box is nearest, and the poses are laid out left to right with wide
white gaps so tools/prepare_sprite.py can cut them cleanly.
usage: python3 tools/split_poses.py raw.png out.png N [LOWER]
Light greyish gaps enclosed in the lower part of a pose (below LOWER of its height, default .45) are keyed out too."""
import sys
import numpy as np
from PIL import Image
sys.path.insert(0, __import__('os').path.dirname(__file__))
from prepare_sprite import key_white

src, out, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
LOWER = float(sys.argv[4]) if len(sys.argv) > 4 else .45   # light gaps below this fraction of a pose's height are background
im = key_white(Image.open(src).convert('RGB'), True); a = np.array(im)
mask = a[..., 3] > 40; H, W = mask.shape
lab = np.zeros((H, W), np.int32); comps = []
for y in range(H):
    for x in range(W):
        if mask[y, x] and not lab[y, x]:
            k = len(comps) + 1; lab[y, x] = k; st = [(y, x)]; pts = []
            while st:
                cy, cx = st.pop(); pts.append((cy, cx))
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < H and 0 <= nx < W and mask[ny, nx] and not lab[ny, nx]: lab[ny, nx] = k; st.append((ny, nx))
            ys, xs = zip(*pts); comps.append([len(pts), min(xs), min(ys), max(xs), max(ys), k])
comps.sort(reverse=True)
poses = [[c[5]] for c in comps[:n]]; boxes = [c[1:5] for c in comps[:n]]
def dist(b, c):
    dx = max(b[0] - c[3], c[1] - b[2], 0); dy = max(b[1] - c[4], c[2] - b[3], 0); return dx * dx + dy * dy
for c in comps[n:]:
    if c[0] < 12: continue   # specks
    i = min(range(n), key=lambda j: dist(boxes[j], c)); poses[i].append(c[5])
    b = boxes[i]; boxes[i] = [min(b[0], c[1]), min(b[1], c[2]), max(b[2], c[3]), max(b[3], c[4])]
order = sorted(range(n), key=lambda i: boxes[i][0])
gap = 80; total = sum(boxes[i][2] - boxes[i][0] + 1 for i in order) + gap * (n + 1)
sheet = Image.new('RGBA', (total, H), (255, 255, 255, 0)); x = gap
# light, greyish leftovers of the background enclosed between legs or under the belly: removed in the lower part of
# each pose only (the white fangs sit in the upper part and stay)
rgb = a[..., :3].astype(int); light = (rgb.min(-1) > 170) & ((rgb.max(-1) - rgb.min(-1)) < 40) & (a[..., 3] > 0)
for i in range(n):
    b = boxes[i]; ycut = b[1] + int((b[3] - b[1]) * LOWER)
    sub = light[ycut:b[3] + 1, b[0]:b[2] + 1]
    a[ycut:b[3] + 1, b[0]:b[2] + 1, 3][sub] = 0
# what light is left (the fangs) is toned to a warm ivory, so in the game it reads as teeth, not as a hole in the sprite
left = (a[..., :3].astype(int).min(-1) > 170) & (a[..., 3] > 0)
a[left, :3] = (a[left, :3].astype(float) * np.array([.9, .82, .66])).astype(np.uint8)
for i in order:
    b = boxes[i]; keep = np.isin(lab, poses[i]); piece = a.copy(); piece[~keep, 3] = 0
    crop = Image.fromarray(piece).crop((b[0], 0, b[2] + 1, H)); sheet.alpha_composite(crop, (x, 0)); x += b[2] - b[0] + 1 + gap
sheet.save(out); print(out, [boxes[i] for i in order])

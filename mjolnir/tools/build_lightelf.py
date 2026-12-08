"""Light elf archer of Alfheim (5 poses: ready, aim, shot, ko, shield raised).
The white background is keyed like prepare_sprite does, including the enclosed white gaps between hair strands,
except inside each pose's eye box, where the white of the eyes is kept. The keyed sheet is then cut into the atlas.
usage: python3 tools/build_lightelf.py   (reads assets/raw/lightelf.png, five 1024px poses side by side)"""
import subprocess, sys, os
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from prepare_sprite import key_white

EYES = (400, 245, 600, 345)   # the eyes, the same in every 1024px pose

def restore_eyes(cut, keep):
    # bring back the white areas keying removed only when they lie wholly inside the eye box
    # (the whites of the eyes), never a gap that runs out of it (beside the face, between hair strands)
    import numpy as np
    from collections import deque
    c, k = np.array(cut), np.array(keep)
    diff = (k[..., 3] > 0) & (c[..., 3] == 0)
    H, W = diff.shape; seen = np.zeros_like(diff); x0, y0, x1, y1 = EYES
    for sy in range(y0, y1):
        for sx in range(x0, x1):
            if not diff[sy, sx] or seen[sy, sx]: continue
            comp, q, inside = [], deque([(sy, sx)]), True; seen[sy, sx] = True
            while q:
                y, x = q.popleft(); comp.append((y, x))
                if not (x0 <= x < x1 and y0 <= y < y1): inside = False
                for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                    if 0 <= ny < H and 0 <= nx < W and diff[ny, nx] and not seen[ny, nx]: seen[ny, nx] = True; q.append((ny, nx))
            if inside:
                for y, x in comp: c[y, x] = k[y, x]
    cut.paste(Image.fromarray(c), (0, 0))
raw = Image.open(os.path.join(ROOT, 'assets/raw/lightelf.png')).convert('RGB')
out = Image.new('RGBA', raw.size, (0, 0, 0, 0))
for i in range(raw.width // 1024):
    fr = raw.crop((i * 1024, 0, (i + 1) * 1024, 1024))
    cut, keep = key_white(fr, True), key_white(fr, False)
    restore_eyes(cut, keep)
    out.paste(cut, (i * 1024, 0))
tmp = os.path.join(ROOT, 'assets/raw/.lightelf_keyed.png'); out.save(tmp)
subprocess.check_call([sys.executable, os.path.join(HERE, 'prepare_sprite.py'), 'lightelf', tmp, '--frames', '5', '--height', '160'])
os.remove(tmp)

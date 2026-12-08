"""Light elf archer of Alfheim: keys the white background like prepare_sprite,
but brings back the small white islands (her glowing eyes) that the island
removal would cut out, while the big gaps (bow and string, hair) stay clear.
usage: python3 tools/build_lightelf.py   (reads assets/raw/lightelf.png, 5 poses: ready, aim, shot, ko, shield raised)"""
import subprocess, sys, os, shutil
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'assets', 'lightelf.webp')
run = lambda *extra: subprocess.check_call([sys.executable, os.path.join(HERE, 'prepare_sprite.py'), 'lightelf',
                                            os.path.join(ROOT, 'assets/raw/lightelf.png'), '--frames', '5', '--height', '160', *extra])
run('--keep-islands'); keep = np.array(Image.open(OUT).convert('RGBA'))
run(); cut = np.array(Image.open(OUT).convert('RGBA'))
diff = (keep[..., 3] > 128) & (cut[..., 3] < 128)
H, W = diff.shape; seen = np.zeros_like(diff); out = cut.copy()
for y in range(H):
    for x in range(W):
        if diff[y, x] and not seen[y, x]:
            st, px = [(y, x)], []; seen[y, x] = True
            while st:
                a, b = st.pop(); px.append((a, b))
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    yy, xx = a + dy, b + dx
                    if 0 <= yy < H and 0 <= xx < W and diff[yy, xx] and not seen[yy, xx]: seen[yy, xx] = True; st.append((yy, xx))
            if len(px) <= 60:  # eyes and tiny highlights
                for a, b in px: out[a, b] = keep[a, b]
Image.fromarray(out).save(OUT, quality=92, method=6)
print('lightelf: eyes restored')

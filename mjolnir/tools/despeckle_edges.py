"""Remove leftover white specks along a sprite's outline (e.g. in Loki's black hair): a pale, colourless pixel within a
few pixels of the transparent outside whose neighbourhood is clearly darker is background left over from the cut-out;
it takes the median colour of its opaque neighbours (or vanishes if it is nearly transparent). White fur, helmet wings
and eyes are untouched (their neighbourhoods are pale too, or they lie away from the outline).
usage: python3 tools/despeckle_edges.py NAME [NAME ...]   (assets/NAME.webp, in place)"""
import sys, pathlib
import numpy as np
from PIL import Image, ImageFilter
A = pathlib.Path(__file__).resolve().parent.parent / 'assets'
for name in sys.argv[1:]:
    im = Image.open(A / f'{name}.webp').convert('RGBA'); a = np.array(im).astype(int)
    al = a[..., 3]; rgb = a[..., :3]
    outside = Image.fromarray(((al < 40) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(9))
    near = np.array(outside) > 0
    pale = (rgb.min(-1) > 150) & ((rgb.max(-1) - rgb.min(-1)) < 45) & (al > 0)
    lum = rgb.mean(-1); H, W = al.shape; fixed = 0
    ys, xs = np.nonzero(pale & near)
    for y, x in zip(ys, xs):
        y0, y1, x0, x1 = max(0, y - 3), min(H, y + 4), max(0, x - 3), min(W, x + 4)
        m = (al[y0:y1, x0:x1] > 120) & ~pale[y0:y1, x0:x1]
        if m.sum() < 6: 
            if al[y, x] < 160: a[y, x, 3] = 0; fixed += 1
            continue
        if np.median(lum[y0:y1, x0:x1][m]) < lum[y, x] - 90:
            a[y, x, :3] = np.median(rgb[y0:y1, x0:x1][m], 0); fixed += 1
    Image.fromarray(a.astype(np.uint8)).save(A / f'{name}.webp', 'WEBP', quality=92, method=6)
    print(name, 'specks fixed', fixed)

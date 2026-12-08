"""Poses that share one framing (e.g. a decoration whose base must not move between frames): each raw image is
keyed like prepare_sprite does (or used as is when already transparent), all frames are cropped to the same union box, scaled so that box is HEIGHT px tall,
and written as an atlas with one shared anchor (the base centre of the first frame) to assets/NAME.webp and sprites.json.
usage: python3 tools/aligned_sprite.py NAME raw0.png raw1.png ... [--height 160] [--keep-islands]"""
import argparse, json, pathlib, sys
from PIL import Image
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from prepare_sprite import key_white, ASSETS

ap = argparse.ArgumentParser(); ap.add_argument('name'); ap.add_argument('raws', nargs='+')
ap.add_argument('--height', type=int, default=160); ap.add_argument('--keep-islands', action='store_true')
a = ap.parse_args()
def load(r):
    im = Image.open(r)
    if im.mode == 'RGBA' and im.getchannel('A').getextrema()[0] < 10: return im.resize((1024, 1024), Image.LANCZOS)   # already cut out
    return key_white(im.convert('RGB').resize((1024, 1024)), not a.keep_islands)
frames = [load(r) for r in a.raws]
boxes = [f.getchannel('A').point(lambda v: 255 if v > 40 else 0).getbbox() for f in frames]
box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
sc = a.height / (box[3] - box[1])
w, h = round((box[2] - box[0]) * sc), a.height
# shared anchor: centre of the first frame's lowest 15% (its base)
f0 = frames[0].crop(box).resize((w, h), Image.LANCZOS); al = f0.getchannel('A').load()
xs = [x for y in range(int(h * .85), h) for x in range(w) if al[x, y] > 100]
anchor = round(sum(xs) / len(xs), 1) if xs else w / 2
atlas = Image.new('RGBA', ((w + 4) * len(frames), h), (0, 0, 0, 0)); fr = []
for i, f in enumerate(frames):
    atlas.paste(f.crop(box).resize((w, h), Image.LANCZOS), (i * (w + 4), 0)); fr.append([i * (w + 4), 0, w, h, anchor])
atlas.save(ASSETS / f'{a.name}.webp', 'WEBP', quality=88, method=6)
mp = ASSETS / 'sprites.json'; meta = json.loads(mp.read_text()); meta[a.name] = {'frames': fr, 'h': h}; mp.write_text(json.dumps(meta))
print(f'{a.name}: {len(frames)} aligned frames {w}x{h}')

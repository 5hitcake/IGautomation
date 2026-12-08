"""Build the frost-giant atlas for Jötunheim: assets/giant.webp and the 'giant' entry of assets/sprites.json.

Input (assets/raw/): giant_base.png, a FLUX.2 Flex painting (via Pollinations, in the style of Odin's sprite) of a
jötunn holding an ice boulder over his head, re-haired by Nano Banana 2 with a Viking cut (shaved sides, one long
leather-wrapped braid), and two FLUX.1 Kontext edits of it with the same hair: giant_idle.png (empty fists) and
giant_throw.png (arm flung forward after the throw). Each is keyed off its white background and all three are
scaled alike and stood on one ground line. Frames: 0 idle, 1 lifting (hands up, the boulder cut out), 2 throwing,
3 the ice boulder alone, which the game draws in his hands and throws. 'pts' (atlas px of frame 1) is where the
boulder sat.
The fire giants of Muspelheim (firegiant_*.png, Nano Banana 2 restylings of the same three poses into black basalt
with lava cracks and a lava boulder) are built the same way into assets/firegiant.webp and the 'firegiant' entry.
Usage: python3 mjolnir/tools/build_giant.py [giant|firegiant]
"""
import json
import pathlib
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from prepare_sprite import key_white  # noqa: E402

ASSETS = pathlib.Path(__file__).resolve().parent.parent / 'assets'
NAME = sys.argv[1] if len(sys.argv) > 1 else 'giant'
H = 300                                   # atlas height of the giant
BOULDER = (150, 50, 535, 395)             # source box of the boulder in giant_base.png (left, top, right, bottom)
keyed = {n: key_white(Image.open(ASSETS / 'raw' / f'{NAME}_{n}.png').convert('RGB'), True) for n in ('idle', 'base', 'throw')}
# one scale for all poses: the feet-to-head height of the idle pose
ib = keyed['idle'].getbbox(); s = H / (ib[3] - ib[1])
frames, pieces = [], []
# the lifting pose without its painted boulder: the game draws the same boulder there that it throws, so it is one size
# everywhere (the oval matches the boulder cut below)
from PIL import ImageDraw
lift = keyed['base'].copy(); hole = Image.new('L', lift.size, 255); hd = ImageDraw.Draw(hole)
hd.ellipse((136, 24, 546, 396), fill=0)
hd.polygon([(462, 292), (560, 250), (560, 420), (440, 420)], fill=255)   # keep his hair spikes beside the boulder
hd.ellipse((280, 300, 345, 400), fill=0); hd.polygon([(380, 340), (425, 340), (415, 430), (395, 430)], fill=0)   # stray icicles of the old boulder by his head
hd.polygon([(190, 336), (275, 336), (275, 420), (190, 420)], fill=255)   # and the fingers it rests on
lift.putalpha(Image.fromarray(np.minimum(np.asarray(lift.getchannel('A')), np.asarray(hole))))
keyed['lift'] = lift
for n in ('idle', 'lift', 'throw'):
    k = keyed[n]; b = k.getbbox(); k = k.crop(b)
    k = k.resize((round(k.width * s), round(k.height * s)), Image.LANCZOS)
    pieces.append((k, b))
# the boulder: an oval around it in the source, which leaves out his hair spikes (his fingertips under it pass for ice)
mk = Image.new('L', keyed['base'].size, 0); md = ImageDraw.Draw(mk)
md.ellipse((160, 48, 526, 372), fill=255)
bsrc = keyed['base'].copy(); bsrc.putalpha(Image.fromarray(np.minimum(np.asarray(bsrc.getchannel('A')), np.asarray(mk))))
boulder = bsrc.crop(BOULDER); bb = boulder.getbbox(); boulder = boulder.crop(bb)
boulder = boulder.resize((round(boulder.width * s), round(boulder.height * s)), Image.LANCZOS)
AH = max(p[0].height for p in pieces)
W = sum(p[0].width for p in pieces) + boulder.width + 16
atlas = Image.new('RGBA', (W, AH), (0, 0, 0, 0)); x = 0
for k, b in pieces:
    atlas.paste(k, (x, AH - k.height)); frames.append([x, AH - k.height, k.width, k.height, round(k.width / 2, 1)]); x += k.width + 4
atlas.paste(boulder, (x, 0)); frames.append([x, 0, boulder.width, boulder.height, round(boulder.width / 2, 1)])
# where the boulder's centre sits in the lifting frame (relative to that frame's anchor and bottom), for the throw
lb = pieces[1][1]
bx = (BOULDER[0] + (bb[0] + bb[2]) / 2 - lb[0]) * s
by = (BOULDER[1] + (bb[1] + bb[3]) / 2 - lb[1]) * s
atlas.save(ASSETS / f'{NAME}.webp', 'WEBP', quality=90, method=6)
meta = json.loads((ASSETS / 'sprites.json').read_text())
PALM = (268, 372)   # source px: the hollow of the open palm the boulder rests in
palm = [round((PALM[0] - lb[0]) * s, 1), round((PALM[1] - lb[1]) * s - pieces[1][0].height, 1)]
meta[NAME] = {'frames': frames, 'h': AH, 'pts': {'boulder': [round(bx, 1), round(by - pieces[1][0].height, 1)], 'palm': palm}}
(ASSETS / 'sprites.json').write_text(json.dumps(meta))
print(NAME + ':', meta[NAME])

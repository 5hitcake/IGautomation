"""Build the goat-chariot atlas: Thor's chariot pulled by Tanngrisnir and Tanngnjóstr, which now picks him up at
the end of every realm (Sleipnir carries Odin into the feast instead).

Input: assets/raw/goatcart.png, a Z-Image Turbo painting: a compact wooden chariot and two chubby, fluffy white goats
with black eye masks and angry red eyes. It is keyed off its white background (the soft grey floor shadow first) and
cut in two pieces that share one vertical box, so the game can bob the galloping team on its own:
frame 0 the cart, frame 1 the team. sprites.json 'pts' (atlas px, relative to the cart frame's left edge and the
shared top) hold where Thor stands in the cart and his floor, the rim of the near side wall (drawn again in front of
him), the near wheel's centre and radius (spun while driving) and where the team's left edge sits.
Usage: python3 mjolnir/tools/build_goatcart.py
"""
import json
import pathlib
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from prepare_sprite import key_white  # noqa: E402

ASSETS = pathlib.Path(__file__).resolve().parent.parent / 'assets'
SCALE = .5                     # atlas px per source px
CART = (66, 640)               # source x range of the cart with its shafts
TEAM = (640, 1240)             # source x range of the two goats
STAND, FLOOR, RIM = 492, 400, 286   # where Thor stands in the cart, the cart floor, the top of the near side wall
WHEEL = (262, 428, 98)         # near wheel: centre x, y and radius

a = np.asarray(Image.open(ASSETS / 'raw' / 'goatcart.png').convert('RGB')).astype(int)
ch, lum = a.max(-1) - a.min(-1), a.mean(-1)
yy = np.arange(a.shape[0])[:, None]
a[(yy >= 505) & (ch < 22) & (lum > 120)] = 255   # the grey floor shadow under the wheels and hooves
k = key_white(Image.fromarray(a.astype(np.uint8)), True)
top, bot = k.getbbox()[1], k.getbbox()[3]
H = round((bot - top) * SCALE)
pieces = [k.crop((CART[0], top, CART[1], bot)), k.crop((TEAM[0], top, TEAM[1], bot))]
pieces = [p.resize((round(p.width * SCALE), H), Image.LANCZOS) for p in pieces]
atlas = Image.new('RGBA', (sum(p.width for p in pieces) + 8, H), (0, 0, 0, 0))
frames, x = [], 0
for p in pieces:
    atlas.paste(p, (x, 0)); frames.append([x, 0, p.width, H, round(p.width / 2, 1)]); x += p.width + 4
atlas.save(ASSETS / 'goatcart.webp', 'WEBP', quality=90, method=6)
X = lambda sx: round((sx - CART[0]) * SCALE, 1)
Y = lambda sy: round((sy - top) * SCALE, 1)
meta = json.loads((ASSETS / 'sprites.json').read_text())
meta['goatcart'] = {'frames': frames, 'h': H, 'pts': {
    'stand': X(STAND), 'floor': Y(FLOOR), 'rim': Y(RIM), 'wheel': [X(WHEEL[0]), Y(WHEEL[1]), round(WHEEL[2] * SCALE, 1)],
    'team': X(TEAM[0])}}
(ASSETS / 'sprites.json').write_text(json.dumps(meta))
print('goatcart:', meta['goatcart'])

"""Build the goat-chariot atlas: Thor's chariot pulled by Tanngrisnir and Tanngnjóstr, which now picks him up at
the end of every realm (Sleipnir carries Odin into the feast instead).

Input: assets/raw/goatcart.png, a Z-Image Turbo painting: a compact wooden chariot and two chubby, fluffy white goats
and assets/raw/goatcart_team_*.png, the team on its own: Nano Banana 2 gave the goats pointed, uneven dark patches
around their angry red eyes and a different pair of horns each (long twisted ones in front, thick curved ones behind),
and FLUX.1 Kontext (both via Pollinations) moved their legs into the other phases. Everything is keyed off its white background (the soft grey floor
shadow first). The cart is cut from the painting; each team pose is scaled so its goats match the painting's height
(times GOAT_SCALE, a touch smaller) and stood on the same ground line. Frames: 0 the cart, 1-3 the team galloping (stride, leap, legs gathered),
4 the team standing. sprites.json 'pts' (atlas px, relative to the cart frame's left edge and the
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
GOAT_SCALE = .88               # the goats a touch smaller than in the painting

a = np.asarray(Image.open(ASSETS / 'raw' / 'goatcart.png').convert('RGB')).astype(int)
ch, lum = a.max(-1) - a.min(-1), a.mean(-1)
yy = np.arange(a.shape[0])[:, None]
a[(yy >= 505) & (ch < 22) & (lum > 120)] = 255   # the grey floor shadow under the wheels and hooves
k = key_white(Image.fromarray(a.astype(np.uint8)), True)
top, bot = k.getbbox()[1], k.getbbox()[3]
H = round((bot - top) * SCALE)
cart = k.crop((CART[0], top, CART[1], bot))
team0 = k.crop((TEAM[0], top, TEAM[1], bot)); tb = team0.getbbox(); team_h = tb[3] - tb[1]


def team_pose(name):
    # a pose from the edits: keyed, scaled so the goats are as tall as in the painting, feet on the same ground line
    im = np.asarray(Image.open(ASSETS / 'raw' / f'goatcart_team_{name}.png').convert('RGB')).astype(int)
    c_, l_ = im.max(-1) - im.min(-1), im.mean(-1)
    im[(np.arange(im.shape[0])[:, None] >= im.shape[0] * .78) & (c_ < 22) & (l_ > 120)] = 255
    kk = key_white(Image.fromarray(im.astype(np.uint8)), True); b = kk.getbbox(); kk = kk.crop(b)
    s = team_h / kk.height * GOAT_SCALE * (1.0 if name != 'leap' else .93)
    kk = kk.resize((round(kk.width * s), round(kk.height * s)), Image.LANCZOS)
    out = Image.new('RGBA', (max(team0.width, kk.width + 10), bot - top), (0, 0, 0, 0))
    lift = round(team_h * .1) if name == 'leap' else 0
    out.alpha_composite(kk, (out.width - kk.width - 10, tb[3] - kk.height - lift))
    return out


pieces = [cart] + [team_pose(n) for n in ('run', 'leap', 'gather', 'stand')]
pieces = [p.resize((round(p.width * SCALE), H), Image.LANCZOS) for p in pieces]
atlas = Image.new('RGBA', (sum(p.width for p in pieces) + 4 * len(pieces), H), (0, 0, 0, 0))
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

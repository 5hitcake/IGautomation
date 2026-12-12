"""Sleipnir under Odin with all eight legs: the two-pose ride sheet (assets/raw/odin_sleipnir_hood.png) is keyed, and in
each pose every leg below the belly gets a darker twin just behind it (as tools/eight_legs.py does for the old sheet).
Writes a transparent sheet for tools/prepare_sprite.py odinride <out> --frames 2 --height 230.
usage: python3 tools/odinride_legs.py RAW OUT"""
import sys
from PIL import Image, ImageChops
sys.path.insert(0, __import__('os').path.dirname(__file__))
from prepare_sprite import key_white, frames_of

BELLY, X0, DX, DY = .70, .30, -.075, -.012   # fractions of each pose's box: belly line, first leg column, twin offset
def twin(f):
    w, h = f.size; by, x0 = int(h * BELLY), int(w * X0)
    legs = Image.new('RGBA', (w, h), (0, 0, 0, 0)); legs.paste(f.crop((x0, by, w, h)), (x0, by))
    ramp = Image.new('L', (w, h), 0); rp = ramp.load()
    for y in range(by, h):
        v = min(255, (y - by) * 255 // 22)
        for x in range(x0, w): rp[x, y] = v
    a = ImageChops.multiply(legs.getchannel('A'), ramp)
    dark = Image.eval(legs.convert('RGB'), lambda v: int(v * .55))
    far = Image.merge('RGBA', (*dark.split(), a))
    dx, dy = int(w * DX), int(h * DY); pad = -dx
    out = Image.new('RGBA', (w + pad, h), (0, 0, 0, 0))
    out.alpha_composite(far, (pad + dx, 0), (0, -dy)); out.alpha_composite(f, (pad, 0))
    return out
im = key_white(Image.open(sys.argv[1]).convert('RGB'))
frames = [twin(f) for f in frames_of(im, 2)]
gap = 80; W = sum(f.size[0] for f in frames) + gap * 3; H = max(f.size[1] for f in frames) + 2 * gap
sheet = Image.new('RGBA', (W, H), (0, 0, 0, 0)); x = gap
for f in frames: sheet.alpha_composite(f, (x, H - gap - f.size[1])); x += f.size[0] + gap
sheet.save(sys.argv[2]); print('ok', [f.size for f in frames])

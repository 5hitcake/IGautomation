"""Stellt neue Zutatenbilder frei: assets/grillbibel/zutaten_roh/*.jpg -> assets/grillbibel/zutaten/*.webp.
Laeuft im Workflow "Grillbibel Zutatenbilder". Lokal vorher: pip install rembg onnxruntime"""
import glob
import os

import numpy as np
from grillbibel_zutaten import FERTIG, ROH
from PIL import Image


def main():
    from rembg import new_session, remove

    sitzung = new_session("isnet-general-use")
    os.makedirs(FERTIG, exist_ok=True)
    for pfad in sorted(glob.glob(os.path.join(ROH, "*.jpg"))):
        name = os.path.splitext(os.path.basename(pfad))[0]
        a = np.array(remove(Image.open(pfad).convert("RGB"), session=sitzung))
        al = a[..., 3].astype(np.float32) / 255
        a[..., 3] = np.clip((al - .3) / .6, 0, 1) * 255  # weisse Saeume abschneiden
        ys, xs = np.where(a[..., 3] > 40)
        im = Image.fromarray(a).crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
        im.thumbnail((760, 760), Image.LANCZOS)
        im.save(os.path.join(FERTIG, f"{name}.webp"), quality=88)
        print(name, im.size)


if __name__ == "__main__":
    main()

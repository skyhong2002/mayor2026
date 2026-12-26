#!/usr/bin/env python3
"""Tile captured screens into overview sheets: make_sheets.py SET_DIR OUT_DIR (needs Pillow)."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

src, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
for size, width, height, cols, per in (("mobile", 480, 1300, 4, 4), ("desktop", 1000, 844, 2, 4)):
    files = sorted(src.glob(f"*_{size}.png"))
    for n in range(0, len(files), per):
        batch = files[n:n + per]
        rows = -(-len(batch) // cols)
        sheet = Image.new("RGB", (cols * (width + 12), rows * (height + 34)), "#777777")
        draw = ImageDraw.Draw(sheet)
        for i, file in enumerate(batch):
            im = Image.open(file).convert("RGB")
            im = im.resize((width, round(im.height * width / im.width))).crop((0, 0, width, min(height, round(im.height * width / im.width))))
            x, y = (i % cols) * (width + 12), (i // cols) * (height + 34)
            draw.text((x + 6, y + 8), file.stem, fill="#ffffff")
            sheet.paste(im, (x, y + 28))
        sheet.save(out / f"{size}-{n // per + 1:02d}.jpg", quality=86)

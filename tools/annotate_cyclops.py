"""Label the Cyclops Ring preview: heroes, towns, gates and tents.

usage: python3 annotate_cyclops.py preview_in.png preview_out.png [scale]
"""
import sys
from PIL import Image, ImageDraw, ImageFont

S = int(sys.argv[3]) if len(sys.argv) > 3 else 5
LABELS = [  # x, y, text, colour
    (6, 9, "Lord Oj (Warlock)", (255, 80, 80)),
    (137, 9, "Snusmumrik (Sorceress)", (120, 255, 120)),
    (137, 132, "Baron Utko (Knight)", (120, 170, 255)),
    (6, 132, "Pirat Kaban (Wizard)", (255, 230, 90)),
    (25, 29, "Ashgate", (255, 255, 255)),
    (114, 29, "Mossbrook", (255, 255, 255)),
    (114, 112, "Utkoburg", (255, 255, 255)),
    (25, 112, "Saltmarsh", (255, 255, 255)),
    (12, 52, "Blackspire (Warlock)", (255, 255, 255)),
    (12, 100, "Starfall (Wizard)", (255, 255, 255)),
    (129, 52, "Elderwood (Sorceress)", (255, 255, 255)),
    (129, 100, "Highmoor (Knight)", (255, 255, 255)),
    (72, 66, "Cyclopolis", (255, 120, 255)),
    (58, 87, "green gate", (60, 255, 60)),
    (88, 87, "red gate", (255, 60, 60)),
    (6, 77, "green tent", (60, 255, 60)),
    (138, 77, "red tent", (255, 60, 60)),
]
img = Image.open(sys.argv[1]).convert("RGB")
d = ImageDraw.Draw(img)
try:
    font = ImageFont.truetype("DejaVuSans-Bold.ttf", 3 * S)
except OSError:
    font = ImageFont.load_default()
W = img.width
for x, y, text, col in LABELS:
    tw = d.textlength(text, font=font)
    px = min(max(x * S - tw / 2, 2), W - tw - 2)
    py = y * S
    d.text((px, py), text, fill=col, font=font, stroke_width=2, stroke_fill=(0, 0, 0))
img.save(sys.argv[2])

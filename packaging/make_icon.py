"""Draws the app icon: python packaging/make_icon.py (needs pillow)."""
from PIL import Image, ImageDraw

S = 1024
im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(im)
d.rounded_rectangle((32, 32, S - 32, S - 32), 210, fill="#0f6b4f")
d.rounded_rectangle((390, 230, 634, 420), 54, outline="white", width=58)      # briefcase handle
d.rounded_rectangle((180, 340, 844, 800), 76, fill="white")
d.line([(362, 575), (470, 680), (668, 470)], fill="#0f6b4f", width=78, joint="curve")   # check mark
for x, y in ((362, 575), (668, 470)):
    d.ellipse((x - 39, y - 39, x + 39, y + 39), fill="#0f6b4f")
im.resize((256, 256), Image.LANCZOS).save("packaging/icon.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])

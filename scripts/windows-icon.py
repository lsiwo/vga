"""Генерация векторного знака монитора в формате .ico для Windows."""
import sys

from PIL import Image, ImageDraw

image = Image.new("RGBA", (256, 256))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((13, 13, 243, 243), radius=48, fill="#151e2a")
draw.rounded_rectangle((39, 55, 217, 170), radius=15, outline="#60dfc4", width=13)
draw.line([(57, 125), (82, 125), (98, 96), (121, 140), (140, 111), (195, 111)],
          fill="#e9f0f8", width=7, joint="curve")
draw.rounded_rectangle((114, 169, 142, 193), radius=4, fill="#60dfc4")
draw.rounded_rectangle((83, 191, 173, 206), radius=7, fill="#60dfc4")
image.save(sys.argv[1], sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])

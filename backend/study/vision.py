"""A synthetic image-only challenge for the selected chat model."""
import base64
from io import BytesIO
import secrets

from PIL import Image, ImageDraw


def vision_challenge():
    colors = {"R": "red", "G": "green", "B": "blue", "Y": "yellow", "P": "purple", "K": "black"}
    expected = "".join(secrets.choice(tuple(colors)) for _ in range(6))
    with Image.new("RGB", (344, 64), "white") as image, BytesIO() as output:
        draw = ImageDraw.Draw(image)
        for index, letter in enumerate(expected):
            left = 8 + index * 56
            draw.rectangle((left, 8, left + 47, 55), fill=colors[letter])
        image.save(output, format="PNG")
        url = "data:image/png;base64," + base64.b64encode(output.getvalue()).decode("ascii")
    prompt = ("Read the six colored squares in the image from left to right. "
              "Use R for red, G for green, B for blue, Y for yellow, P for purple, and K for black. "
              "Colors can repeat. Reply only with the six letters, in order.")
    return expected, [{"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": url}}]

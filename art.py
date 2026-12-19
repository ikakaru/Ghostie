"""Rebuild Ghostie's original artwork with Pillow, at any DPI."""

import math
import wave
from array import array
from pathlib import Path

from PIL import Image, ImageDraw

ASSETS = Path(__file__).resolve().parent / "assets"
INK = "#764B65"


class Art:
    """An antialiased, 256-unit drawing surface with cubic curves."""

    def __init__(self, size):
        self.scale = max(4, (size * 3 + 255) // 256)
        self.size = size
        self.image = Image.new("RGBA", (256 * self.scale,) * 2)
        self.draw = ImageDraw.Draw(self.image)

    def point(self, x, y):
        return round(x * self.scale), round(y * self.scale)

    def oval(self, x, y, rx, ry, color):
        self.draw.ellipse([self.point(x - rx, y - ry), self.point(x + rx, y + ry)], color)

    def path(self, points, color, width):
        self.draw.line(
            [self.point(*xy) for xy in points], color, round(width * self.scale), joint="curve"
        )
        for x, y in points:
            self.oval(x, y, width / 2, width / 2, color)

    def curve(self, start, *segments, fill=None, line=INK, width=7):
        x, y = start
        path = [self.point(x, y)]
        for a, b, c, d, u, v in segments:
            for i in range(1, 41):
                t = i / 40
                s = 1 - t
                path.append(
                    self.point(
                        s**3 * x + 3 * s * s * t * a + 3 * s * t * t * c + t**3 * u,
                        s**3 * y + 3 * s * s * t * b + 3 * s * t * t * d + t**3 * v,
                    )
                )
            x, y = u, v
        if fill:
            self.draw.polygon(path, fill)
        if line:
            self.draw.line(path, line, round(width * self.scale), joint="curve")
            for px, py in (start, (x, y)):
                self.oval(px, py, width / 2, width / 2, line)

    def render(self):
        return self.image.resize((self.size,) * 2, Image.Resampling.LANCZOS)


def ghost(size=256, state="awake"):
    art = Art(size)
    body = [
        (69, 30, 35, 72, 35, 133),
        (35, 167, 31, 182, 23, 198),
        (11, 224, 43, 240, 67, 225),
        (82, 215, 90, 242, 121, 242),
        (151, 242, 153, 216, 173, 227),
        (202, 243, 233, 229, 224, 199),
        (218, 178, 221, 156, 221, 133),
        (221, 72, 184, 30, 128, 30),
    ]
    art.curve((128, 30), *body, fill="white", line=None)
    art.curve(
        (213, 100),
        (213, 170, 193, 227, 167, 209),
        (143, 193, 147, 226, 118, 226),
        (98, 226, 85, 201, 65, 211),
        (46, 221, 33, 218, 24, 198),
        *body[2:7],
        (221, 120, 216, 109, 213, 100),
        fill="#F5E9F4",
        line=None,
    )
    art.curve((128, 30), *body, width=9)
    for x in (70, 184):
        art.oval(x, 149, 19, 12, "#FFB5C8")
        for dx in (-6, 4):
            art.curve(
                (x + dx, 147),
                (x + dx - 1, 148, x + dx - 1, 149, x + dx - 2, 151),
                line="#FFF2F5",
                width=3,
            )
    for x in (89, 164):
        if state in ("blink", "sleep"):
            art.curve((x - 12, 126), (x - 7, 134, x + 7, 134, x + 12, 126), width=7)
        elif state == "ping":
            art.curve((x - 14, 130), (x - 7, 112, x + 7, 112, x + 14, 130), width=8)
        elif state == "empty":
            art.curve((x - 12, 126), (x - 7, 137, x + 7, 137, x + 12, 126), width=7)
        else:
            art.oval(x, 126, 11, 15, INK)
            art.oval(x - 3, 121, 3.5, 4, "white")
    if state == "ping":
        art.curve(
            (110, 137),
            (113, 169, 140, 169, 144, 137),
            (136, 141, 119, 141, 110, 137),
            fill="#FF98BA",
            width=6,
        )
        art.curve(
            (35, 7),
            (38, 24, 42, 29, 56, 32),
            (42, 35, 38, 41, 35, 57),
            (32, 41, 28, 35, 14, 32),
            (28, 29, 32, 24, 35, 7),
            fill="#FFE789",
            line="#C6825F",
            width=5,
        )
    elif state == "sleep":
        art.oval(127, 146, 7, 8, INK)
        art.path([(13, 17), (42, 12), (19, 48), (49, 42)], "#926AB6", 8)
    elif state == "error":
        art.oval(126, 148, 10, 11, INK)
        art.curve((76, 107), (82, 106, 88, 102, 91, 97), width=6)
        art.curve((161, 97), (166, 103, 171, 106, 178, 107), width=6)
        art.curve(
            (45, 60),
            (44, 80, 68, 106, 41, 109),
            (21, 110, 23, 89, 45, 60),
            fill="#C6E6F8",
            line="#7A829E",
            width=5,
        )
    else:
        art.curve((115, 139), (118, 151, 134, 151, 138, 139), width=6)
    if state in ("sleep", "empty", "error"):
        if state == "empty":
            art.path([(128, 201), (128, 177)], "#7EAD83", 7)
            for i in range(5):
                angle = math.tau * i / 5 - math.pi / 2
                art.oval(128 + 13 * math.cos(angle), 178 + 13 * math.sin(angle), 10, 10, "#FF9BB9")
            art.oval(128, 178, 8, 8, "#FFEC97")
        art.curve(
            (68, 191),
            (95, 213, 125, 202, 113, 184),
            (109, 178, 98, 177, 94, 173),
            fill="white",
            width=7,
        )
        art.curve(
            (188, 191),
            (161, 213, 131, 202, 143, 184),
            (147, 178, 158, 177, 162, 173),
            fill="white",
            width=7,
        )
    else:
        art.curve(
            (45, 185),
            (13, 181, 1, 148, 16, 140),
            (28, 132, 44, 149, 53, 163),
            fill="white",
            width=8,
        )
        art.curve(
            (210, 185),
            (242, 181, 254, 148, 239, 140),
            (227, 132, 211, 149, 202, 163),
            fill="white",
            width=8,
        )
    # Strawberry satin bow.
    art.curve(
        (179, 43),
        (170, -3, 136, -2, 132, 42),
        (130, 66, 155, 59, 179, 51),
        (201, 87, 225, 94, 229, 50),
        (233, 18, 198, 30, 179, 43),
        fill="#FF98BA",
        width=7,
    )
    art.curve((157, 37), (161, 38, 169, 41, 175, 47), line="#DA628F", width=5)
    art.curve((185, 50), (194, 50, 199, 54, 202, 58), line="#DA628F", width=5)
    art.curve((145, 31), (146, 27, 148, 25, 150, 24), line="#FFE5EF", width=5)
    art.curve((211, 41), (214, 40, 217, 41, 217, 45), line="#FFE5EF", width=5)
    art.oval(179, 47, 17, 16, INK)
    art.oval(179, 47, 11, 10, "#FFBED0")
    return art.render()


def letter():
    art = Art(256)
    line = "#A85878"
    art.draw.rounded_rectangle(
        [art.point(13, 48), art.point(243, 208)],
        radius=32 * art.scale,
        fill="#FFE3EE",
        outline=line,
        width=13 * art.scale,
    )
    art.path([(32, 187), (116, 121), (140, 121), (224, 187)], "#CF7F9A", 11)
    art.curve(
        (25, 74), (75, 107, 107, 145, 128, 145), (149, 145, 181, 107, 231, 74), line=line, width=12
    )
    art.curve(
        (128, 106),
        (98, 72, 46, 115, 128, 168),
        (210, 115, 158, 72, 128, 106),
        fill="#FF82AB",
        line=line,
        width=10,
    )
    art.oval(107, 115, 6, 6, "white")
    return art.render()


def tulip():
    art = Art(256)
    leaf = "#568069"
    line = "#AC5875"
    art.path([(128, 128), (128, 233)], leaf, 14)
    art.curve(
        (128, 235),
        (74, 235, 38, 208, 32, 153),
        (94, 157, 119, 184, 128, 235),
        fill="#9DDFA6",
        line=leaf,
        width=12,
    )
    art.curve(
        (128, 235),
        (182, 235, 215, 208, 223, 153),
        (170, 156, 137, 184, 128, 235),
        fill="#B4EBBA",
        line=leaf,
        width=12,
    )
    art.curve(
        (78, 69),
        (90, 46, 106, 28, 128, 14),
        (158, 33, 166, 46, 177, 70),
        (177, 112, 89, 112, 78, 69),
        fill="#FC82A2",
        line=line,
        width=12,
    )
    art.curve(
        (128, 152),
        (79, 152, 35, 109, 57, 37),
        (91, 44, 115, 64, 128, 84),
        (141, 64, 165, 44, 199, 37),
        (221, 109, 177, 152, 128, 152),
        fill="#FFAEC0",
        line=line,
        width=12,
    )
    art.curve((79, 76), (79, 86, 82, 95, 87, 100), line="#FFEEED", width=12)
    return art.render()


def bow():
    art = Art(256)
    line = "#9D567E"
    satin = "#FFA4C2"
    for side in (-1, 1):

        def mirror(x, y):
            return 128 + side * x, y

        art.curve(
            mirror(2, 114),
            (*mirror(14, 151), *mirror(66, 143), *mirror(73, 203)),
            (*mirror(51, 194), *mirror(48, 192), *mirror(45, 191)),
            (*mirror(42, 196), *mirror(33, 207), *mirror(26, 215)),
            (*mirror(25, 165), *mirror(4, 169), *mirror(2, 114)),
            fill="#F58FB1",
            line=line,
            width=12,
        )
        art.curve(
            mirror(4, 98),
            (*mirror(95, 6), *mirror(113, 41), *mirror(113, 111)),
            (*mirror(113, 175), *mirror(64, 167), *mirror(4, 122)),
            fill=satin,
            line=line,
            width=12,
        )
        art.path([mirror(27, 106), mirror(60, 97)], "#D15C8E", 12)
        art.curve(
            mirror(78, 67),
            (*mirror(84, 64), *mirror(89, 64), *mirror(90, 75)),
            line="#FFE7F0",
            width=10,
        )
    art.oval(128, 107, 36, 35, line)
    art.oval(128, 107, 24, 23, "#FFC8D8")
    return art.render()


PORTRAITS = {
    # paper, fur, outline
    "bunny": ("#FFDAE7", "#FFFDF9", "#86546D"),
    "cat": ("#E6DFFF", "#FFD9A9", "#89576B"),
    "bear": ("#FFEDC8", "#DC9F7E", "#754457"),
    "chick": ("#D9ECFE", "#FFE37B", "#8E5754"),
    "frog": ("#D9F4E7", "#A8DD98", "#476C5D"),
}


def portrait(animal):
    art = Art(256)
    paper, fur, outline = PORTRAITS[animal]
    art.oval(128, 128, 127, 127, paper)
    if animal == "bunny":
        for x in (90, 166):
            art.oval(x, 82, 29, 61, outline)
            art.oval(x, 82, 20, 52, fur)
            art.oval(x, 82, 10, 38, "#FFB5C8")
    elif animal == "cat":
        art.curve(
            (47, 130),
            (46, 96, 45, 59, 58, 48),
            (72, 43, 98, 66, 118, 91),
            (112, 102, 75, 124, 47, 130),
            fill=fur,
            line=outline,
            width=10,
        )
        art.curve(
            (209, 130),
            (210, 96, 211, 59, 198, 48),
            (184, 43, 158, 66, 138, 91),
            (144, 102, 181, 124, 209, 130),
            fill=fur,
            line=outline,
            width=10,
        )
        for x, sign in ((65, 1), (191, -1)):
            art.draw.polygon(
                [art.point(x, 70), art.point(x + sign * 23, 90), art.point(x, 108)], "#FFA899"
            )
    elif animal == "bear":
        for x in (70, 186):
            art.oval(x, 84, 38, 38, outline)
            art.oval(x, 84, 29, 29, fur)
            art.oval(x, 84, 18, 18, "#FFD3B0")
    elif animal == "chick":
        art.curve(
            (112, 93),
            (74, 45, 109, 29, 125, 61),
            (138, 14, 187, 48, 148, 91),
            fill=fur,
            line=outline,
            width=10,
        )
    elif animal == "frog":
        for x in (79, 177):
            art.oval(x, 103, 44, 45, outline)
            art.oval(x, 103, 34, 35, fur)

    cy = 152 if animal == "bunny" else 139
    art.oval(128, cy, 94, 71, outline)
    art.oval(128, cy, 84, 61, fur)
    if animal in ("cat", "bear", "frog"):
        art.oval(128, 132, 77, 55, fur)
    if animal == "cat":
        for x, sign in ((40, 1), (216, -1)):
            art.path([(x - 12 * sign, 146), (x + 13 * sign, 150)], outline, 8)
            art.path([(x - 8 * sign, 171), (x + 14 * sign, 165)], outline, 8)
        for x in (111, 128, 145):
            art.path([(x, 83), (x, 103 if x == 128 else 95)], "#C58165", 9)
    if animal == "frog":
        for x in (79, 177):
            art.oval(x, 104, 32, 33, fur)
            art.oval(x, 106, 21, 22, "#FFFCEC")
            art.oval(x, 107, 11, 13, outline)
        art.curve((107, 146), (116, 165, 140, 165, 149, 146), line=outline, width=9)
    else:
        for x in (87, 169):
            art.oval(x, cy, 10, 13, outline)
            art.oval(x - 2, cy - 4, 3, 4, "white")
        if animal == "bear":
            art.oval(128, 158, 30, 24, "#FFE4C5")
            art.oval(128, 151, 12, 9, outline)
            art.path([(128, 156), (128, 163)], outline, 7)
            art.curve((116, 165), (122, 172, 134, 172, 140, 165), line=outline, width=7)
        elif animal == "chick":
            art.oval(128, 154, 24, 16, outline)
            art.oval(128, 154, 17, 9, "#FF9E49")
        else:
            art.curve(
                (108, cy + 12),
                (110, cy + 25, 125, cy + 25, 128, cy + 12),
                (131, cy + 25, 146, cy + 25, 148, cy + 12),
                line=outline,
                width=8,
            )
    for x in (68, 188):
        art.oval(x, cy + 19, 15, 10, "#FF9DAA")
    return art.render()


def chime(path):
    """Soft, short two-note bell with a smooth attack and tail."""
    rate = 44100
    frames = array("h")
    for i in range(int(rate * 0.73)):
        sample = 0
        for delay, hz in ((0, 783.991), (0.106, 1174.659)):
            t = i / rate - delay
            if t >= 0:
                angle = math.tau * t * hz
                envelope = (1 - math.exp(-185 * t)) ** 2 * math.exp(-11 * t)
                sample += envelope * (math.sin(angle) + 0.15 * math.sin(2.01 * angle))
        frames.append(round(5100 * sample))
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(frames.itemsize)
        stream.setframerate(rate)
        stream.writeframes(frames.tobytes())


if __name__ == "__main__":
    icons = ASSETS / "icons"
    mascot = ASSETS / "mascot"
    sounds = ASSETS / "sounds"
    for folder in (icons, mascot, sounds):
        folder.mkdir(parents=True, exist_ok=True)
    icon = ghost()
    icon.save(icons / "ghostie.png")
    icon.save(
        icons / "ghostie.ico", sizes=[(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)]
    )
    for state in ("awake", "blink", "sleep", "ping", "empty", "error"):
        ghost(state=state).save(mascot / f"{state}.png")
    for symbol in (letter, tulip, bow):
        symbol().save(icons / f"{symbol.__name__}.png")
    for animal in PORTRAITS:
        portrait(animal).save(icons / f"{animal}.png")
    chime(sounds / "ping.wav")

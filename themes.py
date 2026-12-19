"""Semantic colours shared by the dashboard and preferences."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    bg: str
    card: str
    ink: str
    muted: str
    accent: str
    strong: str
    line: str
    selected: str
    hover: str
    pink: str
    mint: str
    lilac: str
    green: str
    danger: str


THEMES = {
    "Strawberry Milk": Palette(
        "#FFF0F5",
        "#FFFFFF",
        "#81546D",
        "#88657C",
        "#D94E80",
        "#A23762",
        "#EDC3D8",
        "#F8CDDF",
        "#FCE2EC",
        "#FFDAE7",
        "#D8EDDF",
        "#E5D9F5",
        "#397362",
        "#A83656",
    ),
    "Lavender Dream": Palette(
        "#F4F0FF",
        "#FFFEFF",
        "#5E4979",
        "#74618B",
        "#8861C2",
        "#6C43A4",
        "#D9CCEE",
        "#DFD2F8",
        "#EBE2FA",
        "#FADEED",
        "#DDF1EA",
        "#E5D9F5",
        "#3B7668",
        "#A83656",
    ),
    "Matcha Cloud": Palette(
        "#EFF8ED",
        "#FFFFFB",
        "#425F4D",
        "#536F5F",
        "#478461",
        "#35664A",
        "#C4DECB",
        "#C9E6CF",
        "#DBEFDA",
        "#FFE4E3",
        "#D8EDDF",
        "#EBE2F6",
        "#32634F",
        "#A83656",
    ),
    "Midnight Ghost": Palette(
        "#262133",
        "#362E46",
        "#FBE7F4",
        "#D4BEDA",
        "#FF9ABB",
        "#FFBED5",
        "#5E4D6C",
        "#694362",
        "#51425E",
        "#59394F",
        "#354F4C",
        "#4A4061",
        "#9BE4C2",
        "#FFAABB",
    ),
}

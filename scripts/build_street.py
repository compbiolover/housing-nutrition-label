#!/usr/bin/env python3
"""Draw the site's street: one house per label dimension.

    python scripts/build_street.py

Writes ``docs/img/street.svg`` (a sprite: ``#energy`` is the house, ``#lot-energy``
the same building from above) and ``docs/img/frieze.svg`` (the whole street as a
repeating background). Houses are 88 wide and stand on y=240. Ink, glass and roofs are
``--ln``, ``--win`` and ``--roof`` so a page can restyle them; the frieze, a background image, has
its own night colors.
"""

import pathlib

IMG = pathlib.Path(__file__).resolve().parent.parent / "docs" / "img"
INK, GLASS, ROOF = "var(--ln,#1d3461)", "var(--win,#fff)", "var(--roof,#1d3461)"
S = f'stroke="{INK}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"'

# dimension -> wall paint; docs/style.css carries the same values as --p-<key>.
PAINT = {
    "energy": "#2f7d6d", "durability": "#e8794f", "environmental": "#7fb0b8",
    "resilience": "#c9355f", "infrastructure": "#f7d774", "air-quality": "#3c62b5",
    "noise": "#e9a5b0", "walkability": "#6f8f3a", "climate": "#8a4a9e",
    "solar": "#ef9a2d", "water": "#58b7a6", "health": "#b9674a", "socioeconomic": "#93a3b8",
}


def path(d, fill="none", extra=""):
    return f'<path d="{d}" fill="{fill}" {S}{extra}/>'


def wall(top, fill):
    return path(f"M2 240V{top}H86V240Z", fill)


def window(x, y, w=20, h=28, fill=GLASS):
    return path(f"M{x} {y}h{w}v{h}h-{w}zM{x} {y + h // 2}h{w}", fill)


def pair(y, **k):
    return window(14, y, **k) + window(54, y, **k)


def door(x=34, fill=INK, h=34):
    return path(f"M{x} 240v-{h}h20v{h}z", fill) + f'<circle cx="{x + 15}" cy="{240 - h // 2}" r="1.8" fill="#fff"/>'


def gable(peak, eave, fill=ROOF):
    return path(f"M2 {eave}L44 {peak}L86 {eave}Z", fill)


def houses():
    p = PAINT
    h = {}
    # A chimney, and one lamp burning.
    h["energy"] = (path("M62 60V28h12v46", p["durability"]) + wall(82, p["energy"]) + gable(40, 82)
                   + window(14, 98) + window(54, 98, fill="#ffd75e") + pair(148) + door())
    # Brick to the parapet.
    bricks = "".join(f"M2 {y}H86" + "".join(f"M{x} {y}v10" for x in range(12 + (i % 2) * 10, 86, 20))
                     for i, y in enumerate(range(60, 240, 10)))
    h["durability"] = (wall(46, p["durability"])
                       + f'<path d="{bricks}" fill="none" stroke="#a9431f" stroke-width="1.4"/>'
                       + path("M2 58V34H22V22H66V34H86V58Z", p["durability"]) + pair(78) + pair(126) + door(h=42))
    # Planted roof and window boxes.
    leaves = lambda x, y, n: "".join(f'<circle cx="{x + i * 9}" cy="{y - (i % 2) * 4}" r="7" fill="#4d7f3b" {S}/>'
                                     for i in range(n))
    h["environmental"] = (leaves(12, 86, 8) + path("M2 90H86V104H2Z", ROOF) + wall(104, p["environmental"])
                          + pair(122) + leaves(15, 156, 3) + leaves(55, 156, 3) + door())
    # Storm shutters under a braced barrel roof.
    shut = lambda x, y: path(f"M{x - 9} {y}h9v28h-9zM{x + 14} {y}h9v28h-9z", "#1d3461") + window(x, y, w=14)
    h["resilience"] = (path("M2 58Q44 -2 86 58Z", ROOF) + wall(58, p["resilience"])
                       + path("M2 58L86 82M86 58L2 82M2 82H86")
                       + "".join(shut(x, y) for y in (96, 142) for x in (16, 58)) + door())
    # Service pipes down the front, hydrant at the curb.
    h["infrastructure"] = (wall(92, p["infrastructure"]) + gable(54, 92) + window(14, 108) + window(14, 156)
                           + path("M66 94V226H86M66 150H52V240", extra="")
                           + f'<circle cx="66" cy="126" r="8" fill="{GLASS}" {S}/><path d="M66 126l4-4" {S}/>'
                           + path("M8 240V220q6-9 12 0V240ZM5 228H23", "#d9402a") + door(30, h=32))
    # A weather vane, and windows standing open.
    opened = lambda x, y: window(x, y) + path(f"M{x} {y}l-8 5v28l8-5M{x + 20} {y}l8 5v28l-8-5", "#a9cfe0")
    h["air-quality"] = (path("M44 34V6M32 12H58L50 6M58 12L50 18") + wall(46, p["air-quality"])
                        + path("M2 58V44H20V32H68V44H86V58Z", p["air-quality"])
                        + "".join(opened(x, y) for y in (76, 126) for x in (14, 54)) + door())
    # Every shutter closed.
    slats = lambda x, y: path(f"M{x} {y}h22v30h-22z", "#fff7f0") + "".join(
        path(f"M{x} {y + d}h22") for d in (7, 15, 23))
    h["noise"] = (path("M2 124L14 88H74L86 124Z", ROOF) + wall(124, p["noise"]) + slats(13, 140) + slats(53, 140)
                  + door())
    # A shop on the ground floor.
    awning = "".join(path(f"M{2 + i * 14} 186h14v14q-7 9-14 0z", "#fff" if i % 2 else "#d9402a") for i in range(6))
    h["walkability"] = (path("M2 58Q44 6 86 58Z", ROOF) + wall(58, p["walkability"]) + pair(74) + pair(120)
                        + path("M10 240V204H50V240Z", GLASS) + door(58) + awning)
    # A thermometer up the front.
    h["climate"] = (wall(84, p["climate"]) + gable(44, 84) + window(54, 100) + window(54, 148) + window(14, 100)
                    + path("M20 150a5 5 0 0 1 10 0V204a9 9 0 1 1-10 0Z", "#fff")
                    + path("M25 168V210", extra=' style="stroke:#d9402a;stroke-width:5"') + door(50))
    # Panels on the roof.
    h["solar"] = (wall(98, p["solar"]) + path("M2 98L18 46H86V98Z", "#24508c")
                  + path("M13 63H86M8 80H86M36 46L28 98M56 46V98M72 46V98", extra=' style="stroke:#bcd9ea;stroke-width:2"')
                  + path("M2 98L18 46H86V98Z") + pair(114) + pair(158) + door(h=36))
    # A rooftop tank.
    h["water"] = (path("M28 100V72M60 100V72M28 96L60 76M60 96L28 76") + path("M22 74V38H66V74Z", "#c98f56")
                  + path("M18 38L44 18L70 38ZM22 50H66M22 62H66", ROOF) + path("M22 50H66M22 62H66")
                  + wall(100, p["water"]) + path("M2 100H86V112H2Z", ROOF) + pair(128) + door())
    # A clinic porch.
    h["health"] = (wall(92, p["health"]) + path("M2 92V78H86V92Z", ROOF) + pair(132)
                   + path("M44 122C30 112 34 100 44 107C54 100 58 112 44 122Z", "#fff")
                   + path("M24 240V198M64 240V198") + path("M18 198L44 182L70 198Z", "#fff") + door())
    # A civic front with columns.
    h["socioeconomic"] = (wall(112, p["socioeconomic"]) + path("M2 112L44 72L86 112Z", p["socioeconomic"])
                          + f'<circle cx="44" cy="98" r="7" fill="{GLASS}" {S}/>' + path("M2 112H86V124H2Z", "#fff")
                          + "".join(path(f"M{x} 124h9v104h-9z", "#fff") for x in (8, 26, 53, 71))
                          + path("M2 228H86V240H2Z", "#fff") + door(h=46))
    return h


def lots():
    """The same buildings from above, 120 wide, front wall at the top. (height, drawing)"""
    p = PAINT
    box = lambda x, y, w, h, c: path(f"M{x} {y}h{w}v{h}h-{w}z", c)
    dot = lambda x, y, r, c: f'<circle cx="{x}" cy="{y}" r="{r}" fill="{c}" {S}/>'
    hip = lambda x, y, w, h, c: (box(x, y, w, h, c) + path(
        f"M{x} {y}L{x + w / 2:g} {y + h * .35:g}L{x + w} {y}M{x} {y + h}L{x + w / 2:g} {y + h * .65:g}L{x + w} {y + h}"
        f"M{x + w / 2:g} {y + h * .35:g}V{y + h * .65:g}"))
    d = {}
    d["energy"] = (86, hip(6, 4, 74, 54, p["energy"]) + box(50, 58, 50, 24, p["energy"])
                   + box(88, 12, 14, 14, p["durability"]) + path("M80 19H88"))
    d["durability"] = (112, box(4, 4, 112, 104, p["durability"]) + box(14, 14, 92, 84, p["durability"])
                       + box(66, 28, 24, 18, "#fff") + box(26, 66, 12, 12, "#1d3461"))
    d["environmental"] = (78, box(4, 4, 112, 70, p["environmental"]) + box(14, 14, 52, 50, "#4d7f3b")
                          + "".join(dot(x, y, 7, "#6f9f56") for x, y in ((28, 28), (50, 34), (32, 50)))
                          + "".join(dot(94, y, 8, "#4d7f3b") for y in (20, 40, 60)))
    d["resilience"] = (100, box(8, 4, 104, 92, p["resilience"]) + path("M8 4L112 96M112 4L8 96M8 50H112M60 4V96"))
    d["infrastructure"] = (84, path("M96 0V58H70") + hip(6, 14, 66, 62, p["infrastructure"])
                           + dot(96, 34, 9, "#fff") + path("M96 34l5-5") + dot(108, 8, 5, "#d9402a"))
    d["air-quality"] = (108, box(6, 4, 108, 100, p["air-quality"]) + "".join(
        dot(x, y, 12, "#a9cfe0") + path(f"M{x - 12} {y}H{x + 12}M{x} {y - 12}V{y + 12}")
        for x, y in ((32, 30), (86, 30), (59, 74))))
    d["noise"] = (80, path("M4 4H46M74 4H116V76H4V4", extra=' style="stroke-width:7;stroke:#4d7f3b"')
                  + hip(28, 20, 64, 42, p["noise"]))
    d["walkability"] = (100, "".join(box(6 + k * 18, 4, 18, 16, "#fff" if k % 2 else "#d9402a") for k in range(6))
                        + box(6, 20, 108, 48, p["walkability"]) + box(6, 68, 62, 28, p["walkability"])
                        + path("M6 44H114"))
    d["climate"] = (88, hip(8, 4, 104, 58, p["climate"]) + box(24, 68, 72, 16, "#7fb0b8")
                    + path("M32 76q6-5 12 0t12 0t12 0t12 0", extra=' style="stroke-width:2"'))
    d["solar"] = (92, box(6, 4, 108, 84, p["solar"]) + box(16, 14, 88, 40, "#24508c")
                  + path("M38 14V54M60 14V54M82 14V54M16 34H104", extra=' style="stroke:#bcd9ea;stroke-width:2"')
                  + path("M6 64H114"))
    d["water"] = (104, box(6, 4, 108, 96, p["water"]) + dot(60, 52, 32, "#c98f56") + dot(60, 52, 10, "#1d3461")
                  + path("M60 20V42M60 62V84M28 52H50M70 52H92"))
    d["health"] = (92, box(6, 4, 34, 84, p["health"]) + box(80, 4, 34, 84, p["health"])
                   + box(40, 30, 40, 30, p["health"]) + box(46, 6, 28, 14, "#fff"))
    d["socioeconomic"] = (96, box(6, 16, 108, 76, p["socioeconomic"]) + path("M60 16V92")
                          + box(6, 4, 108, 12, "#fff") + "".join(dot(x, 10, 3, "#fff") for x in (18, 46, 74, 102)))
    return d


def main():
    h = houses()
    sprite = "".join(f'<symbol id="{k}" viewBox="0 0 88 240">{v}</symbol>' for k, v in h.items())
    sprite += "".join(f'<symbol id="lot-{k}" viewBox="0 0 120 {n}">{v}</symbol>' for k, (n, v) in lots().items())
    (IMG / "street.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg">{sprite}</svg>\n')
    row = "".join(f'<g transform="translate({i * 88})">{v}</g>' for i, v in enumerate(h.values()))
    night = "<style>@media (prefers-color-scheme:dark){svg{--ln:#0c1634;--win:#ffd75e;--roof:#4a62a8}}</style>"
    (IMG / "frieze.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {88 * len(h)} 240" '
        f'width="{88 * len(h)}" height="240">{night}{row}</svg>\n')


if __name__ == "__main__":
    main()

"""Draws the stats card for README.md, once for wide screens and once for phones.

All letters are shapes from letters.json (see FONT-LICENSE.txt), so the card looks the same on every
device. Sizes and positions are whole pixels, so it stays sharp on ordinary screens. Movement is plain CSS inside the picture:
everything is readable without it, and it stops for people who ask their device for less motion.
"""
import datetime as dt
import html
import json
import pathlib
import random

FONTS = json.loads((pathlib.Path(__file__).parent / "letters.json").read_text("utf-8"))
SMALL = 13
INK, DIM, LINE = "#f4f4f2", "#a2a29e", "#262626"
# Largest language first, "Other" last.
HEAT = ["#d8301f", "#ea5f2d", "#f28f3b", "#f6bc55", "#fbee8b"]
OTHER = "#6e2a18"


def far(cell):
    return ((cell[0] - 3) ** 2 + (cell[1] - 3) ** 2) ** .5


def drawn(*rows):
    return [(c, r) for r, row in enumerate(rows) for c, ch in enumerate(row) if ch == "#"]


def together(cells, when):
    """Groups dots that light up at the same moment: [(seconds, dots)]."""
    out = {}
    for cell in cells:
        out.setdefault(round(when(cell), 2), []).append(cell)
    return sorted(out.items())


def ring():
    """In review: a ring that grows from the center."""
    grid = [(c, r) for r in range(7) for c in range(7)]
    return [], together(grid, lambda cell: far(cell) / 4.25 * 1.25)


def walk():
    """Synced: a point of light that wanders and leaves a trail."""
    path = [(0, 1), (1, 1), (2, 1), (2, 2), (3, 2), (3, 3), (4, 3), (5, 3), (5, 2), (5, 1), (6, 1), (6, 2), (6, 3), (6, 4), (5, 4), (5, 5), (4, 5),
            (4, 6), (3, 6), (3, 5), (2, 5), (2, 4), (1, 4), (1, 5), (0, 5), (0, 4), (0, 3), (0, 2)]
    return [], [(i * 3.6 / len(path), [cell]) for i, cell in enumerate(path)]


def merge():
    """Merged: light runs down two branches that join into one."""
    shape = drawn(".#...#.", ".#...#.", ".#...#.", "..#.#..", "...#...", "...#...", "...#...")
    return shape, together(shape, lambda cell: cell[1] * .17)


def blocks():
    """Projects: four blocks light up in turn."""
    shape = drawn("###.###", "###.###", "###.###", ".......", "###.###", "###.###", "###.###")
    return shape, together(shape, lambda cell: {(0, 0): 0, (1, 0): .9, (1, 1): 1.8, (0, 1): 2.7}[cell[0] // 4, cell[1] // 4])


def star():
    """Stars: a glint passes over a star."""
    shape = drawn("...#...", "...#...", "#######", ".#####.", "..#.#..", ".#...#.")
    return shape, together(shape, lambda cell: (cell[0] + cell[1]) * .11)


ICONS = {"ring": ring, "walk": walk, "merge": merge, "blocks": blocks, "glint": star}


class Card:
    def __init__(self, w):
        self.w, self.out, self.defs, self.used, self.css, self.n = w, [], [], {}, [], 0

    def add(self, s):
        self.out.append(s)

    def rect(self, x, y, w, h, fill, extra=""):
        self.add(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" fill="{fill}"{extra}/>')

    def lines(self, d, color=LINE):
        self.add(f'<path d="{d}" fill="none" stroke="{color}"/>')

    def width(self, t, size):
        return sum(FONTS["regular"]["glyphs"].get(ch, [600])[0] for ch in t) * size / 1000

    def letters(self, x, y, t, size, font="regular"):
        at, uses = 0, []
        for ch in t:
            ch = ch if ch in FONTS[font]["glyphs"] else "?"
            adv, d = FONTS[font]["glyphs"][ch]
            if d:
                uses.append(f'<use href="#{self.used.setdefault((font, ch), f"g{len(self.used)}")}" x="{at}"/>')
            at += adv
        return f'<g transform="translate({x:.2f} {y:g}) scale({size / 1000:g})">{"".join(uses)}</g>'

    def text(self, x, y, t, size=13, font="regular", fill=DIM, end=False):
        x = round(x - self.width(t, size)) if end else x
        self.add(f'<g fill="{fill}">{self.letters(x, y, t, size, font)}</g>')
        return x + self.width(t, size)

    def matrix(self, x, y, t, pitch, dot, fill=INK):
        """Dot-matrix letters, 5 by 7 dots. y is the top edge. Dots are centered on the pixel grid."""
        d, half = "", (pitch - 1) / 2
        for ch in t:
            wide, on = FONTS["dots"][ch]
            d += "".join(f"M{x + c * pitch + half:g} {y + r * pitch + half:g}h0" for c, r in on)
            x += wide * pitch
        self.add(f'<path d="{d}" fill="none" stroke="{fill}" stroke-width="{dot}" stroke-linecap="round"/>')

    def brackets(self, x, y, w, h=13):
        self.add(f'<path d="M{x + 4} {y}H{x + 1}V{y + h}H{x + 4}M{x + w - 4} {y}H{x + w - 1}V{y + h}H{x + w - 4}" fill="none" stroke="{INK}" stroke-width="2"/>')

    def glow(self, x, y, parts, size, start=0):
        """Text with a warm light that passes through it from left to right. parts: (words, font, color)."""
        self.n += 1
        n, at, shapes = self.n, x, ""
        for words, font, color in parts:
            if words == "gap":
                at += 5
                continue
            shapes += self.letters(at, y, words, size, font)
            at = self.text(at, y, words, size, font, color)
        w, top, high = at - x, y - size, size * 1.5
        box = f'x="{x - 8:.1f}" y="{top - 6:.1f}" width="{w + 16:.1f}" height="{high + 12:.1f}"'
        self.defs.append(f'<mask id="m{n}" maskUnits="userSpaceOnUse" {box}><g fill="#fff">{shapes}</g></mask>'
                         f'<mask id="h{n}" maskUnits="userSpaceOnUse" {box}><g fill="#fff" filter="url(#soft)">{shapes}</g></mask>')
        band = w * .55
        self.css.append(f"@keyframes s{n}{{from{{transform:translateX({-band - 8:.0f}px)}}70%,to{{transform:translateX({w + 8:.0f}px)}}}}.s{n}{{animation:s{n} 3.6s linear {start}s infinite}}")
        for mask, fill in ((f"h{n}", "url(#halo)"), (f"m{n}", "url(#light)")):
            self.add(f'<g class="move" mask="url(#{mask})"><rect class="s{n}" x="{x:.1f}" y="{top - 6:.1f}" width="{band:.1f}" height="{high + 12:.1f}" fill="{fill}"/></g>')
        return at

    def icon(self, x, y, kind, start=0):
        """A 7 by 7 grid of dots, 20 pixels wide, with a small moving picture in it."""
        def squares(cells):
            return "".join(f"M{x + c * 3} {y + r * 3}h2v2h-2z" for c, r in cells)

        grid = [(c, r) for r in range(7) for c in range(7)]
        self.add(f'<path fill="#38190a" d="{squares(grid)}"/>')
        shape, steps = ICONS[kind]()
        if shape:
            self.add(f'<path fill="#bd5a18" d="{squares(shape)}"/>')
        self.add('<g class="move">' + "".join(
            f'<g class="{kind}" style="animation-delay:{start + t - 7.2:.2f}s" opacity="0"><path d="{squares(cells)}"/></g>'
            for t, cells in steps) + "</g>")
        # What people see who asked for less motion: the same picture, lit and still.
        self.add(f'<path class="still" fill="#f2932f" d="{squares(shape or [c for c in grid if 1.9 < far(c) < 2.4])}"/>')

    def finish(self, h, title):
        css = ("@keyframes ring{0%{opacity:0;fill:#ffd75e}10%{opacity:1;fill:#ffd75e}28%{opacity:.9;fill:#f58a1f}48%,to{opacity:0;fill:#c9540e}}.ring{animation:ring 1.8s linear infinite}"
               "@keyframes walk{0%{opacity:0;fill:#ffe45e}3%{opacity:1;fill:#ffe45e}12%{opacity:.95;fill:#f79a24}34%,to{opacity:0;fill:#b5480c}}.walk{animation:walk 3.6s linear infinite}"
               "@keyframes merge{0%{opacity:0;fill:#ffd75e}5%{opacity:1;fill:#ffd75e}20%{opacity:1;fill:#f79a24}42%,to{opacity:0;fill:#c9540e}}.merge{animation:merge 3.6s linear infinite}"
               "@keyframes blocks{0%{opacity:0;fill:#ffc24a}5%,20%{opacity:1;fill:#ffb43a}38%,to{opacity:0;fill:#c9540e}}.blocks{animation:blocks 3.6s linear infinite}"
               "@keyframes glint{0%{opacity:0;fill:#ffe9a8}5%{opacity:1;fill:#ffe9a8}16%{opacity:1;fill:#f79a24}50%,to{opacity:0;fill:#c9540e}}.glint{animation:glint 3.6s linear infinite}"
               "@keyframes rise{from{transform:scaleY(0)}}.bar{transform-box:fill-box;transform-origin:50% 100%;animation:rise .8s cubic-bezier(.2,.8,.2,1) backwards}"
               "@keyframes twinkle{0%,60%,to{opacity:0}80%{opacity:1}}.dusk{animation:twinkle 7.2s ease-in-out infinite}"
               + "".join(self.css) +
               ".still{display:none}@media(prefers-reduced-motion:reduce){.move{display:none}.still{display:inline}.bar{animation:none}}")
        shapes = "".join(f'<path id="{g}" d="{FONTS[f]["glyphs"][c][1]}"/>' for (f, c), g in self.used.items())
        fades = ('<linearGradient id="light"><stop stop-color="#ffd9ae" stop-opacity="0"/><stop offset=".5" stop-color="#ffe9cf"/><stop offset="1" stop-color="#ffd9ae" stop-opacity="0"/></linearGradient>'
                 '<linearGradient id="halo"><stop stop-color="#ff8a2a" stop-opacity="0"/><stop offset=".5" stop-color="#ff8a2a" stop-opacity=".85"/><stop offset="1" stop-color="#ff8a2a" stop-opacity="0"/></linearGradient>'
                 '<filter id="soft" x="-20%" y="-80%" width="140%" height="260%"><feGaussianBlur stdDeviation="2.6"/></filter>')
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {h}" width="{self.w}" height="{h}" role="img">'
                f"<title>{html.escape(title)}</title><style>{css}</style><defs>{shapes}{fades}{''.join(self.defs)}</defs>\n"
                f'<rect x=".5" y=".5" width="{self.w - 1}" height="{h - 1}" rx="8" fill="#000" stroke="{LINE}"/>\n' + "\n".join(self.out) + "\n</svg>\n")


def chart(c, f, x, y, w, h, pitch):
    """Running total of merged changes, one thin bar per slice of time, stacked by language."""
    c.lines("".join(f"M{x + w * i / 6:.1f} {y}v{h}" for i in range(1, 6)) + f"M{x} {y + h / 3:.1f}h{w}M{x} {y + h * 2 / 3:.1f}h{w}", "#1b1b1b")
    names = [n for n, _ in f["languages"]]
    n = int(w // pitch)
    first, last = f["merges"][0][0], f["merges"][-1][0]
    span = max((last - first).total_seconds(), 1)
    left = x + round((w - n * pitch + 2) / 2)
    # Lightest at the bottom, darkest on top.
    order = [k for k in reversed(range(len(names))) if names[k] != "Other"] + [k for k in range(len(names)) if names[k] == "Other"]
    out, scale = [], h * .94 / len(f["merges"])
    for i in range(n):
        until = first + dt.timedelta(seconds=span * i / (n - 1))
        done = [lang for t, lang in f["merges"] if t <= until]
        at, parts = y + h, ""
        for k in order:
            high = sum((lang if lang in names else "Other") == names[k] for lang in done) * scale
            if high:
                at -= high
                parts = f'<rect x="{left + i * pitch:.1f}" y="{at:.1f}" width="{pitch - 2}" height="{y + h - at:.1f}" fill="{color(names[k], k)}"/>' + parts
        out.append(f'<g class="bar" style="animation-delay:{i * .012:.2f}s">{parts}</g>')
    c.add("".join(out))


def color(name, k):
    return OTHER if name == "Other" else HEAT[k]


def short(n):
    if n >= 1_000_000:
        return f"{n // 100_000 / 10:g}M"
    return f"{n // 1000}k" if n >= 1000 else str(n)


def cells(c, prs, x, y, w):
    """The strip on top: one square per pull request, newest on the right, brighter once merged."""
    c.brackets(x, y - 1, w, 11)
    pitch, size = 11, 6
    n = int((w - 28) // pitch)
    last = prs[-n:]
    left = x + w // 2 - (len(last) * pitch - (pitch - size)) / 2
    pick = random.Random(7)
    stars = ""
    for i, state in enumerate(last):
        c.rect(round(left + i * pitch, 1), y + 1, size, size, "#3d3d3b" if state == "merged" else "#1a1a1a")
        if pick.random() < .3:
            stars += f'<rect class="dusk" style="animation-delay:-{pick.random() * 7.2:.1f}s" x="{left + i * pitch:.1f}" y="{y + 1}" width="{size}" height="{size}" fill="{pick.choice(["#8a8a86", "#b5561d", "#8a8a86"])}" opacity="0"/>'
    c.add(f'<g class="move">{stars}</g>')


def dots_wide(value):
    return sum(FONTS["dots"][ch][0] for ch in value) * 3 - 4


def column(c, x, y, w, pad, size, stats):
    """Bracketed figures under each other: a moving icon, the number in dots, its name. All three line up."""
    number = x + pad + 20 + 8
    names = number + max(dots_wide(value) for _, value, _, _ in stats) + 9
    # Very long numbers: let each name follow its own number instead.
    level = all(names + c.width(label, size) <= x + w - 6 for label, _, _, _ in stats)
    for i, (label, value, icon, start) in enumerate(stats):
        yy = y + i * 39
        c.brackets(x, yy, w, 21)
        c.icon(x + pad, yy + 1, icon, start)
        c.matrix(number, yy, value, 3, 2.5)
        at = names if level else number + dots_wide(value) + 7
        if icon == "ring":
            c.glow(at, yy + 15, [(label, "regular", DIM)], size)
        else:
            c.text(at, yy + 15, label, size)


def legend(c, f, x, y, room, size):
    """Two rows of three, with equal space between the columns."""
    wide = [max([13 + c.width(f"{name}{n}", size) + size * .6 for name, n in f["languages"][i::3]], default=0) for i in range(3)]
    space = min(44, (room - sum(wide)) / 2)
    for i, (name, n) in enumerate(f["languages"]):
        xx, yy = x + sum(wide[:i % 3]) + space * (i % 3), y + 18 * (i // 3)
        c.rect(xx, yy - 8, 7, 7, color(name, i))
        c.text(c.text(xx + 13, yy, name, size) + size * .6, yy, str(n), size, "regular", INK)


def card(f, phone):
    W, P = (360, 16) if phone else (760, 20)
    c, R = Card(W), W - P
    y = 18
    label = "Synced from GitHub"
    long = c.width(label, SMALL) + 27
    cells(c, f["states"], P, y, R - P if phone else R - P - long - 20)
    if not phone:
        long = round(long)
        c.icon(R - long, y - 5, "walk")
        c.glow(R - long + 27, y + 9, [(label, "regular", DIM)], SMALL, -1.8)
    y += 32
    c.matrix(P, y, "OPEN SOURCE", 4, 3.3)
    c.matrix(P, y + 36, "CONTRIBUTIONS", 4, 3.3)
    left = [("Merged", f"{f['merged']:,}", "merge", 0), ("Stars" if phone else "Repo stars", short(f["stars"]), "glint", 1.4)]
    right = [("Projects", f"{f['projects']:,}", "blocks", .5), ("In review", f"{f['review']:,}", "ring", 0)]
    if phone:
        y += 64 + 22
        column(c, P, y, 167, 9, 11, left)
        column(c, P + 175, y, 153, 9, 11, right)
    else:
        y += 2
        column(c, R - 392, y, 206, 11, SMALL, left)
        column(c, R - 176, y, 176, 11, SMALL, right)
    y += 39 + 21 + (20 if phone else 22)
    # The two panels.
    side = R - P if phone else 236
    main = R - P if phone else R - P - side
    size = 12 if phone else SMALL
    top, plot = y, 74
    c.text(P + 12, top + 19, "MERGED OVER TIME", size, "bold", INK)
    legend(c, f, P + 12, top + 47, main - 24, 11.5 if phone else size)
    base = top + 76 + plot
    chart(c, f, P, top + 76, main, plot, 5 if phone else 6)
    days = [f["merges"][0][0], f["merges"][-1][0]]
    c.text(P + 12, base + 16, f["day"](days[0]), 11)
    c.text(P + main - 12, base + 16, f["day"](days[1]), 11, end=True)
    bottom = base + 24
    frame = f"M{P + .5} {top + .5}H{P + main - .5}V{bottom + .5}H{P + .5}ZM{P} {top + 28.5}h{main}M{P} {top + 75.5}h{main}M{P} {base + .5}h{main}"
    if phone:
        x, ptop, rows, cols = P, bottom + 10, 3, 2
        pbottom = ptop + 28 + rows * 21 + 9
    else:
        x, ptop, rows, cols, pbottom = P + main, top, 6, 1, bottom
    c.text(x + 12, ptop + 19, "BEST-KNOWN PROJECTS", size, "bold", INK)
    col, row = (side - 24 + (18 if phone else 0)) / cols, (pbottom - ptop - 28 - 12) / rows
    for i, (name, stars) in enumerate(f["best"][:6]):
        xx, yy = x + 12 + col * (i % cols), round(ptop + 28 + 6 + row * (i // cols + .5) + 4.5)
        room = col - (18 if phone else 0)
        value = short(stars)
        while c.width(name + " " + value, size) > room - 14:
            name = name[:-2] + "…"
        c.text(xx, yy, name, size, "regular", "#d4d4d0")
        end = c.text(xx + room, yy, value, size, end=True)
        c.add(f'<path fill="{HEAT[3]}" transform="translate({end - c.width(value, size) - 9:.1f} {yy - 4.4:.1f}) scale(.62)" d="M0 -7.2L2.1 -2.6L7 -2.1L3.3 1.3L4.4 6.2L0 3.6L-4.4 6.2L-3.3 1.3L-7 -2.1L-2.1 -2.6Z"/>')
    frame += f"M{x + .5} {ptop + .5}H{x + side - .5}V{pbottom + .5}H{x + .5}ZM{x} {ptop + 28.5}h{side}"
    c.lines(frame)
    return c.finish(round(pbottom + P), f["title"])

import math, random
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
W, H, CW, CH = 880, 400, 6, 10
COLS, ROWS = W // CW, H // CH
FPS, LOOP = 12, 96
SCALE = 2
RAMP = ":-=+*#%@"
TAIL, HEAD = 12, 58
CLICKS, WAVE = (LOOP // 4, LOOP * 3 // 4), 26
BRACE_H = 380
BG_STEP = 2
WORKERS = 2
FONT = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 10 * SCALE, index=1)
DEPTH = 26

ink = Image.open(HERE / "avatar.png").convert("L").point(lambda v: 255 * (v < 128))
ink = ink.crop(ink.getbbox())
BRACE_W = round(BRACE_H * ink.width / ink.height)
mask = Image.new("L", (W, H))
mask.paste(ink.resize((BRACE_W, BRACE_H), Image.LANCZOS), ((W - BRACE_W) // 2, (H - BRACE_H) // 2))
px = mask.load()


@cache
def cell_ink(x, y):
    return sum(px[x + dx, y + dy] for dx in (-2, 0, 2) for dy in (-4, -1, 1, 4)
               if 0 <= x + dx < W and 0 <= y + dy < H) / (12 * 255)


def coverage(x, y):
    return cell_ink(int(x), int(y))


def cursor(n):
    t = 2 * math.pi * n / LOOP
    t += 0.35 * math.sin(2 * t)
    return (W / 2 + 230 * math.cos(t) + 45 * math.sin(2 * t),
            H / 2 - 80 * math.sin(t) + 35 * math.sin(3 * t))


def shock(n, x, y):
    source, power = (x, y), 0
    for click in CLICKS:
        age = (n - click) % LOOP
        if age < WAVE:
            cx, cy = cursor(click)
            d = math.hypot(x - cx, y - cy) or 1
            power += (1 - age / WAVE) * math.exp(-(((d - 15 * age) / 14) ** 2))
            hole = 52 * math.sin(math.pi * age / WAVE)
            if d < hole:
                source = None
            elif d < 2 * hole:
                k = 2 * (d - hole) / d
                source = cx + (x - cx) * k, cy + (y - cy) * k
    return source, power


def frame(n, live=True):
    t = 2 * math.pi * n / LOOP
    trail = [(*cursor(n - i * 0.8), HEAD * (1 - i / TAIL) ** 0.8) for i in range(TAIL)]
    (hx, hy), (bx, by) = cursor(n), cursor(n - 1)
    vx, vy = hx - bx, hy - by
    rows = []
    for r in range(ROWS):
        row = ""
        for c in range(COLS):
            x, y = (c + 0.5) * CW, (r + 0.5) * CH
            rnd = random.Random(r * 1000 + c)
            a, b, k = rnd.random(), rnd.random(), rnd.random()
            sx, sy = x, y
            near = age = power = 0
            if live:
                source, power = shock(n, x, y)
                sx, sy = source or (-99, -99)
                if source and source != (x, y):
                    sx, sy = sx + (a - 0.5) * 44, sy + (b - 0.5) * 44
                for i, (cx, cy, reach) in enumerate(trail):
                    d = math.hypot(x - cx, y - cy)
                    if 1 - d / reach > near:
                        near, age, ox, oy = 1 - d / reach, i / TAIL, cx, cy
                        pull = max(0, d - reach * 0.3) / 0.7 / max(d, 1)
                if near and not pull:
                    sx = sy = -99
                elif near:
                    sx = ox + (sx - ox) * pull - vx * 1.6 * near + (a - 0.5) * 26 * near
                    sy = oy + (sy - oy) * pull - vy * 1.6 * near + (b - 0.5) * 26 * near
            cov = coverage(sx, sy)
            spark = random.Random(n % LOOP * 100000 + r * 1000 + c).random()
            if near > 0.62 and spark < 0.9 - age:
                row += "@#*+"[min(3, int(age * 4 + spark * 1.5))]
            elif cov > 0.3:
                wave = 0.5 + 0.5 * math.sin(2 * math.pi * y / 260 - 2 * t + x / 40)
                v = cov * (0.35 + 0.5 * wave + 0.15 * k + 0.4 * near + 0.8 * power)
                row += RAMP[min(len(RAMP) - 1, int(v * len(RAMP)))]
            elif near and spark < near * 0.8 * (1 - age * 0.6):
                row += "*+:."[min(3, int((1 - near) * 3 + age * 2))]
            elif spark < power * 0.9 - 0.15:
                row += ".:+*"[min(3, int(power * 4))]
            else:
                row += " "
        rows.append(row)
    return rows


def is_clear(brace, r, c):
    return not any(line[max(0, c - 1):c + 2].strip() for line in brace[max(0, r - 1):r + 2])


def field(brace, marks, shade):
    top = len(marks) - 1
    rows = []
    for r in range(ROWS):
        y = (r + 0.5) * CH
        rows.append("".join(marks[max(0, min(top, int(shade((c + 0.5) * CW, y))))] if is_clear(brace, r, c) else " "
                            for c in range(COLS)))
    return rows


def background(n, brace, ripple=True):
    t = 2 * math.pi * n / LOOP

    def shade(x, y):
        v = math.sin((x + 40 * math.sin(y / 60 + t)) / 55 - 2 * t + 0.8 * math.sin(y / 40 + t))
        v += math.sin(y / 38 + x / 90 + 2 * t) + math.sin((x - y) / 70 - 3 * t)
        if ripple:
            v += 4 * shock(n, x, y)[1]
        return v * 1.7 + 1.5

    return field(brace, " .:-=+", shade)


def volume(n):
    t = 2 * math.pi * n / LOOP
    turn = 0.8 * math.sin(t)
    co, si = math.cos(turn), math.sin(turn)
    rows = []
    for r in range(ROWS):
        row = ""
        for c in range(COLS):
            x, y = (c + 0.5) * CW - W / 2, (r + 0.5) * CH
            char = " "
            if abs(x) < 105:
                for step in range(-46, 47):
                    z = step * 2
                    u, depth = x * co + z * si, z * co - x * si
                    if abs(depth) <= DEPTH and coverage(u + W / 2, y) > 0.45:
                        if DEPTH - abs(depth) < 2.5:
                            glint = math.exp(-(((u + y * 0.5 - 100 - 330 * math.sin(t + 0.6)) / 34) ** 2))
                            char = RAMP[min(7, int(4.6 + 1.2 * co + 2.5 * glint))]
                        else:
                            char = ":-="[min(2, int((depth + DEPTH) / DEPTH * 1.5))]
                        break
            row += char
        rows.append(row)
    return rows


def orbit(n, brace):
    t = 2 * math.pi * n / LOOP

    def shade(x, y):
        x, y = (x - W / 2) / 460, y - H / 2
        angle = math.asin(x)
        v = math.sin(9 * angle + y / 42 - 2 * t) + 0.9 * math.sin(5 * angle - y / 60 + 3 * t)
        return (v * (0.45 + abs(x)) + 0.35 * math.sin(y / 24 + t)) * 2.6 + 1.2

    return field(brace, " .:-=+", shade)


def blank():
    return [[" "] * COLS for _ in range(ROWS)]


def put(grid, x, y, char):
    r, c = math.floor(y / CH), math.floor(x / CW)
    if 0 <= r < ROWS and 0 <= c < COLS:
        grid[r][c] = char


def joined(grid):
    return ["".join(row) for row in grid]


def ramp(n, start, end):
    p = max(0, min(1, (n - start) / (end - start)))
    return p * p * (3 - 2 * p)


def ink_cells():
    for r, row in enumerate(REST):
        for c, char in enumerate(row):
            if char != " ":
                yield r, c, char, random.Random(r * 1000 + c)


def rain(n):
    n %= LOOP
    grid = blank()
    for r, c, char, rnd in ink_cells():
        drop = 26 + 14 * rnd.random() + 8 * (1 - r / ROWS)
        land = 52 + 32 * (1 - r / ROWS) + 5 * rnd.random()
        if n < drop:
            y = r
        elif n < drop + 16:
            y = r + 0.22 * (n - drop) ** 2
        else:
            y = r - max(0, land - n) * 2.4
        if 0 <= y < ROWS:
            grid[int(y)][c] = "@" if land <= n < land + 3 else char if y == r else rnd.choice("|:*+")
    return joined(grid)


def drizzle(n, brace):
    grid = blank()
    for c in range(COLS):
        rnd = random.Random(c)
        if rnd.random() < 0.3:
            continue
        speed, start, size = rnd.choice((0.5, 1)), rnd.randrange(56), rnd.randrange(8, 24)
        for r in range(ROWS):
            behind = (n * speed + start - r) % 48
            if behind < size and is_clear(brace, r, c):
                grid[r][c] = "+=-:."[int(behind / size * 5)]
    return joined(grid)


def hole(n):
    n %= LOOP
    grid = blank()
    glow = ramp(n, 12, 30) * (1 - ramp(n, 60, 70))
    for r in range(ROWS):
        for c in range(COLS):
            x, y = (c + 0.5) * CW - W / 2, (r + 0.5) * CH - H / 2
            d, q, phi = math.hypot(x, y), math.hypot(x, y * 3.2), math.atan2(y * 3.2, x)
            disc = math.exp(-(((q - 125) / 48) ** 2)) * (0.72 + 0.28 * math.sin(3 * phi + q / 16 - n * math.pi / 4))
            disc *= 1 - 0.35 * x / 170
            halo = 1.1 * math.exp(-(((d - 44) / 7) ** 2))
            v = max(disc if d > 38 or y > 0 else 0, halo) * glow
            age = n - 60
            if 0 <= age < 20:
                v = max(v, (1 - age / 20) * math.exp(-(((d - 24 * age) / 20) ** 2)))
            if v > 0.24:
                grid[r][c] = RAMP[min(7, int(v * 7.5))]
    for r, c, char, rnd in ink_cells():
        x, y = (c + 0.5) * CW - W / 2, (r + 0.5) * CH - H / 2
        far, angle = math.hypot(x, y), math.atan2(y, x)
        pull = max(0, min(1, (n - 12 - 14 * far / 200 - 5 * rnd.random()) / 24))
        back = max(0, min(1, (n - 60 - 4 * rnd.random()) / 26))
        if n < 60:
            radius, turn = far * (1 - pull ** 2), 6 * pull ** 2
            if radius < 36 and pull:
                continue
        else:
            ease = 1 - (1 - back) ** 3
            radius = far * ease + 150 * rnd.random() * math.sin(math.pi * back) * (1 - back)
            turn = -2.5 * (1 - ease)
            if not back:
                continue
        moving = 0 < pull < 1 or n >= 60 and back < 1
        put(grid, W / 2 + radius * math.cos(angle + turn), H / 2 + radius * math.sin(angle + turn),
            rnd.choice("@#*+") if moving else char)
    return joined(grid)


def spiral(n, brace):
    t = 2 * math.pi * n / LOOP

    def shade(x, y):
        x, y = x - W / 2, (y - H / 2) * 1.5
        d, phi = math.log(math.hypot(x, y) + 20), math.atan2(y, x)
        return (math.sin(2 * phi + 7 * d + 3 * t) + 0.6 * math.sin(3 * phi - 5 * d - 2 * t)) * 2.4 + 1

    return field(brace, " .:-=+", shade)


def code_line(i):
    half = len(SOURCE) // 2
    return (SOURCE[i % half][:74].ljust(76) + SOURCE[half + i % half][:70]).ljust(COLS)


def code(n):
    n %= LOOP
    grid = blank()
    for r in range(ROWS):
        spots = [c for c in range(COLS) if REST[r][c] != " "]
        line = code_line(r + 7)
        letters = [(c, char) for c, char in enumerate(line) if char != " "]
        if not letters:
            continue
        spread = ramp(n, 20 + r * 0.3, 34 + r * 0.3) * (1 - ramp(n, 54 + r * 0.45, 72 + r * 0.45))
        if not spots:
            if spread == 1:
                for c, char in letters:
                    grid[r][c] = char
            continue
        for j, (c, char) in enumerate(letters):
            home = spots[j * len(spots) // len(letters)]
            grid[r][round(home + (c - home) * spread)] = char
        if spread == 0:
            for j, c in enumerate(spots):
                grid[r][c] = letters[j % len(letters)][1]
    return joined(grid)


def scroll(n, brace):
    rows = []
    for r in range(ROWS):
        line = code_line((r + n // 6) % (LOOP // 6))
        rows.append("".join(char if is_clear(brace, r, c) else " " for c, char in enumerate(line)))
    return rows


TIP = (W / 2 + BRACE_W / 2 - 4, H / 2 - 3)
STRIKES = ((18, 700, -10), (60, 890, 90))


def bolt(seed, start, end, sway):
    rnd = random.Random(seed)
    points = [start, end]
    while sway > 3:
        bent = [points[0]]
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            bent += [((ax + bx) / 2 + rnd.uniform(-sway, sway), (ay + by) / 2 + rnd.uniform(-sway, sway)), (bx, by)]
        points, sway = bent, sway / 2
    return points


def trace(grid, points, share=1, char=None):
    steps = []
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        length = math.hypot(bx - ax, by - ay)
        slope = abs(by - ay) / max(abs(bx - ax), 0.01)
        mark = char or ("-" if slope < 0.5 else "|" if slope > 3.5 else "/" if (bx - ax) * (by - ay) < 0 else "\\")
        count = max(1, int(length / 3))
        steps += [(ax + (bx - ax) * i / count, ay + (by - ay) * i / count, mark) for i in range(count)]
    for x, y, mark in steps[:int(len(steps) * share)]:
        put(grid, x, y, mark)


def flash(n):
    return max(1 - (n - at - 4) / 16 if 0 <= n - at - 4 < 16 else 0 for at, _, _ in STRIKES)


def lightning(n):
    n %= LOOP
    grid = blank()
    for r, c, char, rnd in ink_cells():
        level = RAMP.index(char) - 1
        d = math.hypot((c + 0.5) * CW - TIP[0], (r + 0.5) * CH - TIP[1])
        for at, _, _ in STRIKES:
            age = n - at - 4
            if 0 <= age < 26 and d < age * 34 + 20:
                level = max(level, 7 - (age - d / 34) * 0.35 + rnd.random())
        grid[r][c] = RAMP[max(1, min(7, int(level)))]
    for at, x, y in STRIKES:
        age = n - at
        if 0 <= age < 11:
            main = bolt(at + (age // 4) * 7, (x, y), TIP, 70)
            if age < 9 or age % 2:
                for k in (9, 15, 21):
                    fork = main[min(k, len(main) - 1)]
                    if age >= 2:
                        trace(grid, bolt(at + k, fork, (fork[0] - 90 + 9 * k, fork[1] + 110), 34), min(1, age / 5), "+:"[age > 6])
                trace(grid, main, min(1, (age + 1) / 4), "@" if 3 <= age < 7 else None)
        age -= 4
        if 0 <= age < 26:
            for k in range(34):
                rnd = random.Random(at * 100 + k)
                angle, speed, life = rnd.uniform(-1.5, 1.5), rnd.uniform(4, 15), rnd.randrange(9, 26)
                if age < life:
                    put(grid, TIP[0] + speed * age * math.cos(angle), TIP[1] + speed * age * math.sin(angle) + 0.5 * age ** 2,
                        "@*+:."[int(age / life * 5)])
            for way in (-1, 1):
                for lag in range(5):
                    r = int(H / 2 / CH + way * (age - lag * 0.5) * 1.1)
                    edge = [c for c in range(COLS) if 0 <= r < ROWS and REST[r][c] != " "]
                    if edge and age >= lag:
                        for c in (edge[0] - 1 - lag % 2, edge[-1] + 1 + lag % 2):
                            grid[r][c] = "*+*:."[lag]
    return joined(grid)


def storm(n, brace):
    t = 2 * math.pi * n / LOOP
    light = flash(n % LOOP)

    def shade(x, y):
        v = math.sin(x / 95 - t + 1.3 * math.sin(y / 50 + t)) + 0.8 * math.sin(x / 41 + y / 33 - 2 * t)
        v += 0.5 * math.sin(x / 23 - y / 19 + 3 * t)
        return (v * (1.2 + light) + 0.9 - y / H + 3 * light * math.exp(-math.hypot(x - 640, y - 90) / 260)) * 1.5

    return field(brace, " .:-=+*#", shade)


def evolve(seed):
    rnd = random.Random(seed)
    alive = {(r, c): 0 for r, c, _, _ in ink_cells() if rnd.random() < 0.6}
    history = [alive]
    for _ in range(38):
        near = {}
        for r, c in alive:
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if dr or dc:
                        near[r + dr, c + dc] = near.get((r + dr, c + dc), 0) + 1
        alive = {cell: min(3, alive.get(cell, -1) + 1) for cell, count in near.items()
                 if count == 3 or count == 2 and cell in alive}
        history.append(alive)
    return history


def life(n):
    n %= LOOP
    step = n - 12 if n <= 50 else 38 if n < 54 else 92 - n
    if step < 0:
        return REST
    grid = blank()
    for age, marks in ((3, "."), (2, ":"), (1, "+"), (0, "@#%*")):
        if step - age >= 0:
            for (r, c), old in LIFE[step - age].items():
                if 0 <= r < ROWS and 0 <= c < COLS:
                    grid[r][c] = marks[min(old, len(marks) - 1)]
    return joined(grid)


def lattice(n, brace):
    t = 2 * math.pi * n / LOOP

    def shade(x, y):
        r, c = int(y / CH), int(x / CW)
        x, y = x - W / 2, y - H / 2
        v = math.sin(math.hypot(x, y) / 38 - 3 * t) + 0.7 * math.sin(x / 70 + y / 50 + 2 * t)
        dot = r % 2 == 0 and c % 4 == 1 or v > 0.75 and (r + c) % 2 == 0
        return 1 + max(0, v * 2.2 + 1) if dot else 0

    return field(brace, " .:-+#", shade)


NODES = [((x - 195) * BRACE_H / 352 + (W - BRACE_W) / 2, (y - 68) * BRACE_H / 352 + (H - BRACE_H) / 2) for x, y in (
    (206, 79), (236, 81), (257, 104), (258, 150), (259, 196), (276, 229), (308, 242),
    (276, 256), (259, 291), (258, 338), (257, 384), (236, 407), (206, 409))]


def constellation(n):
    n %= LOOP
    grid = blank()
    drawn = 1 - ramp(n, 34, 48) if n < 50 else (n - 52) / 24
    if drawn > 0:
        trace(grid, NODES, min(1, drawn))
    for r, c, char, rnd in ink_cells():
        if n < 18 + 14 * rnd.random() or n > 77 + 13 * rnd.random():
            grid[r][c] = char
    for i, (x, y) in enumerate(NODES):
        lit = n < 48 or n >= 52 + i * 2
        beat = math.sin(2 * math.pi * (3 * n / LOOP + i * 0.37)) > 0.2
        put(grid, x, y, "@" if lit else "*" if beat else "+")
        if lit and beat and 26 < n < 84:
            for dx, dy, char in ((-CW, 0, "-"), (CW, 0, "-"), (0, -CH, "|"), (0, CH, "|")):
                put(grid, x + dx, y + dy, char)
    if 36 <= n < 50:
        for k in range(16):
            put(grid, 60 + (n - 36) * 24 - k * 6, 40 + (n - 36) * 9 - k * 2.25, "@*++===---::...."[k])
    return joined(grid)


def sky(n, brace):
    t = 2 * math.pi * n / LOOP
    grid = blank()
    for r in range(ROWS):
        for c in range(COLS):
            x, y = (c + 0.5) * CW, (r + 0.5) * CH
            v = math.sin(x / 130 + y / 70 + t) + math.sin(x / 60 - y / 45 - 2 * t) + 0.6 * math.sin(y / 28 + x / 210 + 3 * t)
            char = " " if v < 0.9 else "." if v < 1.7 else ":"
            for width, seed, odds in ((0, 1, 0.012), (48, 2, 0.02)):
                star = random.Random(seed * 1000000 + r * 1000 + ((c + n * width // LOOP) % width if width else c))
                if star.random() < odds:
                    char = ".+*#*+"[int(star.random() * 6 + 6 * star.choice((1, 2)) * n / LOOP) % 6]
            if is_clear(brace, r, c):
                grid[r][c] = char
    return joined(grid)


@cache
def glyph(char):
    left, top, right, bottom = FONT.getbbox(char, anchor="ls")
    shape = Image.new("L", (right - left, bottom - top))
    ImageDraw.Draw(shape).text((-left, -top), char, font=FONT, fill=255, anchor="ls")
    return shape, left, top


def draw(back, front):
    alpha = Image.new("L", (W * SCALE, H * SCALE))
    for rows, strength in ((back, 77), (front, 255)):
        for r, row in enumerate(rows):
            for c, char in enumerate(row):
                if char != " ":
                    shape, left, top = glyph(char)
                    alpha.paste(strength, (c * CW * SCALE + left, (r * CH + 8) * SCALE + top), shape)
    return alpha.point([round(v / 17) * 17 for v in range(256)])


def save(name, alphas):
    ends = [round(i * 1000 / FPS) for i in range(LOOP + 1)]
    for theme, color in (("light", "#000"), ("dark", "#fff")):
        images = []
        for alpha in alphas:
            image = Image.new("RGB", alpha.size, color)
            image.putalpha(alpha)
            images.append(image)
        options = dict(save_all=True, append_images=images[1:], loop=0,
                       duration=[b - a for a, b in zip(ends, ends[1:])]) if len(images) > 1 else {}
        images[0].save(ASSETS / name.format(theme), lossless=True, method=4, **options)


REST = frame(0, live=False)
SOURCE = (HERE / "code.txt").read_text().splitlines()
LIFE = evolve(378)
SCENES = {
    "brace": (frame, background),
    "volume": (volume, orbit),
    "rain": (rain, drizzle),
    "hole": (hole, spiral),
    "code": (code, scroll),
    "lightning": (lightning, storm),
    "life": (life, lattice),
    "stars": (constellation, sky),
}


def build(name):
    front, back = SCENES[name]
    loop = [front(i) for i in range(LOOP)]
    assert loop[0] == front(LOOP), "loop must be seamless"
    assert back(0, loop[0]) == back(LOOP, loop[0]), "background loop must be seamless"
    alphas = []
    for i in range(0, LOOP, BG_STEP):
        both = ["".join(b if a == " " else a for a, b in zip(*pair)) for pair in zip(loop[i], loop[i + 1])]
        behind = back(i, both)
        alphas += [draw(behind, loop[i]), draw(behind, loop[i + 1])]
    save(name + "-{}.webp", alphas)
    return name


if __name__ == "__main__":
    save("brace-{}-still.webp", [draw(background(0, REST, ripple=False), REST)])
    with ProcessPoolExecutor(WORKERS) as pool:
        for name in pool.map(build, SCENES):
            print(name, flush=True)

import math, random
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ASSETS = Path(__file__).resolve().parent.parent / "assets"
W, H, CW, CH = 880, 400, 6, 10
COLS, ROWS = W // CW, H // CH
FPS, LOOP = 12, 96
SCALE = 2
RAMP = ":-=+*#%@"
TAIL, HEAD = 12, 58
CLICKS, WAVE = (LOOP // 4, LOOP * 3 // 4), 26
BRACE_H = 380
BG_STEP = 2

ink = Image.open(ASSETS / "avatar.png").convert("L").point(lambda v: 255 * (v < 128))
ink = ink.crop(ink.getbbox())
BRACE_W = round(BRACE_H * ink.width / ink.height)
mask = Image.new("L", (W, H))
mask.paste(ink.resize((BRACE_W, BRACE_H), Image.LANCZOS), ((W - BRACE_W) // 2, (H - BRACE_H) // 2))
px = mask.load()


def coverage(x, y):
    total = 0
    for dx in (-2, 0, 2):
        for dy in (-4, -1, 1, 4):
            i, j = int(x + dx), int(y + dy)
            if 0 <= i < W and 0 <= j < H:
                total += px[i, j]
    return total / (12 * 255)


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


def background(n, brace, ripple=True):
    t = 2 * math.pi * n / LOOP
    rows = []
    for r in range(ROWS):
        row = ""
        for c in range(COLS):
            x, y = (c + 0.5) * CW, (r + 0.5) * CH
            v = math.sin((x + 40 * math.sin(y / 60 + t)) / 55 - 2 * t + 0.8 * math.sin(y / 40 + t))
            v += math.sin(y / 38 + x / 90 + 2 * t) + math.sin((x - y) / 70 - 3 * t)
            if ripple:
                v += 4 * shock(n, x, y)[1]
            clear = not any(line[max(0, c - 1):c + 2].strip() for line in brace[max(0, r - 1):r + 2])
            row += " .:-=+"[max(0, min(5, int(v * 1.7 + 1.5)))] if clear else " "
        rows.append(row)
    return rows


def draw(back, front, color):
    font = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 10 * SCALE, index=1)
    alpha = Image.new("L", (W * SCALE, H * SCALE))
    pen = ImageDraw.Draw(alpha)
    for rows, strength in ((back, 77), (front, 255)):
        for r, row in enumerate(rows):
            for c, char in enumerate(row):
                if char != " ":
                    pen.text((c * CW * SCALE, (r * CH + 8) * SCALE), char, font=font, fill=strength, anchor="ls")
    image = Image.new("RGB", alpha.size, color)
    image.putalpha(alpha.point([round(v / 17) * 17 for v in range(256)]))
    return image


def build(job):
    name, color, pictures = job
    images = [draw(back, front, color) for back, front in pictures]
    path = ASSETS / f"brace-{name}.webp"
    ends = [round((i + 1) * 1000 / FPS) for i in range(LOOP)]
    options = dict(save_all=True, append_images=images[1:], loop=0,
                   duration=[b - a for a, b in zip([0] + ends, ends)]) if len(images) > 1 else {}
    images[0].save(path, lossless=True, method=4, **options)
    return f"{path.name} {path.stat().st_size // 1024} KB"


if __name__ == "__main__":
    loop = [frame(i) for i in range(LOOP)]
    assert loop[0] == frame(LOOP), "loop must be seamless"
    assert background(0, loop[0]) == background(LOOP, loop[0]), "background loop must be seamless"
    pictures = []
    for i in range(0, LOOP, BG_STEP):
        both = ["".join(b if a == " " else a for a, b in zip(*pair)) for pair in zip(loop[i], loop[i + 1])]
        back = background(i, both)
        pictures += [(back, loop[i]), (back, loop[i + 1])]
    rest = frame(0, live=False)
    still = [(background(0, rest, ripple=False), rest)]
    jobs = [(name + suffix, color, shots) for name, color in (("light", "#000"), ("dark", "#fff"))
            for suffix, shots in (("", pictures), ("-still", still))]
    with ProcessPoolExecutor() as pool:
        print(*pool.map(build, jobs), sep="\n")

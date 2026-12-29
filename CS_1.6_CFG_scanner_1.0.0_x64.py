import array
import atexit
import math
import random
import shutil
import signal
import subprocess
import tempfile
import threading
import wave
import tkinter as tk
from tkinter import filedialog
from pathlib import Path

SUSPICIOUS = ["rcon_password", "bind ", "alias ", "connect ", "quit"]
RISKY = ["rcon_password", "connect ", "quit"]
STEP, GRAVITY = 4, 0.7
# Title letters as lines on a 4x6 grid, so snow can follow their exact shape
LETTERS = {
    "C": [[(4, 1), (3, 0), (1, 0), (0, 1), (0, 5), (1, 6), (3, 6), (4, 5)]],
    "F": [[(4, 0), (0, 0), (0, 6)], [(0, 3), (3, 3)]],
    "G": [[(4, 1), (3, 0), (1, 0), (0, 1), (0, 5), (1, 6), (3, 6), (4, 5), (4, 3), (2, 3)]],
    "S": [[(4, 1), (3, 0), (1, 0), (0, 1), (0, 2), (1, 3), (3, 3), (4, 4), (4, 5), (3, 6), (1, 6), (0, 5)]],
    "A": [[(0, 6), (0, 2), (2, 0), (4, 2), (4, 6)], [(0, 4), (4, 4)]],
    "N": [[(0, 6), (0, 0), (4, 6), (4, 0)]],
    "E": [[(4, 0), (0, 0), (0, 6), (4, 6)], [(0, 3), (3, 3)]],
    "R": [[(0, 6), (0, 0), (3, 0), (4, 1), (4, 2), (3, 3), (0, 3)], [(2, 3), (4, 6)]],
}

window = tk.Tk()
window.title("CFG Scanner")
window.geometry("1000x700")
window.minsize(700, 550)
canvas = tk.Canvas(window, highlightthickness=0, bg="#2b1655")
canvas.pack(fill="both", expand=True)

flakes, surfaces, balls, sparks, strips = [], [], [], [], []
results = [("Choose a folder to start scanning.", "#d6ecff")]
scroll, held, box = 0, None, (0, 0, 0, 0)
mouse = (0, 0)
icicles = []

VOLUME = 57                                      # music loudness, 0 to 100
MUSIC_DIR = Path(__file__).resolve().parent / "music"   # put your songs here
player, queue = None, []


# 40 original tunes: every name below gets its own key, speed, chords and melody
SONGS = [f"{a} {b}" for a in ("Snowy", "Quiet", "Frosty", "Violet", "Winter",
                              "Sleepy", "Silver", "Cozy")
         for b in ("Night", "Window", "Lights", "Drift", "Morning")]
current, paused, order, ready = None, False, [], {}
music_on = tk.BooleanVar(value=True)
own_music = tk.BooleanVar(value=False)
chosen = tk.IntVar(value=-1)


def make_song(number):
    """Build one tune and save it as a sound file."""
    pick = random.Random(number)        # same number, same song
    rate, beat = 22050, pick.uniform(0.38, 0.6)
    root = pick.randint(55, 64)
    major, minor = (0, 4, 7, 11), (0, 3, 7, 10)
    kinds = [(0, major), (2, minor), (4, minor), (5, major), (7, (0, 4, 7, 9)), (9, minor)]
    chords = [kinds[0]] + pick.sample(kinds[1:], 3)
    pattern = [pick.randrange(4) for _ in range(8)]
    samples = array.array("h", [0]) * (int(rate * beat * 32) + rate)

    def note(midi, start, length, loudness):
        step = 2 * math.pi * 440 * 2 ** ((midi - 69) / 12) / rate
        first, n = int(start * rate), int(length * rate)
        for i in range(n):
            fade = min(i / 1500, 1) * (1 - i / n) ** 2
            samples[first + i] += int(math.sin(step * i) * fade * loudness)

    for bar, (offset, shape) in enumerate(chords):
        start = bar * beat * 8
        notes = [root + offset + n for n in shape]
        for midi in notes:
            note(midi - 12, start, beat * 8, 2500)
        for i, which in enumerate(pattern):
            if pick.random() > 0.15:
                note(notes[which] + 12, start + i * beat, beat, 4000)

    path = Path(tempfile.gettempdir()) / f"cfg_scanner_song_{number}.wav"
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(samples[:int(rate * beat * 32)].tobytes() * 3)   # loop 3 times
    ready[number] = path


def stop_music():
    global player, paused
    if player:
        player.kill()
        player = None
    paused = False


def play_song(number=None):
    """Play a chosen song, or the next one in a random order."""
    global current
    stop_music()
    if number is None:
        if not order:
            order.extend(random.sample(range(len(SONGS)), len(SONGS)))
        number = order.pop()
    current = number
    chosen.set(number)
    if number not in ready:     # build it in the background so snow keeps moving
        ready[number] = None
        threading.Thread(target=make_song, args=(number,), daemon=True).start()


def start_player(path):
    global player
    player = subprocess.Popen(["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet",
                               "-volume", str(VOLUME), str(path)])


def play_music():
    """Keeps the music going. Runs a few times a second."""
    if not shutil.which("ffplay"):
        print("No music: install ffmpeg to get the ffplay program.")
        return
    finished = player is not None and player.poll() is not None
    if music_on.get():
        if current is None or finished:
            play_song()
        if player is None:
            own = [f for f in MUSIC_DIR.glob("*")
                   if f.suffix.lower() in (".mp3", ".ogg", ".flac", ".wav", ".m4a")]
            if own_music.get() and own:
                start_player(random.choice(own))
            elif ready.get(current):
                start_player(ready[current])
    window.after(300, play_music)


def pause_music():
    global paused
    if player and player.poll() is None and hasattr(signal, "SIGSTOP"):
        player.send_signal(signal.SIGCONT if paused else signal.SIGSTOP)
        paused = not paused


def toggle_music():
    if not music_on.get():
        stop_music()


def pick_song(number):
    music_on.set(True)
    own_music.set(False)
    play_song(number)


def open_menu(event):
    menu = tk.Menu(window, tearoff=0, bg="#2a1d57", fg="white",
                   activebackground="#6fb6f5", activeforeground="black")
    menu.add_command(label="Resume" if paused else "Pause", command=pause_music)
    menu.add_command(label="Next song", command=lambda: (music_on.set(True), play_song()))
    songs = tk.Menu(menu, tearoff=0, bg="#2a1d57", fg="white", selectcolor="white")
    for i, name in enumerate(SONGS):
        songs.add_radiobutton(label=name, variable=chosen, value=i,
                              columnbreak=i % 20 == 0 and i > 0,
                              command=lambda i=i: pick_song(i))
    menu.add_cascade(label="Choose song", menu=songs)
    menu.add_separator()
    menu.add_checkbutton(label="Music on", variable=music_on, command=toggle_music)
    menu.add_checkbutton(label="Play my music folder", variable=own_music,
                         command=stop_music)
    menu.tk_popup(event.x_root, event.y_root)


def burst(x, y, amount):
    """Throw snowflakes out from a point."""
    for _ in range(amount):
        angle, speed, size = random.uniform(0, 6.28), random.uniform(2, 10), random.uniform(2, 6)
        item = canvas.create_oval(x, y, x + size, y + size, fill="white",
                                  outline="", tags="fx")
        sparks.append([item, math.cos(angle) * speed, math.sin(angle) * speed - 4, 35])
    for flake in flakes:
        fx, fy = canvas.coords(flake[0])[:2]
        gap = math.hypot(fx - x, fy - y)
        if 1 < gap < 130:
            flake[4] += (fx - x) / gap * 12
            flake[5] += (fy - y) / gap * 12


def collect_snow(ball):
    """A ball touching a pile picks up the snow and grows."""
    x, bottom, r = ball["x"], ball["y"] + ball["r"], ball["r"]
    if r >= 60:
        return
    reach = int(max(r * 0.6, 6) // STEP)
    taken = 0
    for s in surfaces:
        for c in range(int(x // STEP) - reach, int(x // STEP) + reach + 1):
            h = s["h"].get(c, 0)
            if h and s["tops"][c] - h - 4 <= bottom <= s["tops"][c] + 8:
                s["h"][c] = 0
                draw_column(s, c)
                taken += h
    if taken:
        ball["r"] = min(math.sqrt(r * r + taken * 1.5), 60)
        ball["y"] -= ball["r"] - r


def blend(t):
    """Color between purple (0) and light blue (1)."""
    return "#%02x%02x%02x" % (int(60 + 70 * t), int(25 + 165 * t), int(110 + 130 * t))


def new_flake(y):
    size = random.uniform(2, 5)
    x = random.uniform(0, max(canvas.winfo_width(), 1000))
    item = canvas.create_oval(x, y, x + size, y + size, fill="#eef9ff", outline="")
    return [item, size, random.uniform(0.8, 2.4), random.uniform(0, 6.28), 0, 0]


def add_surface(tops, limit):
    """tops maps a column number to the y where snow can rest."""
    surfaces.append({"tops": tops, "h": {c: 0 for c in tops}, "items": {}, "max": limit})


def add_flat(x1, x2, y, limit=24):
    add_surface({c: y for c in range(int(x1 // STEP), int(x2 // STEP))}, limit)


def draw_column(s, c):
    h, item = s["h"][c], s["items"].get(c)
    x, y = c * STEP + STEP / 2, s["tops"][c]
    if item is None:
        item = s["items"][c] = canvas.create_line(x, y, x, y - 1, fill="#f2fbff",
                                                  width=STEP + 2, capstyle="round", tags="pile")
    canvas.coords(item, x, y, x, y - h)
    canvas.itemconfig(item, state="normal" if h > 0 else "hidden")


def add_icicle(x, y, longest):
    half = random.uniform(3.5, 6)
    # outline as (sideways, how far down), with small random ridges
    left, right = [], []
    for i in range(6):
        d = i / 6
        width = half * (1 - d) ** 0.8
        left.append((-width * random.uniform(0.7, 1.25), d))
        right.append((width * random.uniform(0.7, 1.25), d))
    shape = left + [(0, 1)] + right[::-1]
    body = canvas.create_polygon(0, 0, 0, 0, 0, 0, fill="#bfe6ff", outline="#eefaff")
    shade = canvas.create_polygon(0, 0, 0, 0, 0, 0, fill="#86bfee", outline="")
    shine = canvas.create_line(0, 0, 0, 0, fill="white", width=1)
    ice = {"x": x, "y": y, "half": half, "shape": shape, "items": (body, shade, shine),
           "length": 3, "target": random.uniform(10, longest),
           "speed": random.uniform(0.005, 0.015)}
    icicles.append(ice)
    draw_icicle(ice)


def draw_icicle(ice):
    x, y, half, length = ice["x"], ice["y"], ice["half"], ice["length"]
    body, shade, shine = ice["items"]
    canvas.coords(body, *[v for px, d in ice["shape"] for v in (x + px, y + d * length)])
    canvas.coords(shade, x + half * 0.2, y, x + half * 0.8, y, x, y + length * 0.85)
    canvas.coords(shine, x - half * 0.4, y + 2, x - half * 0.1, y + length * 0.6)


def icicle_row(x1, x2, y, longest):
    x = x1 + 8
    while x < x2 - 8:
        add_icicle(x, y, longest)
        x += random.uniform(10, 24)


def frost_branch(x, y, angle, length, depth):
    """A crystal arm that grows smaller arms, like a fern."""
    ex, ey = x + math.cos(angle) * length, y + math.sin(angle) * length
    canvas.create_line(x, y, ex, ey, fill=("#a9d8ff", "#d4efff", "#f4fdff")[depth],
                       width=2 if depth == 2 else 1, stipple="gray75" if depth else "gray50")
    if depth == 0:
        return
    for part in (0.35, 0.65, 0.9):
        bx, by = x + (ex - x) * part, y + (ey - y) * part
        for turn in (-1, 1):
            frost_branch(bx, by, angle + turn * random.uniform(0.7, 1.1),
                         length * (1 - part * 0.6) * 0.45, depth - 1)


def draw_frost(w, h):
    for edge, angle in ((0, 0), (w, math.pi)):
        for y in range(0, h + 30, 30):
            frost_branch(edge, y + random.uniform(-10, 10), angle + random.uniform(-0.9, 0.9),
                         random.uniform(25, 70), 2)
        for _ in range(120):                # tiny ice specks near the edge
            x = edge + math.cos(angle) * random.random() ** 2 * 60
            y = random.uniform(0, h)
            canvas.create_oval(x, y, x + 2, y + 2, fill="#e8f8ff", outline="",
                               stipple="gray75")


def draw_hat(mid):
    """A crooked Santa hat over the top right of the last R."""
    x, y = mid + 262, 36     # left end of the brim
    canvas.create_polygon(x + 2, y + 6, x + 14, y - 20, x + 34, y - 24, x + 58, y - 6,
                          x + 66, y + 16, x + 52, y + 2, x + 46, y + 28,
                          fill="#d92b3f", outline="#8f1528", width=2, tags="hat")
    canvas.create_line(x, y + 4, x + 46, y + 30, fill="white", width=15,
                       capstyle="round", tags="hat")
    canvas.create_oval(x + 57, y + 8, x + 75, y + 26, fill="white",
                       outline="#cfe6ff", tags="hat")


def draw_title(mid):
    unit, tops, bottoms = 9, {}, {}
    text = "CFG SCANNER"
    x = mid - (len(text) * 6 - 2) * unit / 2
    for letter in text:
        for path in LETTERS.get(letter, []):
            points = [(x + px * unit, 40 + py * unit) for px, py in path]
            canvas.create_line(*points, fill="#e9ddff", width=7, capstyle="round",
                               joinstyle="round", tags="title")
            for (ax, ay), (bx, by) in zip(points, points[1:]):
                n = int(max(abs(bx - ax), abs(by - ay))) + 1
                for i in range(n + 1):
                    px, py = ax + (bx - ax) * i / n, ay + (by - ay) * i / n - 3
                    c = int(px // STEP)
                    tops[c] = min(py, tops.get(c, py))
                    bottoms[c] = max(py + 6, bottoms.get(c, 0))
        x += 6 * unit
    for c in sorted(bottoms)[1::3]:
        add_icicle(c * STEP + 2, bottoms[c], 24)
    for c in [c for c in tops if c * STEP > mid + 258]:
        del tops[c]                 # the hat sits here, so no snow
    add_surface(tops, 9)


def draw_results():
    canvas.delete("result")
    x1, y1, x2, y2 = box
    rows = max(int((y2 - y1 - 40) / 20), 1)
    chars = max(int((x2 - x1 - 30) / 9), 10)
    for row, (text, color) in enumerate(results[scroll:scroll + rows]):
        canvas.create_text(x1 + 15, y1 + 30 + row * 20, text=text[:chars], anchor="w",
                           fill=color, tags="result", font=("DejaVu Sans Mono", 11))
    for tag in ("pile", "hat", "ball", "fx"):
        canvas.tag_raise(tag)


def scan():
    global scroll
    folder = filedialog.askdirectory()
    if not folder:
        return
    results.clear()
    found, scroll = 0, 0
    for file in Path(folder).rglob("*.cfg"):
        try:
            lines = file.read_text(errors="ignore").splitlines()
        except OSError:
            results.append((f"Could not read {file.name}", "#ff9ecb"))
            continue
        for number, line in enumerate(lines, start=1):
            low = line.lower()
            if any(w in low for w in SUSPICIOUS):
                color = "#ff9ecb" if any(w in low for w in RISKY) else "#d6ecff"
                results.append((f"{file.name} line {number}: {line.strip()}", color))
                found += 1
    results.append((f"Done. {found} lines to check.", "#9dffd0"))
    draw_results()


def layout(event):
    global box, held
    w, h, held = event.width, event.height, None
    for group in (flakes, surfaces, balls, sparks, strips, icicles):
        group.clear()
    canvas.delete("all")
    for i in range(60):
        strips.append(canvas.create_rectangle(0, i * h / 60, w, (i + 1) * h / 60 + 1, outline=""))
    mid = w / 2
    draw_frost(w, h)
    draw_title(mid)
    canvas.create_rectangle(mid - 140, 140, mid + 140, 185, fill="#8b6cf0",
                            width=3, tags=("button", "face"))
    canvas.create_text(mid, 163, text="Choose folder and scan", fill="white",
                       font=("DejaVu Sans", 13, "bold"), tags="button")
    canvas.create_rectangle(w - 120, 14, w - 16, 46, fill="#8b6cf0", outline="#b9e4ff",
                            width=2, tags="music")
    canvas.create_text(w - 68, 30, text="♫ Music", fill="white",
                       font=("DejaVu Sans", 11, "bold"), tags="music")
    box = (w * 0.18, 235, w * 0.82, h - 90)
    canvas.create_rectangle(*box, fill="#251a50", width=3, tags="frame")
    icicle_row(mid - 140, mid + 140, 186, 22)
    icicle_row(box[0], box[2], box[3] + 1, 42)
    draw_hat(mid)
    add_flat(mid - 140, mid + 140, 140)
    add_flat(box[0], box[2], box[1])
    add_flat(0, w, h - 4)
    flakes.extend(new_flake(random.uniform(-h, h)) for _ in range(200))
    draw_results()


def add_ball(x, y, r, vx=0, vy=0):
    ball = {"x": x, "y": y, "r": r, "vx": vx, "vy": vy,
            "item": canvas.create_oval(x - r, y - r, x + r, y + r, fill="white",
                                       outline="#a9dcff", width=2, tags="ball")}
    balls.append(ball)
    return ball


def ball_at(x, y):
    for ball in reversed(balls):
        if math.hypot(x - ball["x"], y - ball["y"]) <= ball["r"] + 3:
            return ball


def press(event):
    global held, mouse
    mouse = (event.x, event.y)
    held = ball_at(event.x, event.y)
    if held:
        held["vx"] = held["vy"] = 0
        return
    center = event.x // STEP
    for s in surfaces:
        near = [c for c in range(center - 9, center + 10) if c in s["tops"]]
        if not any(abs(c - center) <= 3 and s["h"][c] and
                   s["tops"][c] - s["h"][c] - 10 <= event.y <= s["tops"][c] + 5 for c in near):
            continue
        total = sum(s["h"][c] for c in near)
        if total < 12:
            return
        for c in near:
            s["h"][c] = 0
            draw_column(s, c)
        held = add_ball(event.x, event.y, max(9, min(5 + math.sqrt(total) * 1.6, 34)))
        return


def move(event):
    """Fling nearby snowflakes, and carry the held snowball."""
    global mouse
    dx, dy = event.x - mouse[0], event.y - mouse[1]
    mouse = (event.x, event.y)
    for flake in flakes:
        x, y = canvas.coords(flake[0])[:2]
        if math.hypot(x - event.x, y - event.y) < 55:
            flake[4] = max(-18, min(flake[4] + dx * 0.4, 18))
            flake[5] = max(-18, min(flake[5] + dy * 0.4, 18))


def release(event):
    global held
    held = None


def explode(event):
    global held
    ball = ball_at(event.x, event.y)
    if not ball:
        return
    held = None
    balls.remove(ball)
    canvas.delete(ball["item"])
    x, y, r = ball["x"], ball["y"], ball["r"]
    for _ in range(int(r) + 20):
        angle, speed, s = random.uniform(0, 6.28), random.uniform(3, 12), random.uniform(3, 8)
        item = canvas.create_oval(x, y, x + s, y + s, outline="", tags="fx",
                                  fill=random.choice(["white", "#a9dcff", "#c7a6ff", "#ffd6f5"]))
        sparks.append([item, math.cos(angle) * speed, math.sin(angle) * speed - 3, 30])
    word = canvas.create_text(x, y, text=random.choice(["POOF!", "SPLAT!", "BOOM!", "PLOP!"]),
                              fill="white", font=("DejaVu Sans", 22, "bold"), tags="fx")
    sparks.append([word, 0, -2, 25])


def split(event):
    """Right-click a snowball to break it into two."""
    global held
    ball = ball_at(event.x, event.y)
    if not ball or ball["r"] < 9:
        return
    held = None
    balls.remove(ball)
    canvas.delete(ball["item"])
    r = ball["r"] / math.sqrt(2)          # two halves keep the same total size
    burst(ball["x"], ball["y"], 30)
    for side in (-1, 1):
        add_ball(ball["x"] + side * r, ball["y"], r, ball["vx"] + side * 6, ball["vy"] - 6)


def wheel(event):
    global scroll
    step = -3 if event.num == 4 or event.delta > 0 else 3
    scroll = max(0, min(scroll + step, len(results) - 5))
    draw_results()


def move_balls(w, h):
    for ball in balls:
        r = ball["r"]
        if ball is held:
            x, y = mouse
            ball["vx"] = ball["vx"] * 0.4 + (x - ball["x"]) * 0.6
            ball["vy"] = ball["vy"] * 0.4 + (y - ball["y"]) * 0.6
            ball["x"], ball["y"] = x, y
            collect_snow(ball)
            continue
        ball["vy"] = min(ball["vy"] + GRAVITY, 40)
        ball["vx"] = max(-40, min(ball["vx"] * 0.995, 40))
        bottom = ball["y"] + r
        ball["x"] += ball["vx"]
        ball["y"] += ball["vy"]
        floors = [h - 4]
        for left, right, top in ((w / 2 - 140, w / 2 + 140, 140), (box[0], box[2], box[1])):
            if left <= ball["x"] <= right and bottom <= top + 1:
                floors.append(top)
        floor = min(floors)
        if ball["y"] + r > floor:
            ball["y"] = floor - r
            ball["vy"] = -ball["vy"] * 0.5 if ball["vy"] > 3 else 0
            ball["vx"] *= 0.985
        if not r <= ball["x"] <= w - r:
            ball["x"] = max(r, min(ball["x"], w - r))
            ball["vx"] *= -0.7
        if ball["y"] < r:
            ball["y"], ball["vy"] = r, abs(ball["vy"]) * 0.7
    for ball in balls:
        if ball is not held and abs(ball["vx"]) > 0.3:   # rolling picks up snow
            collect_snow(ball)
    for i, a in enumerate(balls):          # snowballs bump into each other
        for b in balls[i + 1:]:
            dx, dy = b["x"] - a["x"], b["y"] - a["y"]
            gap = math.hypot(dx, dy) or 0.1
            overlap = a["r"] + b["r"] - gap
            if overlap <= 0:
                continue
            nx, ny = dx / gap, dy / gap
            ma, mb = a["r"] ** 2, b["r"] ** 2
            closing = (a["vx"] - b["vx"]) * nx + (a["vy"] - b["vy"]) * ny
            push = max(closing, 0) * 1.6 / (ma + mb)
            for ball, sign, other in ((a, -1, mb), (b, 1, ma)):
                ball["x"] += sign * nx * overlap * other / (ma + mb)
                ball["y"] += sign * ny * overlap * other / (ma + mb)
                ball["vx"] += sign * nx * push * other
                ball["vy"] += sign * ny * push * other
    for b in balls:
        canvas.coords(b["item"], b["x"] - b["r"], b["y"] - b["r"], b["x"] + b["r"], b["y"] + b["r"])


def animate(tick=0):
    w, h = canvas.winfo_width(), canvas.winfo_height()
    if tick % 3 == 0:                      # moving purple and light blue waves
        for i, strip in enumerate(strips):
            canvas.itemconfig(strip, fill=blend(0.5 + 0.5 * math.sin(i / 9 - tick / 25)))
        glow = blend(0.5 + 0.5 * math.sin(tick / 12))
        canvas.itemconfig("frame", outline=glow)
        canvas.itemconfig("face", outline=glow)
        canvas.itemconfig("title", fill="#%02xd4ff" % int(212 + 40 * math.sin(tick / 15)))
    for ice in icicles:                    # icicles grow very slowly
        if ice["length"] < ice["target"]:
            ice["length"] += ice["speed"]
            if tick % 10 == 0:
                draw_icicle(ice)
    for flake in flakes:
        item, size, fall, offset, vx, vy = flake
        dx, dy = math.sin(tick / 30 + offset) * 0.6 + vx, fall + vy
        canvas.move(item, dx, dy)
        flake[4], flake[5] = vx * 0.93, vy * 0.93
        x, y = canvas.coords(item)[:2]
        landed = y > h or y < -h or not -20 < x < w + 20
        c = int((x + size / 2) // STEP)
        for s in surfaces:
            if landed or dy <= 0 or c not in s["tops"]:
                continue
            top = s["tops"][c] - s["h"][c]
            if s["h"][c] < s["max"] and y + size - dy <= top + 1 and y + size >= top:
                for n, add in ((c - 1, 1), (c, 2), (c + 1, 1)):
                    if n in s["tops"]:
                        s["h"][n] = min(s["h"][n] + add, s["max"])
                        draw_column(s, n)
                landed = True
        if landed:
            canvas.delete(item)
            flake[:] = new_flake(random.uniform(-150, 0))
            canvas.tag_lower(flake[0], "button")
    move_balls(w, h)
    for spark in sparks[:]:
        canvas.move(spark[0], spark[1], spark[2])
        spark[2] += 0.5
        spark[3] -= 1
        if spark[3] <= 0:
            canvas.delete(spark[0])
            sparks.remove(spark)
    canvas.tag_raise("hat")
    canvas.tag_raise("ball")
    canvas.tag_raise("fx")
    window.after(30, animate, tick + 1)


canvas.bind("<Configure>", layout)
canvas.bind("<ButtonPress-1>", press)
canvas.bind("<Motion>", move)
canvas.bind("<B1-Motion>", move)
canvas.bind("<ButtonRelease-1>", release)
canvas.bind("<Double-Button-1>", explode)
canvas.bind("<Button-3>", split)
for name in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
    canvas.bind(name, wheel)
canvas.tag_bind("button", "<ButtonRelease-1>", lambda e: None if held else scan())
canvas.tag_bind("music", "<ButtonRelease-1>", lambda e: None if held else open_menu(e))
window.after(100, animate)
window.after(300, play_music)
atexit.register(stop_music)
window.mainloop()

import array
import atexit
import math
import random
import shutil
import signal
import subprocess
import tempfile
import textwrap
import threading
import wave
import tkinter as tk
from tkinter import filedialog
from pathlib import Path
from datetime import datetime

# RISKY lines show in pink and make the cat hiss
RISKY = ["rcon_password", "rcon_address", "rcon ", "connect ", "disconnect", "retry",
         "quit", "exit", "unbindall", "host_writeconfig", "con_logfile"]
# the rest are only listed so you can check them
SUSPICIOUS = RISKY + ["bind ", "bindtoggle ", "alias ", "exec ", "password ", "setinfo ",
                      "con_filter", "incrementvar ", "cl_downloadurl", "cl_allowdownload",
                      "sv_cheats"]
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

VOLUME = 30                                      # music loudness, 0 to 100
SFX_VOLUME = 57                                  # snow, ice and other sounds
MEOW_VOLUME = 43                                 # meows
PURR_VOLUME = 30
MEOW_GAP = (20, 150)                             # random seconds between meows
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


HIDE_FILE = Path(__file__).resolve().parent / ".hide_music_notice"


def draw_notice():
    """Small clickable note, shown only when FFmpeg is missing."""
    canvas.delete("notice")
    if shutil.which("ffplay") or HIDE_FILE.exists():
        return
    canvas.create_text(canvas.winfo_width() - 16, 62, anchor="e", tags="notice",
                       text="No music (install FFmpeg)  ✕ hide", fill="white",
                       font=("DejaVu Sans", 9, "bold"))


def hide_notice(event):
    canvas.delete("notice")
    try:
        HIDE_FILE.touch()           # remember the choice for next time
    except OSError:
        pass


def play_music():
    """Keeps the music going. Runs a few times a second."""
    if not shutil.which("ffplay"):
        return
    finished = player is not None and player.poll() is not None
    if music_on.get() and not paused:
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
    menu.add_checkbutton(label="Sound effects", variable=sounds_on)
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
                       width=2 if depth == 2 else 1, tags="frost", stipple="gray75" if depth else "gray50")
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
                               stipple="gray75", tags="frost")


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


shown = []              # result lines after wrapping


def result_rows():
    return max(int((box[3] - box[1] - 40) / 20), 1)


def draw_results():
    canvas.delete("result")
    x1, y1, x2, y2 = box
    chars = max(int((x2 - x1 - 30) / 9), 10)
    shown[:] = [(part, color) for text, color in results
                for part in textwrap.wrap(text, chars, subsequent_indent="    ") or [""]]
    for row, (text, color) in enumerate(shown[scroll:scroll + result_rows()]):
        canvas.create_text(x1 + 15, y1 + 30 + row * 20, text=text, anchor="w",
                           fill=color, tags="result", font=("DejaVu Sans Mono", 11))
    for tag in ("pile", "hat", "ball", "fx"):
        canvas.tag_raise(tag)


scanning = False


def read_configs(folder, lines_found):
    """Runs in the background, so it must not touch the window."""
    try:
        for file in Path(folder).rglob("*"):
            if file.suffix.lower() != ".cfg" or not file.is_file():
                continue
            try:
                lines = file.read_text(errors="ignore").splitlines()
            except OSError:
                lines_found.append((f"Could not read {file.name}", "#ff9ecb"))
                continue
            for number, line in enumerate(lines, start=1):
                low = line.lower()
                if any(w in low for w in SUSPICIOUS):
                    color = "#ff9ecb" if any(w in low for w in RISKY) else "#d6ecff"
                    lines_found.append((f"{file.name} line {number}: {line.strip()}", color))
    except OSError as error:
        lines_found.append((f"Scan stopped early: {error}", "#ff9ecb"))


def scan():
    global scroll, scanning
    if scanning:
        return
    folder = filedialog.askdirectory()
    if not folder:
        return
    scanning, scroll = True, 0
    results[:] = [("Scanning...", "#d6ecff")]
    draw_results()
    lines_found = []
    worker = threading.Thread(target=read_configs, args=(folder, lines_found), daemon=True)
    worker.start()
    finish_scan(worker, lines_found)


def finish_scan(worker, lines_found):
    global scanning
    if worker.is_alive():
        window.after(100, finish_scan, worker, lines_found)
        return
    scanning = False
    found = sum(" line " in text for text, _ in lines_found)
    results[:] = lines_found + [(f"Done. {found} lines to check.", "#9dffd0")]
    if any(color == "#ff9ecb" and " line " in text for text, color in lines_found):
        hiss()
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
    draw_notice()
    box = (w * 0.23, 245, w * 0.77, h - 115)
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
        sfx("snow")
        return
    if pet_cat(event.x, event.y) or break_icicle(event.x, event.y):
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
        sfx("snow")
        held = add_ball(event.x, event.y, max(9, min(5 + math.sqrt(total) * 1.6, 34)))
        return


def move(event):
    """Fling nearby snowflakes, and carry the held snowball."""
    global mouse
    dx, dy = event.x - mouse[0], event.y - mouse[1]
    mouse = (event.x, event.y)
    cat_mouse(event.x, event.y, dx)
    for flake in flakes:
        x, y = canvas.coords(flake[0])[:2]
        if math.hypot(x - event.x, y - event.y) < 55:
            flake[4] = max(-18, min(flake[4] + dx * 0.4, 18))
            flake[5] = max(-18, min(flake[5] + dy * 0.4, 18))
            if abs(dx) + abs(dy) > 8:
                sfx("flake")
    for ice in icicles:
        if abs(ice["x"] - event.x) < 6 and ice["y"] < event.y < ice["y"] + ice["length"]:
            sfx("ice")


def release(event):
    global held
    held = None
    cat_release()


def explode(event):
    global held
    ball = ball_at(event.x, event.y)
    if not ball:
        return
    held = None
    balls.remove(ball)
    canvas.delete(ball["item"])
    x, y, r = ball["x"], ball["y"], ball["r"]
    sfx("boom")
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
    sfx("split")
    for side in (-1, 1):
        add_ball(ball["x"] + side * r, ball["y"], r, ball["vx"] + side * 6, ball["vy"] - 6)


def wheel(event):
    global scroll
    step = -3 if event.num == 4 or event.delta > 0 else 3
    scroll = max(0, min(scroll + step, len(shown) - result_rows()))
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
            if ball["vy"] > 5:
                sfx("bounce")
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
    cat_step(w, h, tick)
    window.after(30, animate, tick + 1)


# ---------- sound effects ----------
sounds_on = tk.BooleanVar(value=True)
effects, last_sound = [], {}
NOTES = (0, 2, 4, 7, 9, 12)                      # pitches that sound nice together
SOUND_KINDS = {"snow": (300, 0.08), "bounce": (180, 0.1), "split": (420, 0.15),
               "boom": (110, 0.35), "ice": (1400, 0.18), "flake": (900, 0.06),
               "meow": (600, 0.3), "melt": (700, 0.12),
               "hiss": (500, 0.9), "purr": (90, 0.7), "crack": (1900, 0.3)}


def random_meow():
    sfx("meow")
    window.after(random.randint(*MEOW_GAP) * 1000, random_meow)


def make_meow(path):
    """Synthesize a "mee-ow": a voice pitch shaped by a mouth that opens and closes."""
    rate, length, phase = 22050, random.uniform(0.55, 0.85), 0
    base, data, n = random.uniform(480, 640), array.array("h"), int(22050 * length)
    for i in range(n):
        t = i / n
        pitch = base * (0.85 + 0.45 * math.sin(math.pi * min(t * 1.3, 1))) - 120 * t * t
        pitch *= 1 + 0.015 * math.sin(2 * math.pi * 6 * i / rate)      # wobble
        phase += 2 * math.pi * pitch / rate
        mouth = math.sin(math.pi * t)
        first, second = 400 + 650 * mouth, 2500 - 1400 * t
        value = 0
        for k in range(1, 10):
            f = k * pitch
            strength = (math.exp(-((f - first) / 260) ** 2)
                        + 0.6 * math.exp(-((f - second) / 400) ** 2) + 0.08) / k ** 0.3
            value += strength * math.sin(k * phase)
        fade = min(t / 0.12, 1, (1 - t) / 0.35)
        data.append(max(-32000, min(int(value * fade * 6000), 32000)))
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(data.tobytes())


def make_purr(path):
    """A warm rumble with a gentle flutter, breathing in and out."""
    rate, data, soft, phase = 22050, array.array("h"), 0.0, 0.0
    for length, speed, loud in ((1.3, 27, 0.7), (1.7, 24, 1.0)):
        n = int(rate * length)
        for i in range(n):
            t = i / rate
            phase = (phase + speed * random.uniform(0.95, 1.05) / rate) % 1
            flutter = 0.6 + 0.4 * math.sin(2 * math.pi * phase)   # never fully silent
            chest = sum(math.sin(2 * math.pi * speed * k * t + k) * w
                        for k, w in ((3, 0.3), (5, 0.35), (8, 0.25), (11, 0.15), (15, 0.08)))
            soft += 0.08 * (random.uniform(-1, 1) - soft)         # quiet breath
            swell = math.sin(math.pi * i / n) ** 0.7
            value = (chest * 0.6 + soft * 0.9) * flutter * swell * loud
            data.append(int(max(-1, min(value, 1)) * 20000))
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(data.tobytes())


def sfx(kind):
    now = window.tk.call("clock", "milliseconds")
    if not sounds_on.get() or not shutil.which("ffplay") or now - last_sound.get(kind, 0) < (2800 if kind == "purr" else 160):
        return
    effects[:] = [e for e in effects if e.poll() is None]
    if len(effects) >= 4:
        return
    last_sound[kind] = now
    base, length = SOUND_KINDS[kind]
    note = random.choice(NOTES)
    path = Path(tempfile.gettempdir()) / f"cfg_sfx_{kind}_{note}.wav"
    own_meow = Path(__file__).resolve().parent / "meow.wav"    # your own recording
    if kind == "meow":
        path = own_meow if own_meow.exists() else path.with_name(f"cfg_meow_{note}.wav")
        if not path.exists():
            make_meow(path)
    if kind == "purr":
        own_purr = Path(__file__).resolve().parent / "purr.wav"
        path = own_purr if own_purr.exists() else path.with_name("cfg_purr_v3.wav")
        if not path.exists():
            make_purr(path)
    if not path.exists():
        rate, phase, data = 22050, 0, array.array("h")
        n = int(rate * length)
        for i in range(n):
            bend = 1 + 0.5 * math.sin(math.pi * i / n) if kind == "meow" else 1
            phase += 2 * math.pi * base * 2 ** (note / 12) * bend / rate
            value = math.sin(phase)
            if kind == "crack":        # sharp snap, then glassy shards ringing
                snap = random.uniform(-1, 1) if i < n * 0.12 else 0
                chips = sum(math.sin(phase * m) for m in (1, 1.47, 2.09)) / 3
                value = snap + chips * (1 if (i // 900) % 2 == 0 else 0.4)
                value = max(-1, min(value, 1))
            if kind == "hiss":
                value = random.uniform(-1, 1)
            if kind in ("snow", "boom"):
                value = value * 0.4 + random.uniform(-0.6, 0.6)
            data.append(int(value * 9000 * min(i / 200, 1) * (1 - i / n) ** 2))
        with wave.open(str(path), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(rate)
            out.writeframes(data.tobytes())
    effects.append(subprocess.Popen(["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet",
                                     "-volume", str({"meow": MEOW_VOLUME, "purr": PURR_VOLUME}.get(kind, SFX_VOLUME)),
                                     str(path)]))


def break_icicle(x, y, reach=8):
    for ice in icicles:
        if (ice["length"] > 8 and abs(ice["x"] - x) <= reach
                and ice["y"] - reach <= y <= ice["y"] + ice["length"] + reach):
            burst_ice(ice["x"], ice["y"] + ice["length"] / 2)
            ice["length"] = 3                    # it will slowly grow back
            draw_icicle(ice)
            sfx("crack")
            return True
    return False


def burst_ice(x, y):
    for _ in range(9):
        item = canvas.create_polygon(x, y, x + 4, y + 2, x + 1, y + 8, fill="#cfefff",
                                     outline="", tags="fx")
        sparks.append([item, random.uniform(-4, 4), random.uniform(-4, 1), 30])


# ---------- the cat ----------
cat_frames = {}
OUTLINE = "#000000"              # color of the cat's outer outline
cat = {"x": None, "mode": "sit", "timer": 90, "goal": 0, "jump": 0, "target": None, "alt": 0, "v": 0, "face": -1, "hop": 0,
       "grab": None, "fall": 0, "stroke": 0, "strokes": 0, "stroked_at": 0}


def gait_feet(frame):
    """Where each paw is in the step. Frames 0-15 walk, 16-31 run."""
    running, phase = frame >= 16, (frame % 16) / 16
    if running:                 # both back legs push, then both front legs reach
        offsets, duty, stride, lift = (0.1, 0.0, 0.6, 0.5), 0.4, 14, 6
    else:                       # one paw at a time, three stay on the ground
        offsets, duty, stride, lift = (0.5, 0.0, 0.75, 0.25), 0.75, 9, 4
    feet = []
    for hip, offset in zip((16, 21, 33, 38), offsets):
        t = (phase - offset) % 1
        if t < duty:            # planted: slides back exactly as the body moves on
            dx, low = stride / 2 - stride * t / duty, 45
        else:                   # swinging forward through the air
            u = (t - duty) / (1 - duty)
            dx = -stride / 2 + stride * (1 - math.cos(math.pi * u)) / 2
            low = 45 - lift * math.sin(math.pi * u)
        feet.append((hip, hip + dx, low))
    return feet


def gait_bob(frame):
    return (2.0 if frame >= 16 else 0.8) * abs(math.sin(math.pi * frame / 8))


def render_cat(pose, frame, face):
    """Paint one 56x48 picture of the cat from simple shapes, with shading."""
    key = (pose, frame, face, cat.get("tail", 0))
    if key in cat_frames:
        return cat_frames[key]
    orange, dark, light, cream = "#f59331", "#c96418", "#ffb45c", "#fff3e2"
    red, white, ink, pink = "#d92b3f", "#ffffff", "#2a1420", "#ff8fae"
    dots = {}

    def oval(cx, cy, rx, ry, color):
        for y in range(int(cy - ry), int(cy + ry) + 1):
            for x in range(int(cx - rx), int(cx + rx) + 1):
                if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1:
                    dots[x, y] = color

    def line(points, width, color):
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            for i in range(21):
                oval(ax + (bx - ax) * i / 20, ay + (by - ay) * i / 20, width, width, color)

    def whisker(a, b):              # one unbroken pixel line
        steps = int(max(abs(b[0] - a[0]), abs(b[1] - a[1]))) or 1
        for i in range(steps + 1):
            dots[round(a[0] + (b[0] - a[0]) * i / steps),
                 round(a[1] + (b[1] - a[1]) * i / steps)] = white

    def triangle(a, b, c, color):
        for y in range(48):
            for x in range(56):
                sides = [(q[0] - p[0]) * (y - p[1]) - (q[1] - p[1]) * (x - p[0])
                         for p, q in ((a, b), (b, c), (c, a))]
                if all(v >= 0 for v in sides) or all(v <= 0 for v in sides):
                    dots[x, y] = color

    wave_ = math.sin(cat.get("tail", 0) * math.pi / 4)
    blink = pose == "sit" and frame == 7

    def head(x, y, eyes):
        for side in (-1, 1):
            triangle((x + side * 10, y - 2), (x + side * 9, y - 13), (x + side * 2, y - 7), orange)
            triangle((x + side * 8, y - 4), (x + side * 8, y - 10), (x + side * 4, y - 7), pink)
        oval(x, y, 11, 9, orange)
        oval(x, y + 4, 7, 4.5, cream)
        for dx in (-2, 0, 2):
            line([(x + dx, y - 8), (x + dx, y - 5)], 0.5, dark)
        for side in (-1, 1):
            if eyes == "shut":
                line([(x + side * 7, y), (x + side * 5, y + 1), (x + side * 3, y)], 0.5, ink)
            else:
                oval(x + side * 5, y, 2.4, 2.6, "#8fd14f")
                oval(x + side * 5, y, 0.8 if eyes == "angry" else 1.4, 2.2, ink)
                dots[x + side * 5 - 1, y - 1] = white

            # Thin expressive eyebrows
            if eyes == "angry":
                line([(x + side * 8, y - 5), (x + side * 3, y - 2)], 0.7, ink)
            else:
                line([(x + side * 7, y - 4), (x + side * 4, y - 4)], 0.35, dark)

            for dy in (3, 5):
                whisker((x + side * 7, y + dy), (x + side * 14, y + dy - 1))
        oval(x, y + 3, 1.4, 1, pink)
        if eyes == "angry":
            oval(x, y + 6, 3, 2.5, ink)
            dots[x - 2, y + 5] = dots[x + 2, y + 5] = white
        else:
            line([(x - 2, y + 6), (x, y + 5), (x + 2, y + 6)], 0.3, ink)
        triangle((x - 5, y - 8), (x + 7, y - 8), (x + 6, y - 17), red)     # santa hat
        line([(x + 6, y - 16), (x + 12, y - 12)], 1.6, red)
        line([(x - 6, y - 8), (x + 8, y - 8)], 1.6, white)
        oval(x + 13, y - 11, 2.4, 2.4, white)
        for i, (dx, dy) in enumerate(((-13, -1), (-13, -6), (-11, -12), (-7, -13), (-4, -10))):
            oval(x + dx, y + dy, 1.1, 1.1, "#3dff6e" if (i + frame // 2) % 2 else "#ff3b3b")

    def side_head(x, y, angry=False):
        """Head in profile, looking the way the cat is going."""
        triangle((x + 1, y - 6), (x + 7, y - 14), (x + 8, y - 4), dark)       # far ear
        oval(x, y, 9, 8.5, orange)
        oval(x + 8, y + 3, 4.5, 3.6, cream)                                    # muzzle
        triangle((x - 8, y - 3), (x - 5, y - 15), (x + 1, y - 7), orange)     # near ear
        triangle((x - 6, y - 6), (x - 5, y - 11), (x - 2, y - 7), pink)
        oval(x + 4, y - 1, 2, 2.6, "#8fd14f")
        oval(x + 4, y - 1, 0.8 if angry else 1.1, 2.2, ink)
        oval(x + 12, y + 1, 1.2, 1, pink)                                      # nose
        for dy in (2, 6):
            whisker((x + 8, y + 4), (x + 15, y + dy))
        if angry:
            line([(x + 1, y - 5), (x + 7, y - 3)], 0.5, ink)
            oval(x + 9, y + 6, 2.6, 2, ink)
            dots[x + 9, y + 5] = white
        triangle((x - 2, y - 8), (x + 7, y - 7), (x - 3, y - 16), red)         # santa hat
        line([(x - 3, y - 15), (x - 10, y - 13)], 1.6, red)
        line([(x - 2, y - 8), (x + 7, y - 6)], 1.5, white)
        oval(x - 11, y - 12, 2.2, 2.2, white)
        for i, (dx, dy) in enumerate(((-10, -3), (-9, -8), (-7, -14), (-3, -12), (0, -6))):
            oval(x + dx, y + dy, 1, 1, "#3dff6e" if (i + frame // 2) % 2 else "#ff3b3b")

    if pose == "climb":                     # hanging on the wall, paws take turns
        reach = math.sin(frame * math.pi / 4) * 4
        line([(27, 38), (19, 43), (12 + wave_ * 2, 40), (11 + wave_ * 3, 32)], 2.2, orange)  # tail
        for y, step, shade in ((24, -reach, dark), (36, reach, dark),
                               (27, reach, orange), (39, -reach, orange)):
            line([(29, y), (37, y - 2 + step / 2), (43, y - 4 + step)], 2, shade)
            oval(44, y - 4 + step, 2.2, 2.2, cream)
        oval(29, 31, 7.5, 12, orange)
        oval(32, 32, 3.5, 8, cream)
        side_head(29, 17)
    elif pose == "swipe":                   # crouch, pull the paw back, then smack
        paw = [(34, 36), (29, 30), (27, 25), (46, 30), (52, 37), (51, 42), (46, 45), (42, 45)][frame]
        lean = (-1, -2, -3, 2, 4, 3, 1, 0)[frame]
        line([(15, 31), (7, 28), (6 + wave_ * 2, 17)], 2.4, orange)
        for hip, foot, shade in ((17, 13, dark), (22, 20, orange), (31, 31, dark)):
            line([(hip, 34), (foot, 45)], 2, shade)
            oval(foot + 1, 45, 2.6, 1.6, cream)
        oval(24 + lean / 2, 33, 12, 8, orange)
        oval(25 + lean / 2, 37, 8, 4, cream)
        side_head(35 + lean, 25)
        line([(33 + lean / 2, 35), paw], 2.2, orange)
        oval(paw[0], paw[1], 3, 2.6, cream)
        if frame in (3, 4):                 # swoosh lines
            line([(44, 22), (51, 26), (54, 32)], 0.4, white)
    elif pose == "sleep":
        puff = 1 if frame % 8 < 4 else 0                     # breathing
        oval(30, 37 - puff / 2, 19, 9 + puff, orange)
        for x in (28, 34, 40):
            line([(x, 29), (x + 2, 34)], 0.8, dark)
        line([(46, 40), (50, 44), (38, 45), (26, 44)], 2.6, orange)
        head(17, 36, "shut")
    elif pose == "sit":
        line([(36, 43), (47, 44), (50 + wave_ * 2, 38), (48 + wave_ * 4, 31)], 2.4, orange)
        oval(28, 36, 11, 10, orange)
        oval(28, 36, 6, 8, cream)
        for x in (23, 33):
            line([(x, 36), (x, 45)], 2.2, orange)
            oval(x, 45, 3, 2, cream)
        head(28, 23, "shut" if blink else "open")
    elif pose == "paw":
        line([(36, 43), (48, 42), (50, 34)], 2.4, orange)
        oval(28, 36, 11, 10, orange)
        oval(28, 36, 6, 8, cream)
        line([(33, 36), (33, 45)], 2.2, orange)
        line([(21, 34), (15, 40 + wave_ * 3)], 2.4, orange)     # patting the snow
        oval(15, 40 + wave_ * 3, 3, 2.4, cream)
        head(28, 23, "open")
    else:                                                    # side view, facing right
        hiss_ = pose == "hiss"
        bob = gait_bob(frame) if pose == "walk" else 0
        body_y = 30 - bob - (4 if hiss_ else 0)
        if pose == "walk":
            feet = gait_feet(frame)
        elif pose == "jump":
            feet = [(16, 9, 41), (21, 15, 43), (33, 42, 37), (38, 47, 36)]
        else:
            feet = [(16, 15, 45), (21, 22, 45), (33, 32, 45), (38, 39, 45)]
        for i, (hip, foot, low) in enumerate(feet):
            shade = dark if i % 2 == 0 else orange
            knee = (hip + foot) / 2 - 1
            if pose == "walk":          # hind hocks bend back, front wrists fold when lifted
                knee = (hip + foot) / 2 + (-2.5 if i < 2 else (45 - low) * 0.7)
            line([(hip, body_y + 3), (knee, (body_y + low) / 2 + 2), (foot, low)], 2, shade)
            oval(foot + 1, low, 2.6, 1.6, cream)
        if hiss_:
            line([(15, body_y), (7, 17), (9 + wave_, 5)], 3.6, orange)    # puffed tail
        else:
            line([(15, body_y - 1), (7, body_y - 5), (5 + wave_ * 3, body_y - 14)], 2.4, orange)
        oval(27, body_y, 13, 8, orange)
        oval(27, body_y + 4, 9, 4, cream)
        if hiss_:
            oval(26, body_y - 5, 9, 7, orange)                # arched back
        for x in (20, 26, 32):
            line([(x, body_y - (11 if hiss_ else 7)), (x + 1, body_y - 3)], 0.8, dark)
        side_head(39, int(body_y - 5 + (6 if hiss_ else 0)), hiss_)

    edge = {(x + dx, y + dy) for x, y in dots for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))}
    picture = tk.PhotoImage(width=56, height=48)
    filled = dots.keys() | edge
    glow = {(x + dx, y + dy) for x, y in edge for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))}
    for x, y in glow - filled:                               # thicker outer outline
        if 0 <= x < 56 and 0 <= y < 48:
            picture.put(OUTLINE, to=(x if face > 0 else 55 - x, y))
    for x, y in edge - dots.keys():                          # dark outline
        if 0 <= x < 56 and 0 <= y < 48:
            picture.put(OUTLINE, to=(x if face > 0 else 55 - x, y))
    for (x, y), color in dots.items():
        if 0 <= x < 56 and 0 <= y < 48:
            if color == orange and (x, y - 2) not in dots:
                color = light
            elif color == orange and (x, y + 3) not in dots:
                color = dark
            picture.put(color, to=(x if face > 0 else 55 - x, y))
    cat_frames[key] = picture.zoom(2)
    return cat_frames[key]



def draw_cat(h, tick):
    mode, face, frame = cat["mode"], cat["face"], tick // 3 % 8

    if mode == "sleep" and abs(cat["v"]) < 0.3 and abs(cat["x"] - cat["goal"]) < 6:
        pose, frame = "sleep", tick // 10 % 8

    elif mode == "hiss":
        pose = "hiss"

    elif mode in ("carried", "fall"):
        pose, frame = "jump", 0

    elif mode == "pet":
        pose, frame = "sit", 7

    elif mode == "swipe":
        pose, frame = "swipe", min(cat["timer"] // 3, 7)

    elif mode == "climb" and 0 < cat["alt"] < top_of_box(h):
        pose, frame = "climb", int(cat["alt"] // 5) % 8
        face = cat["face"] = 1 if cat["goal"] < box[0] else -1

    elif mode == "down" and 0 < cat["alt"] < top_of_box(h):
        pose, frame = "jump", 0

    elif cat["hop"] > 4:
        pose, frame = "jump", 0

    elif mode in ("zoom", "flee"):
        pose, frame = "walk", tick // 2 % 8

    elif mode == "bop":
        pose, frame = "sit", tick // 3 % 8

    elif abs(cat["v"]) > 0.05:
        pose = "walk"

    elif mode == "make":
        pose = "paw"

    else:
        pose, frame = "sit", tick // 7 % 8

    if pose in ("sit", "sleep", "paw"):
        face = 1

    canvas.delete("cat")

    bob = abs(math.sin(tick * 0.35)) * 5 if mode == "bop" else 0

    y = h - 4 - cat["alt"] - cat["hop"] - bob
    x = cat["x"] + (8 * face if pose == "climb" else 0)

    canvas.create_image(
        x, y + 4,
        image=render_cat(pose, frame, face),
        anchor="s",
        tags="cat"
    )

    if pose == "hiss":
        canvas.create_text(
            cat["x"], y - 92,
            text="HISSS!",
            fill="#ff9ecb",
            tags="cat",
            font=("DejaVu Sans", 16, "bold")
        )

    if pose == "sleep":
        canvas.create_text(
            cat["x"] + 30, y - 50 - tick % 40 / 2,
            text="z Z",
            fill="white",
            font=("DejaVu Sans", 11, "bold"),
            tags="cat"
        )



def top_of_box(h):
    return h - 4 - box[1]           # how high the cat must be to stand on the box


def hiss():
    """The scanner found something risky."""
    cat["mode"], cat["timer"], cat["jump"] = "hiss", 90, 20
    sfx("hiss")


def climb_step(h):
    """Walk to the side of the box, scramble up, then step onto the top."""
    if cat["alt"] < top_of_box(h):
        if walk_to(cat["goal"]):
            cat["alt"] = min(cat["alt"] + 2.5, top_of_box(h))
    else:
        inside = box[0] + 60 if cat["goal"] < box[0] else box[2] - 60
        if walk_to(inside):
            done()


def down_step():
    """Walk off the side of the box and drop to the ground."""
    if walk_to(cat["goal"]):
        cat["alt"] = max(cat["alt"] - 8, 0)
        if cat["alt"] == 0:
            done()



def choose_action(w):
    grounded = [
        b for b in balls
        if b is not held and b["y"] + b["r"] > canvas.winfo_height() - 12
    ]

    night = datetime.now().hour >= 21 or datetime.now().hour < 8

    if not music_on.get():
        # No music: make a snowball or chase an existing one.
        action = "play" if grounded else "make"
    elif night:
        # Nighttime: energetic, playful and occasionally sleepy.
        action = random.choice([
            "zoom", "zoom", "zoom",
            "walk", "walk", "walk",
            "bop", "bop",
            "play" if grounded else "make",
            "swat", "climb", "sleep"
        ])
    else:
        # Daytime: mostly sleeping, with occasional activities.
        action = random.choice([
            "sleep", "sleep", "sleep", "sleep",
            "sleep", "sleep",
            "walk", "walk",
            "melt", "swat",
            "bop",
            "play" if grounded else "make"
        ])

    side = box[0] - 40 if cat["x"] < w / 2 else box[2] + 40

    if cat["alt"]:
        action = random.choice(["walk", "walk", "sleep", "down"])
    elif action not in ("zoom", "bop", "make", "play") and random.random() < 0.25:
        action = "climb"

    cat["mode"] = action

    if action in ("climb", "down"):
        cat["goal"] = side
        cat["jump"] = 24 if action == "climb" else 0

    elif action == "sleep" and cat["alt"]:
        cat["goal"] = random.uniform(box[0] + 60, box[2] - 60)
        cat["timer"] = 450 if night else 800

    elif action == "sleep":
        cat["goal"] = w - 70
        cat["timer"] = 450 if night else 900

    elif action == "melt":
        cat["goal"] = random.choice([60, w - 60])

    elif action == "play":
        cat["target"] = random.choice(grounded)

    elif action == "swat":
        ripe = [
            i for i in icicles
            if i["y"] > 200 and i["length"] > 12
        ]
        if ripe:
            cat["target"] = random.choice(ripe)
            cat["goal"] = cat["target"]["x"]
        else:
            cat["mode"] = "walk"

    elif action == "bop":
        cat["timer"] = random.randint(90, 180)

    elif action == "zoom":
        if cat["x"] < box[0] + (box[2] - box[0]) / 2:
            cat["goal"] = 45
        else:
            cat["goal"] = w - 45

    if cat["mode"] == "walk":
        low, high = (box[0] + 40, box[2] - 40) if cat["alt"] else (60, w - 60)
        cat["goal"] = random.uniform(low, high)

    if action == "make":
        cat["timer"] = 70



def walk_to(x):
    """Speed up and slow down gently, like a real animal."""
    gap = x - cat["x"]
    wanted = max(-3.1, min(gap * 0.08, 3.1))
    cat["v"] += max(-0.25, min(wanted - cat["v"], 0.25))
    cat["x"] += cat["v"]
    if abs(cat["v"]) > 0.01:
        cat["face"] = 1 if cat["v"] > 0 else -1
    if abs(gap) < 5:
        cat["v"] = 0
        return True
    return False



def cat_step(w, h, tick):
    if cat["x"] is None:
        cat["x"] = w - 70

    cat["x"] = max(40, min(cat["x"], w - 40))
    cat["jump"] = max(cat["jump"] - 2, 0)
    cat["hop"] += (cat["jump"] - cat["hop"]) * 0.25

    if cat["mode"] in ("sit", "hiss", "make"):
        cat["v"] = 0

    if cat["alt"] and cat["mode"] not in ("climb", "down", "carried", "fall"):
        cat["alt"] = top_of_box(h)

    mode = cat["mode"]

    if mode == "carried":
        pass

    elif mode == "fall":
        fall_step(h)

    elif mode == "pet":
        cat["timer"] -= 1
        if cat["timer"] <= 0:
            done()

    elif mode == "climb":
        climb_step(h)

    elif mode == "down":
        down_step()

    elif mode == "hiss":
        cat["timer"] -= 1
        if cat["timer"] <= 0:
            cat["mode"] = "flee"
            center = (box[0] + box[2]) / 2
            cat["goal"] = 45 if cat["x"] < center else w - 45
            cat["v"] = 0

    elif mode == "flee" or mode == "zoom":
        direction = 1 if cat["goal"] > cat["x"] else -1
        cat["v"] += direction * 0.55
        cat["v"] = max(-6.5, min(6.5, cat["v"]))
        cat["x"] += cat["v"]

        if ((direction > 0 and cat["x"] >= cat["goal"]) or
                (direction < 0 and cat["x"] <= cat["goal"])):
            cat["x"] = cat["goal"]
            done()

    elif mode == "bop":
        cat["timer"] -= 1
        cat["hop"] = 2 + abs(math.sin(tick * 0.35)) * 5

        if not music_on.get() or cat["timer"] <= 0:
            cat["hop"] = 0
            choose_action(w)

    elif mode == "sit":
        cat["timer"] -= 1
        if cat["timer"] <= 0:
            choose_action(w)

    elif mode == "sleep":
        cat["timer"] -= 1
        if cat["timer"] <= 0:
            done()

    elif mode == "walk" and walk_to(cat["goal"]):
        done()

    elif mode == "make":
        cat["timer"] -= 1
        if cat["timer"] % 14 == 0:
            burst(cat["x"] + 45, h - 12, 3)
            sfx("snow")

        if cat["timer"] <= 0:
            if len(balls) < 6:
                add_ball(max(20, min(cat["x"] + 45, w - 20)), h - 20, 14)
            done()

    elif mode == "play":
        ball = cat["target"]

        if ball not in balls or ball is held:
            done()
        else:
            reach = ball["r"] + 40
            side = 1 if ball["x"] >= cat["x"] else -1

            if not 40 <= ball["x"] - side * reach <= w - 40:
                side = -side

            stand = ball["x"] - side * reach
            walk_to(stand)

            if abs(stand - cat["x"]) < 12:
                cat["mode"], cat["timer"], cat["v"], cat["face"] = "swipe", 0, 0, side

    elif mode == "swipe":
        cat["timer"] += 1
        ball = cat["target"]

        if cat["timer"] == 10 and ball in balls and ball is not held:
            if abs(ball["x"] - cat["x"]) < ball["r"] + 65:
                ball["vx"] = cat["face"] * random.uniform(7, 12)
                ball["vy"] = -random.uniform(5, 9)
                burst(ball["x"] - cat["face"] * ball["r"], ball["y"], 6)
                sfx("bounce")

        if cat["timer"] >= 24:
            done()

    elif mode == "swat" and walk_to(cat["goal"]):
        ice = cat["target"]
        cat["jump"] = max(h - 80 - (ice["y"] + ice["length"]), 0) + 16
        break_icicle(ice["x"], ice["y"] + 4)
        done()

    elif mode == "melt":
        arrived = walk_to(cat["goal"])
        near = canvas.find_overlapping(cat["x"] - 75, h - 130, cat["x"] + 75, h)

        frost = [
            i for i in near
            if "frost" in canvas.gettags(i)
            and canvas.itemcget(i, "state") != "hidden"
        ]

        for item in frost[:4]:
            canvas.itemconfig(item, state="hidden")
            window.after(25000, lambda i=item: canvas.itemconfig(i, state="normal"))
            x1, y1 = canvas.bbox(item)[:2] if canvas.bbox(item) else (cat["x"], h - 60)

            if random.random() < 0.3:
                drop = canvas.create_oval(
                    x1, y1, x1 + 4, y1 + 6,
                    fill="#7fd4ff", outline="", tags="fx"
                )
                sparks.append([drop, 0, 1, 25])
                sfx("melt")

        if arrived and not frost:
            done()

    draw_cat(h, tick)
    canvas.tag_raise("cat")



def done():
    cat["mode"], cat["timer"] = "sit", random.randint(40, 160)


def on_cat(x, y):
    if cat["x"] is None:
        return False
    feet = canvas.winfo_height() - 4 - cat["alt"]
    return abs(x - cat["x"]) <= 52 and -92 < y - feet <= 6


def pet_cat(x, y):
    """Pressing on the cat gets ready to stroke it or pick it up."""
    if not on_cat(x, y):
        return False
    cat["grab"] = (x, y)
    return True


def cat_mouse(x, y, dx):
    """Drag the cat away to carry it, or stroke left and right to pet it."""
    if cat["grab"] and cat["mode"] != "carried" and (abs(y - cat["grab"][1]) > 25 or abs(x - cat["grab"][0]) > 110):
        cat["mode"], cat["v"], cat["jump"], cat["hop"] = "carried", 0, 0, 0
        sfx("meow")
    if cat["mode"] == "carried":
        height = canvas.winfo_height()
        if x > cat["x"] + 1:
            cat["face"] = 1
        elif x < cat["x"] - 1:
            cat["face"] = -1
        cat["x"] = max(40, min(x, canvas.winfo_width() - 40))
        cat["alt"] = max(height - 4 - (y + 50), 0)
        return
    if cat["mode"] in ("fall", "climb", "down") or not on_cat(x, y) or abs(dx) < 2:
        return
    now, way = window.tk.call("clock", "milliseconds"), 1 if dx > 0 else -1
    if now - cat["stroked_at"] > 900:
        cat["strokes"] = 0
    if way != cat["stroke"]:                 # changed direction: one stroke
        cat["stroke"], cat["stroked_at"] = way, now
        cat["strokes"] += 1
    if cat["strokes"] >= 3:
        cat["mode"], cat["timer"], cat["v"], cat["strokes"] = "pet", 60, 0, 2
        heart = canvas.create_text(x, y - 20, text="♥", fill="#ff7fb0", tags="fx",
                                   font=("DejaVu Sans", 18, "bold"))
        sparks.append([heart, random.uniform(-1, 1), -3, 30])
        sfx("purr")


def cat_release():
    if cat["mode"] == "carried":
        cat["mode"], cat["fall"] = "fall", 0
    elif cat["grab"] and cat["mode"] not in ("pet", "climb", "down"):
        cat["jump"] = 18                     # a simple click
        done()
        sfx("meow")
    cat["grab"] = None


def fall_step(h):
    """Drop until the cat lands on the box or the ground."""
    cat["fall"] += 0.8
    floor = 0
    if box[0] <= cat["x"] <= box[2] and cat["alt"] >= top_of_box(h) - 2:
        floor = top_of_box(h)
    cat["alt"] = max(cat["alt"] - cat["fall"], floor)
    if cat["alt"] == floor:
        done()
        sfx("bounce")


# ====================== CAT UPGRADE ======================
# Paste this whole block into your script, directly ABOVE the line:
#     canvas.bind("<Configure>", layout)
from datetime import datetime
import time

_old_render, _old_draw, _old_step = render_cat, draw_cat, cat_step
_old_done, _old_choose, _old_layout = done, choose_action, layout
_old_mouse, _old_release, _old_hiss = cat_mouse, cat_release, hiss
cat.update(chase=0, toy=None, scared=0, force=None, lid=0, bob=0,
           level=0, laps=0, hide=False)
fancy_frames = {}
LEVELS = (0, 86, 176)            # heights of the three floors in the cat house
FUR = "#f59331"


def is_night():
    """Playful from 9 pm until 4 am, sleepy the rest of the day."""
    return not 4 <= datetime.now().hour < 21


REST_SECONDS = 120               # night rest between run-arounds
_old_collect = collect_snow
cat.update(next_run=0, running=False, deep=False, until=0)


def collect_snow(ball):
    """Only snowballs rolled by your cursor grow, not ones the cat hits."""
    if ball is held:
        ball["pawed"] = False
    if not ball.get("pawed"):
        _old_collect(ball)


def is_morning():
    """Calm, awake cat from 8 am until noon."""
    return 8 <= datetime.now().hour < 12


def is_bedtime():
    """Sound asleep from 4 am until 8 am."""
    return 4 <= datetime.now().hour < 8


def go_to_bed(w):
    cat["chase"], cat["running"], cat["force"] = 0, False, None
    if cat["alt"]:                                      # get off the box first
        cat["mode"] = "down"
        cat["goal"] = box[0] - 40 if cat["x"] < w / 2 else box[2] + 40
    else:
        cat["mode"], cat["goal"], cat["deep"] = "sleep", bed_x(), True
        cat["timer"] = 10 ** 9


def house_x():
    return 75


def bed_x():
    return canvas.winfo_width() - 92


# ---------- face: eyebrows, eyelids, head bop ----------
def render_cat(pose, frame, face):
    pose = cat["force"] or pose
    if pose == "walk":                  # legs follow the ground covered, not the clock
        frame = int(cat.get("stride", 0) * 16) % 16 + (16 if cat.get("running_gait") else 0)
    base = _old_render(pose, frame, face)
    shut = pose == "sleep" or (pose == "sit" and frame == 7)
    lid = 0 if shut else cat["lid"]
    bob = cat["bob"] if pose == "sit" else 0
    key = (pose, frame, face, lid, bob, cat.get("tail", 0))
    if key in fancy_frames:
        return fancy_frames[key]
    pic = base.copy()

    def rect(c0, y0, c1, y1, color):           # columns are cat pixels, rows are screen pixels
        if face < 0:
            c0, c1 = 55 - c1, 55 - c0
        pic.put(color, to=(c0 * 2, y0, c1 * 2 + 2, y1))

    angry = pose == "hiss"
    if pose in ("sit", "paw", "sleep"):
        ex, ey = (17, 36) if pose == "sleep" else (28, 23)
        eyes = [(ex - 5, ey, 1), (ex + 5, ey, -1)]      # x, y, direction toward the nose
    else:
        if pose == "climb":
            hx, hy = 29, 17
        elif pose == "swipe":
            hx, hy = 35 + (-1, -2, -3, 2, 4, 3, 1, 0)[frame], 25
        else:
            bounce = gait_bob(frame) if pose == "walk" else 0
            hx, hy = 39, int(30 - bounce - (4 if angry else 0) - 5 + (6 if angry else 0))
        eyes = [(hx + 4, hy - 1, 1)]
    for ex, ey, inward in eyes:
        if lid:                                         # eyelid with a dark lash line
            top = 2 * (ey - 2) - 2
            drop = lid if lid >= 10 else 0
            rect(ex - 2, top, ex + 2, top + drop, FUR)
            rect(ex - 2, top + drop, ex + 2, top + drop + 2, "#2a1420")
        for step in range(-2, 3):                       # thin line eyebrow
            tilt = step * inward if angry else 0
            y = 2 * (ey - 5) + tilt
            rect(ex + step, y, ex + step, y + 2, "#3b1c08")
    if bob:                                             # move just the head around
        dx, dy = bob
        moved = tk.PhotoImage(width=112, height=96)
        moved.tk.call(moved, "copy", pic, "-from", 0, 58, 112, 96, "-to", 0, 58)
        moved.tk.call(moved, "copy", pic, "-from", 92, 50, 112, 58, "-to", 92, 50)  # tail tip stays
        for top, bottom, right in ((0, 50, 112), (50, 62, 92)):    # skip the tail corner
            moved.tk.call(moved, "copy", pic, "-from", max(-dx, 0), top,
                          min(right, 112 - max(dx, 0)), bottom, "-to", max(dx, 0), top + dy)
        pic = moved
    fancy_frames[key] = pic
    return pic


head_art = []


def sleepy_head():
    """Front view of the cat's sleeping head, small enough for the tunnel hole."""
    if head_art:
        return head_art[0]
    dots = {}

    def oval(cx, cy, rx, ry, color):
        for y in range(24):
            for x in range(24):
                if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1:
                    dots[x, y] = color

    for side in (-1, 1):                                # ears
        for i in range(7):
            for x in range(-(i // 2) - 1, i // 2 + 2):
                dots[12 + side * 6 + x, 5 + i] = "#ff8fae" if abs(x) < i // 3 else FUR
    oval(12, 15, 9, 7.5, FUR)
    oval(12, 18, 5.5, 3.8, "#fff3e2")                   # muzzle
    for side in (-1, 1):
        for x in (2, 3, 4):
            dots[12 + side * x, 14 + (x == 3)] = "#2a1420"      # closed eyes
            dots[12 + side * x, 12] = "#3b1c08"                 # thin eyebrows
        for x in (6, 7, 8, 9):
            dots[12 + side * x, 17] = "#ffffff"                 # whiskers
    oval(12, 17, 1.2, 0.8, "#ff8fae")                   # nose
    dots[11, 19] = dots[12, 18] = dots[13, 19] = "#2a1420"
    for row in range(2, 9):                             # santa hat
        for x in range(12 - (row - 2) // 2, 13 + (row - 2)):
            dots[x, row] = "#d92b3f"
    for x in range(8, 19):
        dots[x, 9] = "#ffffff"
    oval(19, 6, 1.8, 1.8, "#ffffff")
    picture = tk.PhotoImage(width=24, height=24)
    for x, y in dots:
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if (x + dx, y + dy) not in dots and 0 <= x + dx < 24 and 0 <= y + dy < 24:
                picture.put(OUTLINE, to=(x + dx, y + dy))
    for (x, y), color in dots.items():
        picture.put(color, to=(x, y))
    head_art.append(picture.zoom(2))
    return head_art[0]


def draw_cat(h, tick):
    mode = cat["mode"]
    blink = tick % 100 < 5
    cat["lid"] = 10 if blink and mode != "hiss" else 1   # 1 = open, lid line showing
    cat["bob"] = 0
    if mode == "bop":                                   # (sideways, down) around a circle
        turn = (tick // 5 % 8) * math.pi / 4
        cat["bob"] = (2 * round(2 * math.cos(turn)), 4 + 2 * round(2 * math.sin(turn)))
    moved = abs(cat["x"] - cat.get("last_x", cat["x"]))
    cat["last_x"] = cat["x"]
    # one full step cycle covers 24 pixels walking, 70 running (matches the paws)
    cat["running_gait"] = moved > 4
    cat["stride"] = cat.get("stride", 0) + moved / (70 if moved > 4 else 24)
    fast = mode in ("run", "flee")
    cat["tail"] = 2 if mode == "bop" else tick // 10 % 8     # tail holds still while bopping
    if mode == "bop":
        cat["mode"] = "sit"                             # keep the body still
    _old_draw(h, tick * 2 if fast else tick)
    cat["mode"] = mode
    if mode == "sleep" and not cat["alt"] and abs(cat["x"] - bed_x()) < 6:
        canvas.delete("cat")                            # body is inside the tunnel
        peek_y = h - 22 + (2 if tick % 80 < 40 else 0)  # slow breathing
        canvas.create_image(cat["x"], peek_y, image=sleepy_head(), tags=("cat", "peek"))
        canvas.create_text(cat["x"] + 32, peek_y - 40 - tick % 40 / 2, text="z Z",
                           fill="white", font=("DejaVu Sans", 11, "bold"), tags=("cat", "peek"))
    x, y = cat["x"], h - 4 - cat["alt"] - cat["hop"]
    if mode == "bop":
        canvas.create_text(x + 48, y - 70 - tick % 20, text="♪" if tick % 40 < 20 else "♫",
                           fill="#ffd6f5", font=("DejaVu Sans", 16, "bold"), tags="cat")
    if cat["force"] == "sleep":
        canvas.create_text(x + 30, y - 50 - tick % 40 / 2, text="z Z", fill="white",
                           font=("DejaVu Sans", 11, "bold"), tags="cat")
    if mode == "hiss":                                  # puffed-up fur spikes
        face = cat["face"]

        def spot(c, r):
            return x - 56 + 2 * (c if face > 0 else 55 - c), y - 92 + 2 * r

        for c, r, dc, dr in ((17, 18, -4, -4), (20, 15, -2, -5), (24, 13, -1, -5),
                             (28, 13, 0, -5), (32, 15, 1, -5), (5, 7, -4, -3),
                             (4, 13, -5, 0), (8, 5, 1, -5), (7, 20, -5, 1)):
            canvas.create_polygon(*spot(c - 2, r + 1), *spot(c + dc, r + dr),
                                  *spot(c + 2, r), fill=FUR, outline="black",
                                  width=2, tags="cat")


# ---------- furniture ----------
def fluff(x1, x2, y, color, tag):
    for x in range(int(x1), int(x2) + 1, 10):
        canvas.create_oval(x - 8, y - 6, x + 8, y + 7, fill=color, outline="", tags=tag)


house_art = []


def render_house():
    """Shaded cat tree: box den, rope posts and two thick fluffy platforms."""
    if house_art:
        return house_art[0]
    wide, tall, mid, ground = 150, 204, 72, 198
    pic, noise = tk.PhotoImage(width=wide, height=tall), random.Random(7)

    def dot(x, y, color, shade=1.0, grain=0):
        k = shade * (1 + noise.uniform(-grain, grain))
        if 0 <= x < wide and 0 <= y < tall:
            pic.put("#%02x%02x%02x" % tuple(int(max(0, min(c * k, 255))) for c in color),
                    to=(x, y))

    def post(cx, top, bottom):
        for y in range(top, bottom):
            for dx in range(-8, 9):
                a = math.asin(dx / 8.5)                     # round like a cylinder
                light = 0.45 + 0.7 * max(math.cos(a + 0.6), 0)
                groove = 0.72 if (y + dx // 3) % 5 == 0 else 1
                dot(cx + dx, y, (214, 175, 128), light * groove, 0.08)

    def disc(cy, rx, ry, thick):
        for x in range(-rx - 2, rx + 3):
            edge = math.sqrt(max(1 - (x / (rx + 2)) ** 2, 0))
            tuft = noise.randint(0, 2)
            top = int(cy - ry * edge) - tuft
            front = int(cy + ry * edge)
            for y in range(top, front + thick + tuft):
                if y <= front:                              # top surface
                    r = math.hypot(x / rx, (y - cy) / ry)
                    shade = 1.08 - 0.2 * r - 0.08 * x / rx
                    color = (226, 214, 252) if r < 0.75 else (240, 232, 255)
                else:                                       # thick front edge
                    shade = (0.82 - 0.22 * (y - front) / thick) * (1 - 0.25 * (x / rx) ** 2)
                    color = (205, 188, 245)
                dot(mid + x, y, color, shade, 0.07)

    def den():
        left, right, top, deep = mid - 56, mid + 50, ground - 62, 14
        for d in range(deep):                               # right side and roof
            for y in range(top - d, ground - d):
                dot(right + d, y, (150, 122, 214), 0.72 - 0.006 * d, 0.06)
            for x in range(left + d, right + d):
                dot(x, top - d, (188, 164, 240), 1.12 - 0.008 * d, 0.06)
        for y in range(top, ground):                        # front wall
            for x in range(left, right):
                shade = 1.05 - 0.22 * (y - top) / 62 - 0.12 * (x - left) / 106
                if x in (left, right - 1) or y in (top, ground - 1):
                    shade *= 0.55
                door = math.hypot((x - mid + 3) / 33, (y - ground + 27) / 26)
                if door <= 1:                               # dark hollow inside
                    dot(x, y, (58, 40, 100), 0.35 + 0.7 * door ** 3 + 0.2 * (y - top) / 62)
                elif door <= 1.18:                          # padded rim
                    dot(x, y, (238, 230, 255), 1.05 - 0.3 * (y - top) / 62, 0.06)
                else:
                    dot(x, y, (172, 146, 232), shade, 0.06)

    post(mid - 42, ground - LEVELS[2], ground - 62)         # back to front
    post(mid + 42, ground - LEVELS[2], ground - 62)
    den()
    disc(ground - LEVELS[1], 56, 10, 11)
    post(mid - 42, ground - LEVELS[2] + 10, ground - LEVELS[1] - 5)
    post(mid + 42, ground - LEVELS[2] + 10, ground - LEVELS[1] - 5)
    disc(ground - LEVELS[2], 58, 10, 11)
    house_art.append(pic)
    return pic


def draw_home(w, h):
    floor, x = h - 4, house_x()
    for grow, pattern in ((8, "gray25"), (0, "gray50")):    # floor shadow
        canvas.create_oval(x - 62 - grow, floor - 12 - grow / 2, x + 72 + grow, floor + 6,
                           fill="#120a2c", outline="", stipple=pattern, tags="home")
    canvas.create_image(x - 72, floor - 198, image=render_house(), anchor="nw", tags="home")
    draw_tunnel_bed(bed_x(), floor)


bed_art = []


def render_tunnel():
    """Shade a 3D ring of fabric pixel by pixel. Returns (back half, front half)."""
    if bed_art:
        return bed_art
    wide, tall, big, small = 176, 110, 58, 26
    se, ce = math.sin(math.radians(31)), math.cos(math.radians(31))   # view angle
    lx, ly, lz = -0.45, 0.78, 0.43                                    # light
    buf = {}
    for i in range(1000):
        u = 2 * math.pi * i / 1000
        cu, su = math.cos(u), math.sin(u)
        gather = abs(math.sin(u * 5))
        r = small * (0.9 + 0.12 * gather ** 0.5)          # puffy sections
        for j in range(260):
            v = 2 * math.pi * j / 260
            cv, sv = math.cos(v), math.sin(v)
            x, y, z = (big + r * cv) * cu, r * sv * 0.9, (big + r * cv) * su
            sx, sy = int(wide / 2 + x), int(tall / 2 + z * se - y * ce)
            depth = z * ce + y * se
            if not (0 <= sx < wide and 0 <= sy < tall) or depth <= buf.get((sx, sy), (-999,))[0]:
                continue
            light = max(cv * cu * lx + sv * ly + cv * su * lz, 0)
            color = (112, 114, 120)
            a, b = (u * 14 / math.pi) % 1, (v * 4 / math.pi) % 1
            if a < 0.07 or 0.17 < a < 0.21 or b < 0.07 or 0.17 < b < 0.21:
                color = (222, 224, 228)                   # plaid
            shade = (0.34 + 0.86 * light) * (0.72 + 0.28 * min(gather * 3, 1))
            shine = 55 * light ** 12
            if min(abs(u - 3.87), abs(u - 5.55)) < 0.05:   # metal rings
                color, shade, shine = (190, 195, 205), 0.45 + 0.7 * light, 120 * light ** 6
            door = math.hypot(x, (math.atan2(sv, cv) - 0.45) * small) if su > 0 and cv > 0 else 99
            if door < 28:                                 # entrance
                if door > 24:
                    color, shade = (205, 207, 212), 0.55 + 0.55 * light
                else:
                    color, shade, shine = (70, 71, 78), 0.3 + 0.025 * door, 0
            buf[sx, sy] = (depth, su > 0, "#%02x%02x%02x" % tuple(
                int(min(c * shade + shine, 255)) for c in color))
    back, front = (tk.PhotoImage(width=wide, height=tall) for _ in range(2))
    for (sx, sy), (_, near, color) in buf.items():
        if any((sx + dx, sy + dy) not in buf for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            color = "#323338"                             # outline
        (front if near else back).put(color, to=(sx, sy))
    bed_art.extend((back, front))
    return bed_art


def draw_tunnel_bed(x, floor):
    back, front = render_tunnel()
    for grow, pattern in ((8, "gray25"), (0, "gray50")):    # soft floor shadow
        canvas.create_oval(x - 80 - grow, floor - 30 - grow / 2, x + 84 + grow, floor + 8,
                           fill="#120a2c", outline="", stipple=pattern, tags="home")
    canvas.create_image(x, floor + 4, image=back, anchor="s", tags="home")
    canvas.create_image(x, floor + 4, image=front, anchor="s", tags="bedfront")


def layout(event):
    _old_layout(event)
    draw_home(event.width, event.height)


# ---------- behavior ----------
def start_run(laps):
    w = canvas.winfo_width()
    cat["mode"], cat["laps"] = "run", laps
    cat["goal"] = 60 if cat["x"] > w / 2 else w - 60


def start_vibe():
    """With music: bop or play in the snow. Without music: always play."""
    cat["v"] = 0
    if music_on.get() and random.random() < 0.5:    # half bopping, half playing
        cat["mode"], cat["timer"] = "bop", random.randint(150, 300)
    else:
        start_snow_game(random.randint(2, 5))


def start_house():
    cat["mode"], cat["level"] = "house", random.choice(LEVELS)
    cat["goal"], cat["timer"], cat["until"] = house_x(), random.randint(200, 900), 0


def choose_action(w):
    cat["force"] = None
    if time.time() < cat["scared"]:                     # still nervous: keep away
        cat["mode"], cat["timer"] = "sit", 60
        return
    if is_bedtime():
        return go_to_bed(w)
    if is_night():
        return night_action(w)
    roll = random.random()
    if not cat["alt"]:
        if roll < 0.18:
            return start_vibe()
        nap = 0.06 if is_morning() else 0.18            # a few more naps later on
        pick = random.random()
        if pick < nap:
            cat["mode"], cat["goal"] = "sleep", bed_x()
            cat["timer"] = random.randint(350, 700)
        elif pick < nap + 0.08:
            start_house()
        elif pick < nap + 0.36:
            cat["mode"], cat["goal"] = "walk", random.uniform(60, w - 60)
        elif pick < nap + 0.48:
            cat["mode"], cat["timer"] = "sit", random.randint(50, 130)
        elif pick < nap + 0.60:
            start_snow_game(random.randint(2, 4))
        else:
            _old_choose(w)
            if cat["mode"] == "sleep":
                cat["mode"], cat["goal"] = "walk", random.uniform(60, w - 60)
        return
    _old_choose(w)
    if cat["mode"] == "sleep" and not cat["alt"]:
        cat["goal"] = bed_x()


def night_action(w):
    """Run around, rest 2 minutes, repeat until 4 am."""
    now = time.time()
    if cat["alt"]:                                      # come off the box first
        cat["mode"] = "down"
        cat["goal"] = box[0] - 40 if cat["x"] < w / 2 else box[2] + 40
    elif now >= cat["next_run"]:
        cat["running"] = True
        start_run(2)
    else:                                               # excited between run-arounds
        pick = random.random()
        if pick < 0.55:
            start_snow_game(random.randint(4, 9))
        elif pick < 0.67:
            start_vibe()
        elif pick < 0.80:
            cat["mode"], cat["goal"] = "walk", random.uniform(60, w - 60)
        else:                                           # short breather in the cat house
            start_house()
            cat["until"] = min(cat["next_run"], now + 25)


def start_snow_game(hits):
    """Make a snowball (or find one on the ground), then bat it around."""
    floor = canvas.winfo_height() - 12
    ready_balls = [b for b in balls if b is not held and b["y"] + b["r"] > floor]
    cat["chase"], cat["v"], cat["chase_ticks"] = hits, 0, 0
    if ready_balls and (len(balls) >= 6 or random.random() < 0.4):
        cat["toy"] = random.choice(ready_balls)
        cat["mode"], cat["target"] = "play", cat["toy"]
    else:
        cat["toy"] = None
        cat["mode"], cat["timer"] = "make", 50


def chase_ball(w, h):
    """Run to wherever the snowball went, then swipe once it settles."""
    ball = cat["target"]
    cat["chase_ticks"] = cat.get("chase_ticks", 0) + 1
    up_high = ball in balls and ball["y"] + ball["r"] < h - 60 and abs(ball["vy"]) < 1
    if ball not in balls or ball is held or up_high or cat["chase_ticks"] > 330:
        cat["chase"] = 0                                # lost it, do something else
        done()
        return
    side = 1 if ball["x"] >= cat["x"] else -1
    reach = ball["r"] + 40
    if not 40 <= ball["x"] - side * reach <= w - 40:
        side = -side                                    # ball is by a wall
    stand = ball["x"] - side * reach
    gap = stand - cat["x"]
    wanted = max(-7, min(gap * 0.18, 7))
    cat["v"] += max(-0.7, min(wanted - cat["v"], 0.7))
    cat["x"] += cat["v"]
    if abs(cat["v"]) > 0.05:
        cat["face"] = 1 if cat["v"] > 0 else -1
    settled = ball["y"] + ball["r"] > h - 30 and abs(ball["vx"]) < 3
    if abs(gap) < 14 and settled:
        cat["mode"], cat["timer"], cat["v"], cat["face"] = "swipe", 0, 0, side
        cat["chase_ticks"] = 0


def done():
    if cat["running"]:
        cat["running"], cat["next_run"] = False, time.time() + REST_SECONDS
    _old_done()
    cat["force"] = None
    if is_night():
        cat["timer"] = random.randint(10, 40)
    if cat["chase"] > 0 and balls and not cat["alt"]:
        cat["chase"] -= 1
        if cat["toy"] not in balls:
            cat["toy"] = balls[-1]
        cat["mode"], cat["target"] = "play", cat["toy"]
    else:
        cat["toy"] = None


def hiss():
    if cat["mode"] == "house":
        cat["alt"] = 0
    cat["chase"], cat["force"], cat["hide"] = 0, None, False
    _old_hiss()
    cat["timer"] = 70


def flee():
    w = canvas.winfo_width()
    middle = (box[0] + box[2]) / 2
    left = cat["x"] < middle if abs(cat["x"] - middle) > 60 else random.random() < 0.5
    cat["mode"], cat["goal"] = "flee", house_x() if left else w - 45
    cat["scared"] = time.time() + 20
    cat["until"] = 0
    cat["hide"] = left and random.random() < 0.7        # sometimes hides in the house
    sfx("meow")


def cat_step(w, h, tick):
    busy = cat["mode"] in ("sleep", "down", "carried", "fall", "pet", "hiss", "flee")
    if is_bedtime() and not busy and time.time() >= cat["scared"]:
        go_to_bed(w)                                    # exactly 4 am
    if not is_night() and not is_bedtime():
        cat["next_run"] = 0
        if cat["deep"]:
            cat["deep"] = False
            done()                                      # good morning
    if cat["mode"] != "sleep":
        cat["deep"] = False
    if cat["mode"] == "swipe" and cat["timer"] >= 9 and cat["target"] in balls:
        cat["target"]["pawed"] = True
    mode = cat["mode"]
    asleep_away = mode == "sleep" and abs(cat["x"] - cat["goal"]) >= 6
    new_modes = ("run", "flee", "bop", "house", "play")
    if cat["x"] is None or not (mode in new_modes or asleep_away
                                or (mode == "hiss" and cat["timer"] <= 1)):
        _old_step(w, h, tick)
    else:
        cat["x"] = max(40, min(cat["x"], w - 40))
        cat["jump"] = max(cat["jump"] - 2, 0)
        cat["hop"] += (cat["jump"] - cat["hop"]) * 0.25
        if mode == "hiss":
            flee()
        elif asleep_away:
            walk_to(cat["goal"])
        elif mode in ("run", "flee"):
            cat["alt"] = max(cat["alt"] - 9, 0)         # leap off the results box
            gap = cat["goal"] - cat["x"]
            cat["v"] = math.copysign(min(9 if mode == "flee" else 7, abs(gap)), gap)
            cat["x"] += cat["v"]
            if gap:
                cat["face"] = 1 if gap > 0 else -1
            if mode == "run" and random.random() < 0.007:
                cat["jump"] = 28                        # zoomie hop
            if abs(gap) < 8:
                cat["v"] = 0
                if mode == "run" and cat["laps"] > 0:
                    start_run(cat["laps"] - 1)
                elif mode == "flee" and cat["hide"]:
                    cat["mode"], cat["level"], cat["timer"] = "house", 0, 500
                    cat["goal"] = house_x()
                else:
                    done()
                    if mode == "flee":                  # glares back at the box
                        cat["face"], cat["timer"] = (1 if cat["x"] < w / 2 else -1), 200
        elif mode == "play":
            cat["alt"] = 0
            chase_ball(w, h)
        elif mode == "bop":
            cat["timer"] -= 1
            if cat["timer"] <= 0 or not music_on.get():
                done()
        else:                                           # in the cat house
            cat["force"] = None
            at_door = abs(cat["x"] - house_x()) < 6
            if not at_door and cat["alt"]:
                cat["alt"] = max(cat["alt"] - 8, 0)
            elif not at_door:
                walk_to(house_x())
            elif cat["timer"] > 0 and cat["alt"] != cat["level"]:
                cat["v"] = 0
                cat["alt"] += max(-6, min(cat["level"] - cat["alt"], 4))
            elif cat["timer"] > 0:
                cat["v"] = 0
                cat["timer"] -= 1
                scared = time.time() < cat["scared"]
                cat["force"] = "sit" if is_night() or is_morning() or scared else "sleep"
                if cat["until"] and time.time() >= cat["until"]:
                    cat["timer"] = 0                    # rest is over
            elif cat["alt"]:
                cat["alt"] = max(cat["alt"] - 8, 0)
            else:
                done()
        draw_cat(h, tick)
        canvas.tag_raise("cat")
    canvas.tag_raise("bedfront")
    canvas.tag_raise("peek")                            # head pokes out of the hole


def cat_mouse(x, y, dx):
    grab = cat["grab"]
    dragged = grab and (abs(y - grab[1]) > 25 or abs(x - grab[0]) > 110)
    if cat["mode"] in ("house", "flee") and not dragged:
        return                                          # not in the mood for petting
    if dragged:
        cat["force"], cat["chase"] = None, 0
    _old_mouse(x, y, dx)


def cat_release():
    if cat["grab"] and cat["mode"] in ("house", "flee"):
        cat["grab"] = None
        sfx("meow")
        return
    _old_release()

# ---------- music volume slider ----------
_layout_before_volume = layout
track = {"path": None, "started": 0, "offset": 0}


def start_player(path, offset=0):
    global player
    track["path"], track["started"] = path, time.time() - offset
    player = subprocess.Popen(["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet",
                               "-ss", str(round(offset, 1)), "-volume", str(VOLUME), str(path)])


def pause_music():
    global player, paused
    if paused:
        paused = False
        start_player(track["path"], track["offset"])
    elif player and player.poll() is None:
        track["offset"] = time.time() - track["started"]
        player.kill()
        player, paused = None, True


def set_volume(event=None):
    """Restart the song at the same spot with the new loudness."""
    global VOLUME
    if volume_slider.get() == VOLUME:
        return
    VOLUME = volume_slider.get()
    if player and player.poll() is None:
        offset = time.time() - track["started"]
        player.kill()
        start_player(track["path"], offset)


volume_slider = tk.Scale(window, from_=0, to=100, orient="horizontal", length=104,
                         label="Volume", bg="#8b6cf0", fg="white", troughcolor="#2a1d57",
                         highlightthickness=0, bd=0)
volume_slider.set(VOLUME)
volume_slider.bind("<ButtonRelease-1>", set_volume)
volume_slider.bind("<KeyRelease>", set_volume)


def layout(event):
    _layout_before_volume(event)
    canvas.create_window(event.width - 16, 100, anchor="ne", window=volume_slider)


# ---------- snowballs pop after 2 minutes ----------
SNOWBALL_SECONDS = 120
_old_add_ball = add_ball


def add_ball(x, y, r, vx=0, vy=0):
    ball = _old_add_ball(x, y, r, vx, vy)
    ball["born"] = time.time()
    return ball


def expire_balls():
    """Pop old snowballs exactly like a double-click does."""
    global held
    for ball in [b for b in balls if time.time() - b["born"] >= SNOWBALL_SECONDS]:
        balls.remove(ball)
        balls.append(ball)          # on top, so the pop hits this one
        keep = held
        explode(type("Click", (), {"x": ball["x"], "y": ball["y"]}))
        if keep is not ball:
            held = keep             # don't drop a different ball you're holding
    window.after(500, expire_balls)


window.after(500, expire_balls)


# ==================== END CAT UPGRADE ====================

canvas.bind("<Configure>", layout)
canvas.bind("<ButtonPress-1>", press)
canvas.bind("<Motion>", move)
canvas.bind("<B1-Motion>", move)
canvas.bind("<ButtonRelease-1>", release)
canvas.bind("<Double-Button-1>", explode)
canvas.bind("<Button-3>", split)
for name in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
    canvas.bind(name, wheel)
canvas.tag_bind("button", "<ButtonRelease-1>", lambda e: None if held or cat["grab"] else scan())
canvas.tag_bind("music", "<ButtonRelease-1>", lambda e: None if held or cat["grab"] else open_menu(e))
canvas.tag_bind("notice", "<ButtonRelease-1>", hide_notice)
window.after(100, animate)
window.after(random.randint(*MEOW_GAP) * 1000, random_meow)
window.after(300, play_music)
atexit.register(stop_music)
window.mainloop()

"""Run with: python repobender.py"""

import bisect
import math
import queue
import re
import sys
import textwrap
import threading
import tkinter as tk
from collections import defaultdict
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from xml.sax.saxutils import escape

from repository import Snapshot, lane_layout, scan, short_ref

try:
    from PIL import Image, ImageDraw, ImageTk
except ImportError:
    Image = ImageDraw = ImageTk = None


INK = "#182530"
MUTED = "#4b6071"
BLUE = "#117faa"
GREEN = "#078828"
RED = "#d52230"
CYAN = "#a0f6f5"
CARD_W, CARD_H = 218, 84
FIRST_X, FIRST_Y = 204, 134
LANE, ROW = 354, 141
IMAGES = Path(__file__).resolve().parent / "Images"


def ellipsis(value, length):
    return value if len(value) <= length else value[:length - 3] + "..."


def alignment(snapshot):
    branch = short_ref(snapshot.branch) if snapshot.branch else "detached HEAD"
    if not snapshot.head:
        return f"{branch}: no commits checked out"
    if snapshot.ahead is not None:
        state = f"{snapshot.ahead} ahead / {snapshot.behind} behind {short_ref(snapshot.upstream)}"
    elif snapshot.upstream:
        state = f"upstream {short_ref(snapshot.upstream)} is unavailable"
    else:
        state = "no upstream configured" if snapshot.branch else "no upstream for detached HEAD"
    return f"{branch}  |  {state}  |  {len(snapshot.commits):,} commits"


def draw_graph(surface, snapshot, layout):
    commits, lanes = snapshot.commits, layout.lanes
    positions = {commit.sha: (FIRST_X + lanes[commit.sha] * LANE,
                              FIRST_Y + (len(commits) - i - 1) * ROW)
                 for i, commit in enumerate(commits)}
    width = max(940, FIRST_X + max(lanes.values(), default=0) * LANE + 325)
    height = max(440, FIRST_Y + (len(commits) - 1) * ROW + CARD_H // 2 + 46)
    surface.text(26, 16, ellipsis(snapshot.name, 70), 23, INK, "bold")
    surface.text(26, 51, ellipsis(alignment(snapshot), 110), 13, MUTED)
    if not commits:
        surface.text(26, 110, "This repository has no commits to display.", 16, MUTED)
        return width, height

    trunk = short_ref(snapshot.trunk) if snapshot.trunk else "First-parent history"
    surface.text(94, 78, "TRUNK  /  " + ellipsis(trunk, 36), 12, GREEN, "bold")
    surface.connector([(45, 239), (45, 109)], BLUE)
    surface.text(22, 250, "TIME", 12, BLUE, "bold")

    # Index vertical spans per lane so a horizontal run can detect crossed connectors.
    spans = defaultdict(list)
    edges = []
    for commit in commits:
        x, y = positions[commit.sha]
        parents = [parent for parent in commit.parents if parent in positions]
        for i, parent in enumerate(parents):
            px, py = positions[parent]
            start, end = py - CARD_H // 2, y + CARD_H // 2
            if px == x:
                spans[x].append((end, start))
                edges.append(([(x, start), (x, end)], False, None))
                continue
            fork = i == 0 and parent == commit.parents[0]
            label = layout.forks.get(commit.sha) if fork else None
            if fork:
                turn = start - 27
            else:
                turn = end + 13 + (i - 1) % 4 * 7
            spans[px].append((turn, start))
            spans[x].append((end, turn))
            edges.append(([(px, start), (px, turn), (x, turn), (x, end)], True, label))

    for x, intervals in spans.items():
        top, bottom = [], []
        for lo, hi in sorted(intervals):
            top.append(lo)
            bottom.append(max(hi, bottom[-1] if bottom else hi))
        spans[x] = (top, bottom)

    for points, bent, label in edges:
        dashed = False
        if bent:
            left, right = sorted((points[0][0], points[-1][0]))
            turn = points[1][1]
            for x in range(left + LANE, right, LANE):
                if x in spans:
                    starts, ends = spans[x]
                    index = bisect.bisect_left(starts, turn) - 1
                    if index >= 0 and ends[index] > turn:
                        dashed = True
                        break
        surface.connector(points, INK, dashed)
        if label:
            surface.text(left + 14, turn - 20, ellipsis(label, 36), 12, INK, "bold")

    ref_labels = defaultdict(list)
    for name, sha in sorted(snapshot.refs.items()):
        ref_labels[sha].append(short_ref(name))
    pending = set(snapshot.pending)
    trunk_sha = snapshot.refs.get(snapshot.trunk)
    for commit in commits:
        x, y = positions[commit.sha]
        local, master = commit.sha == snapshot.head, commit.sha == trunk_sha
        border = RED if local else GREEN if master else INK
        left, top = x - CARD_W // 2, y - CARD_H // 2
        tag = ("commit", "sha-" + commit.sha)
        surface.card(left, top, border, 4 if local or master else 2, commit.sha in pending, tag)
        if master and local:
            surface.outline(left - 5, top - 5, CARD_W + 10, CARD_H + 10, GREEN, 2, False, tag)
        subject = textwrap.wrap(commit.subject or "(no commit message)", width=26)
        if len(subject) > 2:
            subject[1] = ellipsis(" ".join(subject[1:]), 26)
        for i, line in enumerate(subject[:2]):
            surface.text(left + 10, top + 5 + i * 17, line, 13, INK, "mono", tag)
        surface.text(left + 10, top + 46, ellipsis(commit.author, 17), 12, INK, "bold", tag)
        surface.text(left + 137, top + 46, commit.date, 12, INK, tags=tag)
        surface.text(left + 10, top + 64, "SHA  " + commit.sha[:10], 12, MUTED, "mono", tag)
        badges = []
        if local:
            badges.append(("LOCAL HEAD", RED))
        if master:
            badges.append(("TRUNK TIP", GREEN))
        if badges:
            for i, (label, color) in enumerate(badges):
                surface.text(x + CARD_W // 2 + 12, top + 4 + 16 * i, label, 11, color, "bold", tag)
        if refs := ref_labels[commit.sha]:
            label = ellipsis(refs[0], 25) + (f" +{len(refs) - 1}" if len(refs) > 1 else "")
            surface.text(x + CARD_W // 2 + 12, top + 6 + 16 * len(badges), label, 12, MUTED, tags=tag)
    return width, height


def rounded_polyline(points, radius=10):
    out = [points[0]]
    for a, b, c in zip(points, points[1:], points[2:]):
        def step(toward):
            dx, dy = toward[0] - b[0], toward[1] - b[1]
            scale = min(0.5, radius / (math.hypot(dx, dy) or 1))
            return b[0] + dx * scale, b[1] + dy * scale

        p, q = step(a), step(c)
        for i in range(5):
            t = i / 4
            out.append(tuple((1 - t)**2 * p[j] + 2 * t * (1 - t) * b[j] + t**2 * q[j] for j in range(2)))
    return [*out, points[-1]]


class Surface:
    def __init__(self, canvas=None, scale=1.0):
        self.canvas = canvas
        self.scale = scale
        self.svg = []
        if canvas is not None:
            canvas.card_images = {}

    def points(self, points):
        return [(x * self.scale, y * self.scale) for x, y in points]

    def dash(self, lengths):
        return tuple(max(1, round(length * self.scale)) for length in lengths)

    def text(self, x, y, value, size, color, style="normal", tags=()):
        value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "\ufffd", value)
        if self.canvas is not None:
            family = "Consolas" if style == "mono" else "Segoe UI"
            font_style = "italic" if style == "mono" else style
            self.canvas.create_text(x * self.scale, y * self.scale, anchor="nw", text=value, fill=color,
                                    font=(family, -max(1, round(size * self.scale)), font_style), tags=tags)
        else:
            family = "Consolas, monospace" if style == "mono" else "Segoe UI, sans-serif"
            self.svg.append(f'<text x="{x}" y="{y + size}" fill="{color}" font-family="{family}" '
                            f'font-size="{size}" font-weight="{"bold" if style == "bold" else "normal"}" '
                            f'font-style="{"italic" if style == "mono" else "normal"}">{escape(value)}</text>')

    def connector(self, points, color, dashed=False):
        points = rounded_polyline(points)
        arrow_x, arrow_y = points[-1]
        points[-1] = (arrow_x, arrow_y + 7)
        arrow = [(arrow_x, arrow_y), (arrow_x - 6, arrow_y + 11),
                 (arrow_x, arrow_y + 8), (arrow_x + 6, arrow_y + 11)]
        if self.canvas is not None:
            self.canvas.create_line(*self.points(points), fill=color, width=2.4 * self.scale,
                                    dash=self.dash((4, 4)) if dashed else ())
            self.canvas.create_polygon(*self.points(arrow), fill=color)
        else:
            points_attr = " ".join(f"{x:g},{y:g}" for x, y in points)
            arrow_attr = " ".join(f"{x:g},{y:g}" for x, y in arrow)
            dash = ' stroke-dasharray="4 4"' if dashed else ""
            self.svg.append(f'<polyline points="{points_attr}" fill="none" stroke="{color}" '
                            f'stroke-width="2.4"{dash}/><polygon points="{arrow_attr}" fill="{color}"/>')

    def outline(self, x, y, w, h, color, weight, dashed, tags, fill=""):
        if self.canvas is not None:
            r = 12
            points = self.points(rounded_polyline([(x + w // 2, y), (x + w, y), (x + w, y + h),
                                                   (x, y + h), (x, y), (x + w // 2, y)], r))
            if fill:
                self.canvas.create_polygon(*points, fill=fill, tags=tags)
            if color:
                self.canvas.create_line(*points, fill=color, width=weight * self.scale,
                                        dash=self.dash((4, 3)) if dashed else (), tags=tags)
        else:
            dash = ' stroke-dasharray="4 3"' if dashed else ""
            self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" '
                            f'fill="{fill or "none"}" stroke="{color or "none"}" stroke-width="{weight}"{dash}/>')

    def card(self, x, y, color, weight, dashed, tags):
        if self.canvas is not None and Image is not None:
            self.smooth_card(x, y, color, weight, dashed, tags)
            return
        self.outline(x, y, CARD_W, CARD_H, "", 0, False, tags, "#ffffff")
        self.outline(x + 1, y + 1, CARD_W - 2, 44, "", 0, False, tags, CYAN)
        if self.canvas is not None:
            self.canvas.create_rectangle(*self.points([(x + 1, y + 22), (x + CARD_W - 1, y + 43)]),
                                         fill=CYAN, outline="", tags=tags)
        else:
            self.svg.append(f'<rect x="{x + 1}" y="{y + 22}" width="{CARD_W - 2}" height="21" fill="{CYAN}"/>')
        self.outline(x, y, CARD_W, CARD_H, color, weight, dashed, tags)

    def smooth_card(self, x, y, color, weight, dashed, tags):
        # Cache by style: every card at this zoom reuses one supersampled image.
        cache = self.canvas.card_images
        key = (color, weight, dashed)
        margin = 4
        if key not in cache:
            sample = 4
            width = math.ceil((CARD_W + 2 * margin) * self.scale)
            height = math.ceil((CARD_H + 2 * margin) * self.scale)
            image = Image.new("RGBA", (width * sample, height * sample))
            draw = ImageDraw.Draw(image)
            factor = self.scale * sample

            def point(a, b):
                return (round((a + margin) * factor), round((b + margin) * factor))

            bounds = (point(0, 0), point(CARD_W, CARD_H))
            radius = round(12 * factor)
            draw.rounded_rectangle(bounds, radius, fill=CYAN)
            draw.rounded_rectangle((point(0, 26), bounds[1]), radius, fill="white")
            draw.rectangle((point(0, 26), point(CARD_W, 43)), fill=CYAN)
            if dashed:
                path = rounded_polyline([(0, CARD_H // 2), (0, 0), (CARD_W, 0),
                                         (CARD_W, CARD_H), (0, CARD_H), (0, CARD_H // 2)], 12)
                phase, drawing = 4.0, True
                for (ax, ay), (bx, by) in zip(path, path[1:]):
                    length = math.hypot(bx - ax, by - ay)
                    start = 0.0
                    while start < length:
                        end = min(length, start + phase)
                        if drawing:
                            points = [point(ax + (bx - ax) * t / length, ay + (by - ay) * t / length)
                                      for t in (start, end)]
                            draw.line(points, fill=color, width=max(1, round(weight * factor)))
                        phase -= end - start
                        start = end
                        if phase < 1e-8:
                            drawing = not drawing
                            phase = 4.0 if drawing else 3.0
            else:
                draw.rounded_rectangle(bounds, radius, outline=color, width=max(1, round(weight * factor)))
            cache[key] = ImageTk.PhotoImage(image.resize((width, height), Image.Resampling.LANCZOS),
                                            master=self.canvas)
        self.canvas.create_image((x - margin) * self.scale, (y - margin) * self.scale,
                                 anchor="nw", image=cache[key], tags=tags)


def export_svg(path, snapshot, layout):
    surface = Surface()
    width, height = draw_graph(surface, snapshot, layout)
    surface.text(26, height - 27, "Red: local HEAD  |  Green: trunk tip  |  Dashed border: local-only", 12, MUTED)
    surface.text(26, height - 44, snapshot.remote_state, 12, MUTED)
    with open(path, "w", encoding="utf-8") as out:
        out.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
                  f'viewBox="0 0 {width} {height}">\n<rect width="100%" height="100%" fill="white"/>\n')
        out.write("\n".join(surface.svg) + "\n</svg>\n")


ICONS = {
    "save": ["#########.", "#...#.###.", "#...#.####", "##########", "##......##",
             "##.####.##", "##......##", "##......##", "##########"],
    "open": [".####.....", "#....####.", "#........#", "#.########", "##........#",
             "#.........#", "#........#", "#.......#", "########."],
    "export": ["......#...", "......##..", ".......##.", "##########", "###########",
               "##########", ".......##.", "......##..", "......#..."],
}


def configure_windows_app():
    if sys.platform == "win32":
        import ctypes

        # Windows uses this identity to group the app separately from python.exe.
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("RepoBender.Desktop")
        ctypes.windll.user32.SetProcessDPIAware()


def set_windows_icon_sizes(window, path):
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    load_image = user32.LoadImageW
    load_image.argtypes = (wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                           ctypes.c_int, ctypes.c_int, wintypes.UINT)
    load_image.restype = wintypes.HANDLE
    send_message = user32.SendMessageW
    send_message.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    send_message.restype = wintypes.LPARAM

    hwnd = int(window.wm_frame(), 0)
    # Keep the title-bar icon pixel-matched and give the shell at least a 48px source.
    for slot, metric_x, metric_y, minimum in ((0, 49, 50, 0), (1, 11, 12, 48)):
        icon = load_image(None, path, 1, max(minimum, user32.GetSystemMetrics(metric_x)),
                          max(minimum, user32.GetSystemMetrics(metric_y)), 0x0010)
        if icon:
            send_message(hwnd, 0x0080, slot, icon)  # WM_SETICON


class RepoBender:
    def __init__(self, root):
        self.root = root
        self.snapshot = self.layout = self.saved_path = None
        self.scale = 1.0
        self.graph_size = (1, 1)
        self.press = None
        self.dragging = False
        self.inbox = queue.Queue()
        self.root.title("RepoBender")
        if sys.platform == "win32":
            icon = str(IMAGES / "RepoBender.ico")
            self.root.iconbitmap(default=icon)
            self.root.iconbitmap(icon)
            self.root.after_idle(set_windows_icon_sizes, self.root, icon)
        else:
            self.app_icon = tk.PhotoImage(master=root, file=str(IMAGES / "RepoBender_logo.png")).subsample(5)
            self.root.iconphoto(True, self.app_icon)
        self.display_scale = max(1.0, root.winfo_fpixels("1i") / 96) if sys.platform == "win32" else 1.0
        self.root.geometry("1120x760")
        self.root.minsize(580, 380)
        toolbar = ttk.Frame(root, padding=(12, 8))
        toolbar.pack(fill="x")
        self.icons = []
        self.buttons = []
        for key, text, command in (("save", "Save graph", self.save), ("open", "Open new repository", self.choose),
                                   ("export", "Export graph", self.export)):
            image = tk.PhotoImage(width=24, height=20)
            for y, row in enumerate(ICONS[key]):
                for x, pixel in enumerate(row):
                    if pixel == "#":
                        image.put(BLUE, to=(2 * x + 1, 2 * y + 1, 2 * x + 3, 2 * y + 3))
            self.icons.append(image)
            button = ttk.Button(toolbar, text=text, image=image, compound="left", command=command)
            button.pack(side="left", padx=(0, 8))
            self.buttons.append(button)
        self.buttons[0].state(["disabled"])
        self.buttons[2].state(["disabled"])

        legend = ttk.Frame(root, padding=(14, 1, 14, 8))
        legend.pack(fill="x")
        for color, text in ((RED, "Red: local HEAD"), (GREEN, "Green: trunk tip"),
                            (MUTED, "Dashed border: local-only"), (INK, "Dashed line: crossing")):
            ttk.Label(legend, text=text, foreground=color).pack(side="left", padx=(0, 14))

        area = ttk.Frame(root)
        area.pack(fill="both", expand=True)
        area.rowconfigure(0, weight=1)
        area.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(area, bg="white", highlightthickness=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        vertical = ttk.Scrollbar(area, orient="vertical", command=self.canvas.yview)
        horizontal = ttk.Scrollbar(area, orient="horizontal", command=self.canvas.xview)
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        self.canvas.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind(sequence, self.wheel)
        self.canvas.bind("<ButtonPress-1>", self.start_pan)
        self.canvas.bind("<B1-Motion>", self.pan)
        self.canvas.bind("<ButtonRelease-1>", self.end_pan)
        self.zoom_label = tk.StringVar(value="Ctrl+wheel: zoom  |  Left-drag: pan  |  100%")
        ttk.Label(root, textvariable=self.zoom_label, padding=(12, 3)).pack(fill="x")
        self.status = tk.StringVar(value="Choose a Git working tree to begin.")
        ttk.Label(root, textvariable=self.status, padding=(12, 5)).pack(fill="x")
        self.root.after_idle(self.choose)

    def wheel(self, event):
        if not self.snapshot:
            return "break"
        delta = {4: 120, 5: -120}.get(event.num, event.delta)
        if not delta:
            return "break"
        steps = max(1, abs(delta) // 120) * (1 if delta > 0 else -1)
        x, y = self.canvas.canvasx(0), self.canvas.canvasy(0)
        if event.state & 0x0004:  # Control
            scale = self.scale
            new_scale = min(3.0, max(0.35, scale * 1.15**steps))
            if new_scale != scale:
                ratio = new_scale / scale
                self.scale = new_scale
                self.render()
                self.move_view((x + event.x) * ratio - event.x, (y + event.y) * ratio - event.y)
        elif event.state & 0x0001:  # Shift
            self.move_view(x - steps * 72, y)
        else:
            self.move_view(x, y - steps * 72)
        return "break"

    def move_view(self, x, y):
        width, height = self.graph_size
        self.canvas.xview_moveto(x / width)
        self.canvas.yview_moveto(y / height)

    def render(self):
        self.canvas.delete("all")
        scale = self.scale * self.display_scale
        width, height = draw_graph(Surface(self.canvas, scale), self.snapshot, self.layout)
        self.graph_size = (math.ceil(width * scale), math.ceil(height * scale))
        self.canvas.configure(scrollregion=(0, 0, *self.graph_size))
        self.zoom_label.set(f"Ctrl+wheel: zoom  |  Left-drag: pan  |  {self.scale:.0%}")

    def start_pan(self, event):
        if self.snapshot:
            tag = next((tag for tag in self.canvas.gettags("current") if tag.startswith("sha-")), None)
            self.press = (event.x, event.y, tag)
            self.canvas.scan_mark(event.x, event.y)

    def pan(self, event):
        if self.press:
            x, y, _ = self.press
            if not self.dragging and max(abs(event.x - x), abs(event.y - y)) >= 4:
                self.dragging = True
                self.canvas.configure(cursor="fleur")
            if self.dragging:
                self.canvas.scan_dragto(event.x, event.y, gain=1)

    def end_pan(self, event):
        if self.press:
            x, y, tag = self.press
            clicked = not self.dragging and max(abs(event.x - x), abs(event.y - y)) < 4
            self.press = None
            self.dragging = False
            self.canvas.configure(cursor="")
            if clicked and tag:
                self.details(tag)

    def choose(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Open repository")
        dialog.transient(self.root)
        dialog.resizable(True, False)
        dialog.minsize(520, 155)
        dialog.grab_set()
        frame = ttk.Frame(dialog, padding=16)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        folder = tk.StringVar(value=self.snapshot.folder if self.snapshot else "")
        refresh = tk.BooleanVar(value=True)
        ttk.Label(frame, text="Git working tree folder").grid(sticky="w")
        entry = ttk.Entry(frame, textvariable=folder)
        entry.grid(row=1, column=0, sticky="ew", pady=6)

        def browse():
            selected = filedialog.askdirectory(parent=dialog, initialdir=folder.get() or None, mustexist=True)
            if selected:
                folder.set(selected)

        def open_folder():
            path = folder.get().strip().strip('"')
            if not path or not Path(path).is_dir():
                messagebox.showerror("Open repository", "Choose an existing working tree folder.", parent=dialog)
                return
            fetch = refresh.get()
            dialog.destroy()
            self.load(lambda: scan(path, fetch))

        def open_saved():
            path = filedialog.askopenfilename(parent=dialog, filetypes=[("RepoBender graph", "*.repo-bend")])
            if path:
                dialog.destroy()
                self.load(lambda: Snapshot.load(path), Path(path))

        ttk.Button(frame, text="Browse...", command=browse).grid(row=1, column=1, padx=(8, 0))
        ttk.Checkbutton(frame, text="Fetch remote updates before scanning (does not push)",
                        variable=refresh).grid(row=2, columnspan=2, sticky="w")
        actions = ttk.Frame(frame)
        actions.grid(row=3, columnspan=2, sticky="ew", pady=(12, 0))
        ttk.Button(actions, text="Open saved graph...", command=open_saved).pack(side="left")
        ttk.Button(actions, text="Open repository", command=open_folder).pack(side="right")
        ttk.Button(actions, text="Cancel", command=dialog.destroy).pack(side="right", padx=8)
        dialog.bind("<Return>", lambda _: open_folder())
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        dialog.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - dialog.winfo_width()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - dialog.winfo_height()) // 3
        dialog.geometry(f"+{max(0, x)}+{max(0, y)}")
        entry.focus_set()

    def load(self, operation, saved_path=None):
        for button in self.buttons:
            button.state(["disabled"])
        self.status.set("Reading repository history...")

        def worker():
            try:
                snapshot = operation()
                self.inbox.put((snapshot, lane_layout(snapshot), None))
            except Exception as exc:
                self.inbox.put((None, None, str(exc)))

        def finish():
            try:
                snapshot, layout, error = self.inbox.get_nowait()
            except queue.Empty:
                self.root.after(50, finish)
                return
            if error is not None:
                messagebox.showerror("Could not open graph", error, parent=self.root)
            else:
                self.snapshot, self.layout, self.saved_path = snapshot, layout, saved_path
                self.commits = {commit.sha: commit for commit in snapshot.commits}
                self.root.title(f"{snapshot.name} | RepoBender")
                self.scale = 1.0
                self.render()
                self.move_view(0, 0)
            self.buttons[1].state(["!disabled"])
            if self.snapshot:
                self.buttons[0].state(["!disabled"])
                self.buttons[2].state(["!disabled"])
                source = "Saved snapshot  |  " if self.saved_path else ""
                self.status.set(source + self.snapshot.remote_state)
            else:
                self.status.set("Choose a Git working tree to begin.")

        threading.Thread(target=worker, daemon=True).start()
        self.root.after(50, finish)

    def details(self, tag):
        commit = self.commits[tag[4:]]
        refs = ", ".join(short_ref(ref) for ref, sha in self.snapshot.refs.items() if sha == commit.sha)
        detail = f"{commit.author}  |  {commit.date}\nSHA: {commit.sha}\nParents: " + (
            ", ".join(commit.parents) if commit.parents else "none")
        if refs:
            detail += "\nRefs: " + refs
        messagebox.showinfo("Commit details", commit.subject or "(no commit message)",
                            detail=detail, parent=self.root)

    def save(self):
        base = self.saved_path or Path(self.snapshot.folder)
        path = filedialog.asksaveasfilename(parent=self.root, title="Save graph", defaultextension=".repo-bend",
                                            initialdir=str(base.parent if self.saved_path else base),
                                            initialfile=self.saved_path.name if self.saved_path else self.snapshot.name + ".repo-bend",
                                            filetypes=[("RepoBender graph", "*.repo-bend")])
        if path:
            try:
                self.snapshot.save(path)
                self.saved_path = Path(path)
                self.status.set(f"Saved graph: {path}")
            except OSError as exc:
                messagebox.showerror("Could not save graph", str(exc), parent=self.root)

    def export(self):
        path = filedialog.asksaveasfilename(parent=self.root, title="Export graph", defaultextension=".svg",
                                            initialfile=self.snapshot.name + ".svg", filetypes=[("SVG image", "*.svg")])
        if path:
            try:
                export_svg(path, self.snapshot, self.layout)
                self.status.set(f"Exported graph: {path}")
            except OSError as exc:
                messagebox.showerror("Could not export graph", str(exc), parent=self.root)


if __name__ == "__main__":
    configure_windows_app()
    window = tk.Tk()
    RepoBender(window)
    window.mainloop()

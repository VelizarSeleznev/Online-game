import json
import math
import random
import socket
import time
from dataclasses import dataclass, field
from typing import Optional

import pygame
import pygame.gfxdraw


SERVER_IP = "localhost"
SERVER_PORT = 12345
SOCKET_BUFFER = 8192

BASE_WIDTH = 960
BASE_HEIGHT = 640
RENDER_SCALE = 1
SCREEN_WIDTH = BASE_WIDTH * RENDER_SCALE
SCREEN_HEIGHT = BASE_HEIGHT * RENDER_SCALE
FPS = 60
SEED = 9

DARK_BG = (34, 36, 38)
LIGHT_BG = (246, 246, 244)

ACCENT_PRIMARY = (255, 195, 120)
ACCENT_SECONDARY = (120, 210, 255)
ACCENT_DARK = (26, 28, 32)
TEXT_DARK = (24, 26, 30)
TEXT_LIGHT = (248, 248, 246)
TEXT_SHADOW = (10, 10, 12)

ICON_COLORS = [
    (255, 220, 230),
    (210, 245, 230),
    (210, 230, 255),
    (255, 240, 200),
    (230, 210, 255),
    (230, 230, 230),
]

RING_COLORS = [
    (130, 210, 255),
    (150, 230, 195),
    (155, 220, 255),
]

PALETTE = [
    (120, 235, 190),
    (105, 215, 255),
    (135, 195, 255),
    (175, 180, 255),
    (205, 175, 255),
]

MENU_FADE_DURATION = 0.75

REVEAL_DURATION = 1.05
REVEAL_OVERSHOOT = 1.1

RING_DURATION = 1.15
RING_OVERSHOOT = 1.12
RING_BAND_WIDTH = 22 * RENDER_SCALE
RING_START_DELAY = 0.1

ICON_DURATION = 1.5
ICON_DELAY = 0.4
ICON_BASE_RADIUS = 46 * RENDER_SCALE
ICON_OVERSHOOT = 0.3
ICON_CACHE_PAD = 4 * RENDER_SCALE

SELECT_ANIM_DURATION = 0.45

SPEED_PROFILE = "fast_start_fast_end"
EASE_OUT_STOP = 0.9

BACKGROUND_SQUARES = 0
BACKGROUND_SQUARE_SIZE = (24, 52)

BUTTON_RADIUS = 44 * RENDER_SCALE
BUTTON_MARGIN = 24 * RENDER_SCALE
BUTTON_SHADOW_OFFSET = 4 * RENDER_SCALE
BUTTON_SHADOW_PAD = 2 * RENDER_SCALE
GACHA_BUTTON_GAP = 22 * RENDER_SCALE

MENU_BLOB_COUNT = 6
MENU_BLOB_MIN = 120 * RENDER_SCALE
MENU_BLOB_MAX = 220 * RENDER_SCALE

SHAPES = ["circle", "diamond", "hex", "spark"]
LOCKED_COLOR = (150, 155, 160)
WINDOW_BAR_COLOR = (8, 8, 10)
SELECT_HIGHLIGHT = (255, 214, 140)
GRID_CELL_SIZE = 88 * RENDER_SCALE
GRID_GAP = 18 * RENDER_SCALE
GRID_SELECT_PADDING = 6 * RENDER_SCALE
GRID_SELECT_RADIUS = 18 * RENDER_SCALE
GRID_SELECT_BORDER = 4 * RENDER_SCALE
ICON_CACHE = {}

MENU_CLOSED = "closed"
MENU_OPENING = "opening"
MENU_OPEN = "open"
MENU_CLOSING = "closing"
MENU_MODE_GACHA = "gacha"
MENU_MODE_SELECT = "select"

GACHA_IDLE = "idle"
GACHA_REQUESTING = "requesting"
GACHA_REVEALING = "revealing"
GACHA_SHOWING = "showing"


@dataclass
class MenuState:
    phase: str = MENU_CLOSED
    mode: str = MENU_MODE_GACHA
    start_time: float = 0.0
    progress: float = 0.0


@dataclass
class GachaState:
    phase: str = GACHA_IDLE
    start_time: float = 0.0
    items: list = field(default_factory=list)
    index: int = 0
    current: Optional[dict] = None
    total: int = 0


@dataclass
class SelectionState:
    unlocked: dict = field(default_factory=dict)
    selected_item: Optional[dict] = None
    selected_key: Optional[tuple] = None
    animating: bool = False
    start_time: float = 0.0


class Player:
    def __init__(self, x, y, size, color, selected_item=None):
        self.size = size
        self.x = x
        self.y = y
        self.color = color
        self.selected_item = selected_item

    def draw(self, surface):
        pygame.draw.rect(surface, self.color, (self.x, self.y, self.size, self.size))


class Game:
    def __init__(self, screen_width, screen_height, square_size=40):
        self.screen_width = screen_width
        self.screen_height = screen_height
        self.square_size = square_size
        self.players = {}

    def load_players(self, players_data):
        for p in players_data:
            self.players[p["uid"]] = Player(
                p["x"],
                p["y"],
                self.square_size,
                tuple(p["color"]),
                hydrate_item(p.get("selected_item")),
            )

    def apply_state(self, players_data):
        active_uids = {p["uid"] for p in players_data}
        for uid in list(self.players.keys()):
            if uid not in active_uids:
                self.players.pop(uid, None)
        for p in players_data:
            if p["uid"] not in self.players:
                self.players[p["uid"]] = Player(
                    p["x"],
                    p["y"],
                    self.square_size,
                    tuple(p["color"]),
                    hydrate_item(p.get("selected_item")),
                )
            else:
                self.players[p["uid"]].x = p["x"]
                self.players[p["uid"]].y = p["y"]
                self.players[p["uid"]].color = tuple(p["color"])
                self.players[p["uid"]].selected_item = hydrate_item(p.get("selected_item"))

    def draw(self, screen, now, local_uid=None, selected_item=None):
        for uid, player in self.players.items():
            item = None
            if uid == local_uid and selected_item:
                item = selected_item
            elif player.selected_item:
                item = player.selected_item
            if item:
                center = (player.x + player.size // 2, player.y + player.size // 2)
                scale = max(0.1, player.size / (ICON_BASE_RADIUS * 2))
                draw_item_icon(
                    screen,
                    center,
                    scale,
                    item["color"],
                    item["shape"],
                    item.get("secret", False),
                    now,
                )
            else:
                player.draw(screen)


class GameClient:
    def __init__(self, host, port, timeout=2.0):
        self.host = host
        self.port = port
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(timeout)
        self.recv_buffer = b""

    def _send(self, payload):
        data = (json.dumps(payload) + "\n").encode()
        self.sock.sendall(data)

    def _recv_line(self):
        while b"\n" not in self.recv_buffer:
            chunk = self.sock.recv(SOCKET_BUFFER)
            if not chunk:
                raise RuntimeError("Server closed connection")
            self.recv_buffer += chunk
        line, _, rest = self.recv_buffer.partition(b"\n")
        self.recv_buffer = rest
        return line

    def init(self, existing_uid):
        for attempt in range(1, 4):
            self._send({"type": "init", "uid": existing_uid})
            try:
                data = self._recv_line()
            except socket.timeout:
                if attempt == 3:
                    raise
                continue
            payload = json.loads(data.decode())
            if payload.get("type") != "init":
                raise RuntimeError("Unexpected init response from server")
            uid = payload["uid"]
            with open("uid.txt", "w") as f:
                f.write(uid)
            return (
                uid,
                payload["width"],
                payload["height"],
                payload.get("players", []),
                payload.get("unlocked", []),
                payload.get("selected_item"),
            )
        raise RuntimeError("Init session failed without response")

    def start_nonblocking(self):
        self.sock.setblocking(False)

    def send_input(self, uid, input_data):
        self._send({"type": "input", "input": input_data, "uid": uid})

    def send_gacha_roll(self, uid, count):
        self._send({"type": "gacha_roll", "uid": uid, "count": count})

    def send_select_item(self, uid, shape, color_index, secret):
        self._send(
            {
                "type": "select_item",
                "uid": uid,
                "shape": shape,
                "color_index": color_index,
                "secret": secret,
            }
        )

    def recv_messages(self):
        while True:
            try:
                data = self.sock.recv(SOCKET_BUFFER)
                if not data:
                    break
            except BlockingIOError:
                break
            except socket.timeout:
                break
            self.recv_buffer += data
            while b"\n" in self.recv_buffer:
                line, _, rest = self.recv_buffer.partition(b"\n")
                self.recv_buffer = rest
                try:
                    payload = json.loads(line.decode())
                except json.JSONDecodeError:
                    continue
                yield payload

    def send_pong(self, uid):
        self._send({"type": "pong", "uid": uid})


def load_uid():
    try:
        with open("uid.txt", "r") as f:
            uid = f.read().strip()
            print(f"Loaded UID from file: {uid}")
            return uid
    except FileNotFoundError:
        return None


def ease_out_quad(t):
    return 1 - (1 - t) * (1 - t)


def apply_speed_profile(t):
    if SPEED_PROFILE == "ease_in":
        return t * t
    if SPEED_PROFILE == "fast_start_fast_end":
        stop = max(0.2, min(0.98, EASE_OUT_STOP))
        t_stop = 1 - math.sqrt(1 - stop)
        if t <= t_stop:
            return ease_out_quad(t)
        local = (t - t_stop) / (1 - t_stop)
        return stop + local * (1 - stop)
    return t


def build_background(size, rng):
    width, height = size
    surface = pygame.Surface(size)
    surface.fill(DARK_BG)
    for _ in range(BACKGROUND_SQUARES):
        color = rng.choice(PALETTE)
        square_size = rng.randint(BACKGROUND_SQUARE_SIZE[0], BACKGROUND_SQUARE_SIZE[1])
        x = rng.randint(40, width - 40 - square_size)
        y = rng.randint(40, height - 40 - square_size)
        pygame.draw.rect(surface, color, (x, y, square_size, square_size))
    return surface


def build_menu_background(size, rng):
    width, height = size
    surface = pygame.Surface(size)
    top_color = (248, 242, 232)
    bottom_color = (226, 238, 250)
    for y in range(height):
        t = y / max(1, height - 1)
        color = (
            int(top_color[0] + (bottom_color[0] - top_color[0]) * t),
            int(top_color[1] + (bottom_color[1] - top_color[1]) * t),
            int(top_color[2] + (bottom_color[2] - top_color[2]) * t),
        )
        pygame.draw.line(surface, color, (0, y), (width, y))

    blob_colors = [
        (255, 226, 214),
        (215, 240, 250),
        (236, 225, 255),
        (255, 240, 210),
    ]
    for _ in range(MENU_BLOB_COUNT):
        color = rng.choice(blob_colors)
        radius = rng.randint(MENU_BLOB_MIN, MENU_BLOB_MAX)
        x = rng.randint(-40, width + 40)
        y = rng.randint(-40, height + 40)
        pygame.draw.circle(surface, color, (x, y), radius)
    return surface


def draw_reveal(screen, radius):
    width, height = screen.get_size()
    center = (width // 2, height // 2)
    reveal = pygame.Surface((width, height), pygame.SRCALPHA)

    pygame.draw.circle(reveal, (*LIGHT_BG, 255), center, int(radius))

    screen.blit(reveal, (0, 0))


def lerp_color(start, end, t):
    return tuple(int(s + (e - s) * t) for s, e in zip(start, end))


def draw_ring_transition(screen, radius, band_width, inner_color, band_colors):
    width, height = screen.get_size()
    center = (width // 2, height // 2)
    ring = pygame.Surface((width, height), pygame.SRCALPHA)

    total_band_width = band_width * len(band_colors)
    inner_radius = max(0, int(radius - total_band_width))
    if inner_radius > 0:
        pygame.draw.circle(ring, (*inner_color, 255), center, inner_radius)

    current_radius = int(radius)
    for color in band_colors:
        if current_radius <= 0:
            break
        pygame.draw.circle(ring, (*color, 255), center, current_radius, width=band_width)
        current_radius -= band_width

    screen.blit(ring, (0, 0))


def spring_scale(t):
    if t >= 1.0:
        return 1.0
    omega = 8.8
    decay = 5.2
    return 1 + math.exp(-decay * t) * math.sin(omega * t) * ICON_OVERSHOOT


def draw_icon_shape(surface, center, size, color, shape):
    cx, cy = center
    if shape == "circle":
        pygame.gfxdraw.filled_circle(surface, cx, cy, size, color)
        pygame.gfxdraw.aacircle(surface, cx, cy, size, color)
    elif shape == "diamond":
        points = [(cx, cy - size), (cx + size, cy), (cx, cy + size), (cx - size, cy)]
        pygame.gfxdraw.filled_polygon(surface, points, color)
        pygame.gfxdraw.aapolygon(surface, points, color)
    elif shape == "hex":
        points = []
        for i in range(6):
            angle = math.radians(60 * i - 30)
            points.append((cx + math.cos(angle) * size, cy + math.sin(angle) * size))
        pygame.gfxdraw.filled_polygon(surface, points, color)
        pygame.gfxdraw.aapolygon(surface, points, color)
    elif shape == "spark":
        points = []
        for i in range(8):
            angle = math.radians(45 * i)
            radius = size if i % 2 == 0 else size * 0.45
            points.append((cx + math.cos(angle) * radius, cy + math.sin(angle) * radius))
        pygame.gfxdraw.filled_polygon(surface, points, color)
        pygame.gfxdraw.aapolygon(surface, points, color)


def get_icon_surface(color, shape):
    key = (shape, color)
    cached = ICON_CACHE.get(key)
    if cached:
        return cached
    size = ICON_BASE_RADIUS * 2 + ICON_CACHE_PAD * 2
    surface = pygame.Surface((size, size), pygame.SRCALPHA)
    center = (size // 2, size // 2)
    draw_icon_shape(surface, center, ICON_BASE_RADIUS, color, shape)
    ICON_CACHE[key] = surface
    return surface


def draw_cached_icon(surface, center, scale, color, shape):
    icon_surface = get_icon_surface(color, shape)
    if scale == 1.0:
        rect = icon_surface.get_rect(center=center)
        surface.blit(icon_surface, rect.topleft)
        return
    scaled_size = max(1, int(icon_surface.get_width() * scale))
    scaled = pygame.transform.smoothscale(icon_surface, (scaled_size, scaled_size))
    rect = scaled.get_rect(center=center)
    surface.blit(scaled, rect.topleft)


def get_secret_color(now, base_color):
    t = now * 3.2
    return (
        int(140 + 115 * math.sin(t)),
        int(140 + 115 * math.sin(t + 2.1)),
        int(140 + 115 * math.sin(t + 4.2)),
    )


def draw_item_icon(surface, center, scale, color, shape, secret, now):
    if not secret:
        draw_cached_icon(surface, center, scale, color, shape)
        return
    size = int(ICON_BASE_RADIUS * scale)
    if size <= 0:
        return
    draw_icon_shape(surface, center, size, get_secret_color(now, color), shape)


def draw_button(surface, center, fill_color, icon_color, kind):
    shadow_color = (18, 20, 24, 90)
    pygame.gfxdraw.filled_circle(
        surface,
        center[0],
        center[1] + BUTTON_SHADOW_OFFSET,
        BUTTON_RADIUS + BUTTON_SHADOW_PAD,
        shadow_color,
    )
    pygame.gfxdraw.filled_circle(surface, center[0], center[1], BUTTON_RADIUS, fill_color)
    pygame.gfxdraw.aacircle(surface, center[0], center[1], BUTTON_RADIUS, ACCENT_DARK)
    draw_button_icon(surface, center, icon_color, kind)


def draw_thick_line(surface, start, end, thickness, color):
    sx, sy = start
    ex, ey = end
    dx = ex - sx
    dy = ey - sy
    length = math.hypot(dx, dy)
    if length == 0:
        return
    nx = -dy / length
    ny = dx / length
    ox = nx * thickness / 2
    oy = ny * thickness / 2
    points = [
        (sx + ox, sy + oy),
        (sx - ox, sy - oy),
        (ex - ox, ey - oy),
        (ex + ox, ey + oy),
    ]
    pygame.gfxdraw.filled_polygon(surface, points, color)
    pygame.gfxdraw.aapolygon(surface, points, color)


def draw_button_icon(surface, center, color, kind):
    cx, cy = center
    if kind == "close":
        offset = 16 * RENDER_SCALE
        thickness = 6 * RENDER_SCALE
        draw_thick_line(surface, (cx - offset, cy - offset), (cx + offset, cy + offset), thickness, color)
        draw_thick_line(surface, (cx + offset, cy - offset), (cx - offset, cy + offset), thickness, color)
    elif kind == "gacha":
        points = []
        outer = 18 * RENDER_SCALE
        inner = 8 * RENDER_SCALE
        for i in range(10):
            angle = math.radians(36 * i - 90)
            radius = outer if i % 2 == 0 else inner
            points.append((cx + math.cos(angle) * radius, cy + math.sin(angle) * radius))
        pygame.gfxdraw.filled_polygon(surface, points, color)
        pygame.gfxdraw.aapolygon(surface, points, color)
    elif kind == "grid":
        size = 18 * RENDER_SCALE
        gap = 4 * RENDER_SCALE
        for row in range(2):
            for col in range(2):
                x = cx - size + col * (size + gap)
                y = cy - size + row * (size + gap)
                rect = pygame.Rect(x, y, size, size)
                pygame.draw.rect(surface, color, rect, border_radius=4 * RENDER_SCALE)


def build_button_surface(fill_color, icon_color, kind):
    diameter = BUTTON_RADIUS * 2
    width = diameter + BUTTON_SHADOW_PAD * 2
    height = diameter + BUTTON_SHADOW_OFFSET + BUTTON_SHADOW_PAD * 2
    surface = pygame.Surface((width, height), pygame.SRCALPHA)
    center = (BUTTON_SHADOW_PAD + BUTTON_RADIUS, BUTTON_SHADOW_PAD + BUTTON_RADIUS)
    draw_button(surface, center, fill_color, icon_color, kind)
    return surface


def draw_cached_button(surface, center, cached_surface):
    width, height = cached_surface.get_size()
    top_left = (center[0] - width // 2, center[1] - height // 2)
    surface.blit(cached_surface, top_left)


def point_in_circle(point, center, radius):
    dx = point[0] - center[0]
    dy = point[1] - center[1]
    return dx * dx + dy * dy <= radius * radius


def get_grid_layout(size):
    width, height = size
    cols = len(ICON_COLORS)
    rows = len(SHAPES)
    cell_size = GRID_CELL_SIZE
    gap = GRID_GAP
    total_w = cols * cell_size + (cols - 1) * gap
    total_h = rows * cell_size + (rows - 1) * gap
    start_x = (width - total_w) // 2
    start_y = (height - total_h) // 2
    return start_x, start_y, cell_size, gap, cols, rows


def draw_selection_grid(surface, unlocked, selected, select_scale, now):
    width, height = surface.get_size()
    start_x, start_y, cell_size, gap, cols, rows = get_grid_layout((width, height))

    for row, shape in enumerate(SHAPES):
        for col, color in enumerate(ICON_COLORS):
            cx = start_x + col * (cell_size + gap) + cell_size // 2
            cy = start_y + row * (cell_size + gap) + cell_size // 2
            if selected == (shape, col):
                rect = pygame.Rect(
                    start_x + col * (cell_size + gap) - GRID_SELECT_PADDING,
                    start_y + row * (cell_size + gap) - GRID_SELECT_PADDING,
                    cell_size + GRID_SELECT_PADDING * 2,
                    cell_size + GRID_SELECT_PADDING * 2,
                )
                pygame.draw.rect(
                    surface,
                    SELECT_HIGHLIGHT,
                    rect,
                    width=GRID_SELECT_BORDER,
                    border_radius=GRID_SELECT_RADIUS,
                )
            unlocked_secret = unlocked.get((shape, col))
            if unlocked_secret is None:
                item_color = LOCKED_COLOR
                secret = False
            else:
                item_color = color
                secret = unlocked_secret
            scale = select_scale if selected == (shape, col) else 1.0
            draw_item_icon(surface, (cx, cy), scale, item_color, shape, secret, now)


def get_selection_cell(point, size):
    start_x, start_y, cell_size, gap, cols, rows = get_grid_layout(size)

    x, y = point
    if x < start_x or y < start_y:
        return None
    col = (x - start_x) // (cell_size + gap)
    row = (y - start_y) // (cell_size + gap)
    if col < 0 or col >= cols or row < 0 or row >= rows:
        return None
    cell_x = start_x + col * (cell_size + gap)
    cell_y = start_y + row * (cell_size + gap)
    if x > cell_x + cell_size or y > cell_y + cell_size:
        return None
    return int(row), int(col)


def compute_letterbox(window_size):
    win_w, win_h = window_size
    scale = min(win_w / SCREEN_WIDTH, win_h / SCREEN_HEIGHT)
    scaled_w = int(SCREEN_WIDTH * scale)
    scaled_h = int(SCREEN_HEIGHT * scale)
    offset_x = (win_w - scaled_w) // 2
    offset_y = (win_h - scaled_h) // 2
    return scale, offset_x, offset_y, scaled_w, scaled_h


def map_mouse_to_virtual(pos, scale, offset_x, offset_y, scaled_w, scaled_h):
    x, y = pos
    if x < offset_x or y < offset_y or x >= offset_x + scaled_w or y >= offset_y + scaled_h:
        return None
    vx = (x - offset_x) / scale
    vy = (y - offset_y) / scale
    return int(vx), int(vy)


def get_gacha_button_center():
    return (BUTTON_MARGIN + BUTTON_RADIUS, SCREEN_HEIGHT - BUTTON_MARGIN - BUTTON_RADIUS)


def get_select_button_center():
    return (SCREEN_WIDTH - BUTTON_MARGIN - BUTTON_RADIUS, SCREEN_HEIGHT - BUTTON_MARGIN - BUTTON_RADIUS)


def get_close_button_center():
    return (SCREEN_WIDTH - BUTTON_MARGIN - BUTTON_RADIUS, BUTTON_MARGIN + BUTTON_RADIUS)


def get_menu_gacha_multi_center():
    return (
        SCREEN_WIDTH // 2 - BUTTON_RADIUS - GACHA_BUTTON_GAP // 2,
        SCREEN_HEIGHT - BUTTON_MARGIN - BUTTON_RADIUS - 48 * RENDER_SCALE,
    )


def get_menu_gacha_single_center():
    return (
        SCREEN_WIDTH // 2 + BUTTON_RADIUS + GACHA_BUTTON_GAP // 2,
        SCREEN_HEIGHT - BUTTON_MARGIN - BUTTON_RADIUS - 48 * RENDER_SCALE,
    )


def draw_center_item(surface, item, scale):
    if not item:
        return
    draw_item_icon(
        surface,
        (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2),
        scale,
        item["color"],
        item["shape"],
        item.get("secret", False),
        time.time(),
    )


def draw_corner_item(surface, item, scale):
    if not item:
        return
    margin = 18 * RENDER_SCALE
    radius = int(ICON_BASE_RADIUS * scale)
    center = (margin + radius, margin + radius)
    draw_item_icon(
        surface,
        center,
        scale,
        item["color"],
        item["shape"],
        item.get("secret", False),
        time.time(),
    )


def start_menu_transition(menu, now, open_target, mode=None):
    menu.phase = MENU_OPENING if open_target else MENU_CLOSING
    menu.start_time = now
    if mode:
        menu.mode = mode


def update_menu_state(menu, now):
    prev_phase = menu.phase
    prev_progress = menu.progress
    if menu.phase in (MENU_OPENING, MENU_CLOSING):
        elapsed = now - menu.start_time
        t = min(1.0, elapsed / MENU_FADE_DURATION)
        eased = ease_out_quad(t)
        menu.progress = eased if menu.phase == MENU_OPENING else 1.0 - eased
        if t >= 1.0:
            menu.phase = MENU_OPEN if menu.phase == MENU_OPENING else MENU_CLOSED
    else:
        menu.progress = 1.0 if menu.phase == MENU_OPEN else 0.0
    return menu.phase != prev_phase or menu.progress != prev_progress


def hydrate_items(items):
    hydrated = []
    for item in items:
        color_index = item["color_index"]
        hydrated.append(
            {
                "shape": item["shape"],
                "color_index": color_index,
                "color": ICON_COLORS[color_index],
                "secret": item.get("secret", False),
            }
        )
    return hydrated


def hydrate_item(item):
    if not item:
        return None
    color_index = item["color_index"]
    return {
        "shape": item["shape"],
        "color_index": color_index,
        "color": ICON_COLORS[color_index],
        "secret": item.get("secret", False),
    }


def start_gacha_request(client, uid, gacha, menu, now, count):
    if gacha.phase in (GACHA_REQUESTING, GACHA_REVEALING, GACHA_SHOWING):
        return False
    gacha.items = []
    gacha.index = 0
    gacha.current = None
    gacha.total = count
    gacha.start_time = now
    gacha.phase = GACHA_REQUESTING
    menu.phase = MENU_CLOSED
    menu.progress = 0.0
    menu.mode = MENU_MODE_GACHA
    client.send_gacha_roll(uid, count)
    return True


def advance_gacha_item(gacha, now):
    gacha.index += 1
    gacha.current = gacha.items[gacha.index]
    gacha.start_time = now
    gacha.phase = GACHA_REVEALING


def finish_gacha_reveal(gacha, selection, menu):
    key = (gacha.current["shape"], gacha.current["color_index"])
    selection.unlocked[key] = selection.unlocked.get(key, False) or gacha.current.get("secret", False)
    if gacha.index >= gacha.total - 1:
        gacha.phase = GACHA_IDLE
        menu.phase = MENU_OPEN
        menu.progress = 1.0
        menu.mode = MENU_MODE_GACHA
    else:
        gacha.phase = GACHA_SHOWING


def get_selection_scale(selection, now):
    if selection.animating:
        progress = min(1.0, (now - selection.start_time) / SELECT_ANIM_DURATION)
        scale = spring_scale(progress)
        if progress >= 1.0:
            selection.animating = False
        return scale
    return 1.0


def is_animating(menu, gacha, selection):
    return (
        menu.phase in (MENU_OPENING, MENU_CLOSING)
        or gacha.phase in (GACHA_REVEALING, GACHA_REQUESTING)
        or selection.animating
    )


def scale_rect(rect, scale):
    return pygame.Rect(
        int(rect.x * scale),
        int(rect.y * scale),
        max(1, int(math.ceil(rect.w * scale))),
        max(1, int(math.ceil(rect.h * scale))),
    )


def handle_mouse_down(
    mouse_pos,
    now,
    menu,
    gacha,
    selection,
    client,
    uid,
):
    dirty_rects = []
    full_redraw = False

    if gacha.phase == GACHA_SHOWING and menu.phase == MENU_CLOSED:
        if gacha.index < gacha.total - 1:
            advance_gacha_item(gacha, now)
            full_redraw = True
        return dirty_rects, full_redraw
    if gacha.phase in (GACHA_REVEALING, GACHA_REQUESTING):
        return dirty_rects, full_redraw

    if menu.phase == MENU_CLOSED:
        if point_in_circle(mouse_pos, get_gacha_button_center(), BUTTON_RADIUS):
            start_menu_transition(menu, now, True, MENU_MODE_GACHA)
            full_redraw = True
        elif point_in_circle(mouse_pos, get_select_button_center(), BUTTON_RADIUS):
            start_menu_transition(menu, now, True, MENU_MODE_SELECT)
            full_redraw = True
        return dirty_rects, full_redraw

    if point_in_circle(mouse_pos, get_close_button_center(), BUTTON_RADIUS):
        start_menu_transition(menu, now, False)
        full_redraw = True
        return dirty_rects, full_redraw

    if menu.phase == MENU_OPEN and menu.mode == MENU_MODE_GACHA:
        if point_in_circle(mouse_pos, get_menu_gacha_multi_center(), BUTTON_RADIUS):
            started = start_gacha_request(client, uid, gacha, menu, now, 10)
            full_redraw = full_redraw or started
        elif point_in_circle(mouse_pos, get_menu_gacha_single_center(), BUTTON_RADIUS):
            started = start_gacha_request(client, uid, gacha, menu, now, 1)
            full_redraw = full_redraw or started
        return dirty_rects, full_redraw

    if menu.phase == MENU_OPEN and menu.mode == MENU_MODE_SELECT:
        cell = get_selection_cell(mouse_pos, (SCREEN_WIDTH, SCREEN_HEIGHT))
        if cell:
            row, col = cell
            shape = SHAPES[row]
            secret_flag = selection.unlocked.get((shape, col))
            if secret_flag is not None:
                selection.selected_item = {
                    "shape": shape,
                    "color": ICON_COLORS[col],
                    "color_index": col,
                    "secret": secret_flag,
                }
                selection.selected_key = (shape, col)
                selection.animating = True
                selection.start_time = now
                client.send_select_item(uid, shape, col, secret_flag)
                full_redraw = True
        return dirty_rects, full_redraw

    return dirty_rects, full_redraw


def handle_space_advance(now, menu, gacha):
    if gacha.phase == GACHA_SHOWING and menu.phase == MENU_CLOSED:
        if gacha.index < gacha.total - 1:
            advance_gacha_item(gacha, now)
            return True
    return False


def draw_label(surface, text, center, font, color, shadow_color=None):
    label = font.render(text, True, color)
    rect = label.get_rect(center=center)
    if shadow_color:
        shadow = font.render(text, True, shadow_color)
        shadow_rect = shadow.get_rect(center=(center[0], center[1] + 2))
        surface.blit(shadow, shadow_rect.topleft)
    surface.blit(label, rect.topleft)


def get_remaining_text(gacha):
    if gacha.phase not in (GACHA_REVEALING, GACHA_SHOWING, GACHA_REQUESTING):
        return None
    remaining = max(0, gacha.total - gacha.index - 1)
    return f"New screens left: {remaining}"


def main():
    pygame.init()
    client = GameClient(SERVER_IP, SERVER_PORT, timeout=2.0)

    last_send = 0.0
    uid = load_uid()
    uid, screen_width, screen_height, players_data, unlocked, selected_item = client.init(uid)
    client.start_nonblocking()

    window = pygame.display.set_mode((screen_width, screen_height), pygame.RESIZABLE)
    pygame.display.set_caption("Online Gacha Demo")
    clock = pygame.time.Clock()

    render_surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))

    bg_rng = random.Random(SEED)
    background = build_background((SCREEN_WIDTH, SCREEN_HEIGHT), bg_rng)
    menu_background = build_menu_background((SCREEN_WIDTH, SCREEN_HEIGHT), bg_rng)
    menu_background_alpha = menu_background.convert_alpha()

    cached_gacha_button = build_button_surface(ACCENT_PRIMARY, ACCENT_DARK, "gacha")
    cached_select_button = build_button_surface(ACCENT_SECONDARY, ACCENT_DARK, "grid")
    cached_close_button = build_button_surface(ACCENT_SECONDARY, ACCENT_DARK, "close")

    main_ui = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    draw_cached_button(main_ui, get_gacha_button_center(), cached_gacha_button)
    draw_cached_button(main_ui, get_select_button_center(), cached_select_button)

    menu_ui_close = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    draw_cached_button(menu_ui_close, get_close_button_center(), cached_close_button)

    menu_ui_gacha = menu_ui_close.copy()
    draw_cached_button(menu_ui_gacha, get_menu_gacha_multi_center(), cached_gacha_button)
    draw_cached_button(menu_ui_gacha, get_menu_gacha_single_center(), cached_gacha_button)

    grid_layer = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    screen_rect = pygame.Rect(0, 0, SCREEN_WIDTH, SCREEN_HEIGHT)

    font_label = pygame.font.SysFont("arial", 20 * RENDER_SCALE, bold=True)
    font_hint = pygame.font.SysFont("arial", 18 * RENDER_SCALE)

    menu = MenuState()
    gacha = GachaState()
    selection = SelectionState()

    selection.unlocked = {}
    for item in unlocked:
        key = (item["shape"], item["color_index"])
        selection.unlocked[key] = selection.unlocked.get(key, False) or item.get("secret", False)
    if selected_item:
        selection.selected_item = hydrate_item(selected_item)
        selection.selected_key = (selected_item["shape"], selected_item["color_index"])

    max_radius = math.hypot(SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2) + 4
    scaled_surface = None
    scaled_size = None
    last_window_size = window.get_size()
    has_full_render = False

    game = Game(screen_width, screen_height, square_size=40)
    game.load_players(players_data)

    running = True
    while running:
        now = time.time()
        window_size = window.get_size()
        resize_changed = window_size != last_window_size
        if resize_changed:
            last_window_size = window_size
        scale, offset_x, offset_y, scaled_w, scaled_h = compute_letterbox(window_size)
        if scale != 1.0:
            if scaled_size != (scaled_w, scaled_h):
                scaled_surface = None
                scaled_size = (scaled_w, scaled_h)
                resize_changed = True
        else:
            scaled_surface = None
            scaled_size = None
        dirty_rects = []
        full_redraw_input = False
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE:
                if handle_space_advance(now, menu, gacha):
                    full_redraw_input = True
            elif event.type == pygame.MOUSEBUTTONDOWN:
                mouse_pos = map_mouse_to_virtual(
                    event.pos, scale, offset_x, offset_y, scaled_w, scaled_h
                )
                if mouse_pos is None:
                    continue
                event_dirty, event_full = handle_mouse_down(
                    mouse_pos, now, menu, gacha, selection, client, uid
                )
                dirty_rects.extend(event_dirty)
                full_redraw_input = full_redraw_input or event_full

        keys = pygame.key.get_pressed()
        input_data = {
            "up": keys[pygame.K_w],
            "down": keys[pygame.K_s],
            "left": keys[pygame.K_a],
            "right": keys[pygame.K_d],
        }
        now_time = time.time()
        if now_time - last_send > 1 / 30:
            client.send_input(uid, input_data)
            last_send = now_time

        for payload in client.recv_messages():
            payload_type = payload.get("type")
            if payload_type == "state":
                game.apply_state(payload.get("players", []))
                full_redraw_input = True
            elif payload_type == "ping":
                client.send_pong(uid)
            elif payload_type == "gacha_result":
                items = payload.get("items", [])
                gacha.items = hydrate_items(items)
                gacha.total = len(gacha.items)
                if gacha.items:
                    gacha.index = 0
                    gacha.current = gacha.items[gacha.index]
                    gacha.start_time = now
                    gacha.phase = GACHA_REVEALING
                else:
                    gacha.phase = GACHA_IDLE
                unlocked_items = payload.get("unlocked", [])
                selection.unlocked = {}
                for item in unlocked_items:
                    key = (item["shape"], item["color_index"])
                    selection.unlocked[key] = selection.unlocked.get(key, False) or item.get("secret", False)
                full_redraw_input = True
            elif payload_type == "select_ack":
                selected = payload.get("selected_item")
                if selected:
                    selection.selected_item = hydrate_item(selected)
                    selection.selected_key = (selected["shape"], selected["color_index"])

        menu_changed = update_menu_state(menu, now)
        gacha_finished = False
        if gacha.phase == GACHA_REVEALING:
            elapsed = now - gacha.start_time
            total_duration = max(REVEAL_DURATION, RING_START_DELAY + RING_DURATION)
            if elapsed >= total_duration:
                finish_gacha_reveal(gacha, selection, menu)
                gacha_finished = True
        animating = is_animating(menu, gacha, selection)
        full_redraw = (
            resize_changed
            or animating
            or not has_full_render
            or menu_changed
            or gacha_finished
            or full_redraw_input
        )
        if full_redraw:
            dirty_rects = [screen_rect]
        elif dirty_rects:
            dirty_rects = [dirty_rects[0].unionall(dirty_rects[1:])]

        if full_redraw or dirty_rects:
            clip_rect = None if full_redraw else dirty_rects[0]
            if clip_rect:
                render_surface.set_clip(clip_rect)
            else:
                render_surface.set_clip(None)

            render_surface.blit(background, (0, 0))
            if gacha.phase == GACHA_IDLE and menu.phase != MENU_OPEN:
                game.draw(render_surface, now, local_uid=uid, selected_item=selection.selected_item)

            if menu.progress > 0.0:
                menu_background_alpha.set_alpha(int(255 * menu.progress))
                render_surface.blit(menu_background_alpha, (0, 0))

            if menu.progress > 0.05:
                ui = menu_ui_gacha if menu.mode == MENU_MODE_GACHA else menu_ui_close
                ui.set_alpha(int(255 * min(1.0, menu.progress * 1.4)))
                render_surface.blit(ui, (0, 0))
                if menu.mode == MENU_MODE_GACHA:
                    draw_label(
                        render_surface,
                        "wish x10",
                        (get_menu_gacha_multi_center()[0], get_menu_gacha_multi_center()[1] + BUTTON_RADIUS + 18),
                        font_label,
                        TEXT_DARK,
                        TEXT_SHADOW,
                    )
                    draw_label(
                        render_surface,
                        "wish x1",
                        (get_menu_gacha_single_center()[0], get_menu_gacha_single_center()[1] + BUTTON_RADIUS + 18),
                        font_label,
                        TEXT_DARK,
                        TEXT_SHADOW,
                    )

            if menu.phase == MENU_CLOSED and gacha.phase == GACHA_IDLE:
                render_surface.blit(main_ui, (0, 0))

                if selection.selected_item:
                    draw_corner_item(render_surface, selection.selected_item, 0.7)

            if menu.phase == MENU_OPEN and menu.mode == MENU_MODE_SELECT:
                grid_layer.fill((0, 0, 0, 0))
                select_scale = get_selection_scale(selection, now)
                draw_selection_grid(grid_layer, selection.unlocked, selection.selected_key, select_scale, now)
                grid_layer.set_alpha(int(255 * min(1.0, menu.progress * 1.2)))
                render_surface.blit(grid_layer, (0, 0))

            if gacha.phase == GACHA_REQUESTING:
                draw_label(
                    render_surface,
                    "Waiting for server...",
                    (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2),
                    font_hint,
                    TEXT_LIGHT,
                    TEXT_SHADOW,
                )

            if gacha.phase == GACHA_REVEALING:
                elapsed = now - gacha.start_time
                progress = min(1.0, elapsed / REVEAL_DURATION)
                eased = apply_speed_profile(progress)
                radius = eased * max_radius * REVEAL_OVERSHOOT

                draw_reveal(render_surface, radius)

                if elapsed >= RING_START_DELAY:
                    ring_elapsed = elapsed - RING_START_DELAY
                    ring_progress = min(1.0, ring_elapsed / RING_DURATION)
                    ring_eased = apply_speed_profile(ring_progress)
                    ring_radius = ring_eased * max_radius * RING_OVERSHOOT
                    inner_color = lerp_color(LIGHT_BG, DARK_BG, ring_eased)

                    draw_ring_transition(
                        render_surface,
                        ring_radius,
                        RING_BAND_WIDTH,
                        inner_color,
                        RING_COLORS,
                    )
                    if ring_elapsed >= ICON_DELAY:
                        icon_progress = min(1.0, (ring_elapsed - ICON_DELAY) / ICON_DURATION)
                        icon_scale = spring_scale(icon_progress)
                        draw_item_icon(
                            render_surface,
                            (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2),
                            icon_scale,
                            gacha.current["color"],
                            gacha.current["shape"],
                            gacha.current.get("secret", False),
                            now,
                        )

            if (
                gacha.phase == GACHA_SHOWING
                and menu.phase == MENU_CLOSED
                and gacha.current
            ):
                draw_center_item(render_surface, gacha.current, 1.0)

            remaining_text = get_remaining_text(gacha)
            if remaining_text:
                draw_label(
                    render_surface,
                    remaining_text,
                    (SCREEN_WIDTH // 2, BUTTON_MARGIN + 12),
                    font_hint,
                    TEXT_LIGHT,
                    TEXT_SHADOW,
                )

            render_surface.set_clip(None)
            has_full_render = True

            if full_redraw:
                dirty_rects = [screen_rect]

        if not dirty_rects:
            clock.tick(FPS)
            continue

        window_update_rects = []
        if scale != 1.0:
            if full_redraw:
                scaled_surface = pygame.transform.smoothscale(render_surface, (scaled_w, scaled_h))
                window.fill(WINDOW_BAR_COLOR)
                window.blit(scaled_surface, (offset_x, offset_y))
                pygame.display.flip()
            else:
                for rect in dirty_rects:
                    scaled_rect = scale_rect(rect, scale)
                    sub = render_surface.subsurface(rect)
                    scaled_sub = pygame.transform.smoothscale(sub, scaled_rect.size)
                    scaled_surface.blit(scaled_sub, scaled_rect.topleft)
                    window.blit(scaled_surface, (offset_x, offset_y), area=scaled_rect)
                    window_update_rects.append(
                        pygame.Rect(
                            offset_x + scaled_rect.x,
                            offset_y + scaled_rect.y,
                            scaled_rect.w,
                            scaled_rect.h,
                        )
                    )
                pygame.display.update(window_update_rects)
        else:
            if full_redraw:
                window.fill(WINDOW_BAR_COLOR)
                window.blit(render_surface, (offset_x, offset_y))
                pygame.display.flip()
            else:
                for rect in dirty_rects:
                    window.blit(render_surface, rect.topleft, area=rect)
                    window_update_rects.append(
                        pygame.Rect(
                            offset_x + rect.x,
                            offset_y + rect.y,
                            rect.w,
                            rect.h,
                        )
                    )
                pygame.display.update(window_update_rects)
        clock.tick(FPS)

    pygame.quit()


if __name__ == "__main__":
    main()

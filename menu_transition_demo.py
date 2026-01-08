import math
import random
import time
from dataclasses import dataclass, field
from typing import Optional

import pygame
import pygame.gfxdraw


BASE_WIDTH = 960
BASE_HEIGHT = 640
RENDER_SCALE = 2
SCREEN_WIDTH = BASE_WIDTH * RENDER_SCALE
SCREEN_HEIGHT = BASE_HEIGHT * RENDER_SCALE
FPS = 60
SEED = 9

DARK_BG = (34, 36, 38)
LIGHT_BG = (246, 246, 244)

ACCENT_PRIMARY = (255, 195, 120)
ACCENT_SECONDARY = (120, 210, 255)
ACCENT_DARK = (26, 28, 32)

ICON_COLORS = [
    (255, 220, 230),
    (210, 245, 230),
    (210, 230, 255),
    (255, 240, 200),
    (230, 210, 255),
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

GACHA_COUNT = 10
SELECT_ANIM_DURATION = 0.45

SPEED_PROFILE = "fast_start_fast_end"
EASE_OUT_STOP = 0.9

BACKGROUND_SQUARES = 0
BACKGROUND_SQUARE_SIZE = (24, 52)

BUTTON_RADIUS = 44 * RENDER_SCALE
BUTTON_MARGIN = 24 * RENDER_SCALE
BUTTON_SHADOW_OFFSET = 4 * RENDER_SCALE
BUTTON_SHADOW_PAD = 2 * RENDER_SCALE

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


@dataclass
class SelectionState:
    unlocked: set = field(default_factory=set)
    selected_item: Optional[dict] = None
    selected_key: Optional[tuple] = None
    animating: bool = False
    start_time: float = 0.0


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


def draw_item_icon(surface, center, scale, color, shape):
    size = int(ICON_BASE_RADIUS * scale)
    if size <= 0:
        return
    draw_icon_shape(surface, center, size, color, shape)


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


def get_grid_rect(size):
    start_x, start_y, cell_size, gap, cols, rows = get_grid_layout(size)
    total_w = cols * cell_size + (cols - 1) * gap
    total_h = rows * cell_size + (rows - 1) * gap
    return pygame.Rect(start_x, start_y, total_w, total_h)


def draw_selection_grid(surface, unlocked, selected, select_scale):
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
            item_color = color if (shape, col) in unlocked else LOCKED_COLOR
            scale = select_scale if selected == (shape, col) else 1.0
            draw_cached_icon(surface, (cx, cy), scale, item_color, shape)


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


def get_menu_gacha_center():
    return (SCREEN_WIDTH // 2, SCREEN_HEIGHT - BUTTON_MARGIN - BUTTON_RADIUS)


def draw_center_item(surface, item, scale):
    if not item:
        return
    draw_cached_icon(
        surface,
        (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2),
        scale,
        item["color"],
        item["shape"],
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


def start_gacha_sequence(gacha, menu, rng, now):
    gacha.items = [
        {
            "color": ICON_COLORS[color_index],
            "color_index": color_index,
            "shape": rng.choice(SHAPES),
        }
        for color_index in [rng.randrange(len(ICON_COLORS)) for _ in range(GACHA_COUNT)]
    ]
    gacha.index = 0
    gacha.current = gacha.items[gacha.index]
    gacha.start_time = now
    gacha.phase = GACHA_REVEALING
    menu.phase = MENU_CLOSED
    menu.progress = 0.0
    menu.mode = MENU_MODE_GACHA


def advance_gacha_item(gacha, now):
    gacha.index += 1
    gacha.current = gacha.items[gacha.index]
    gacha.start_time = now
    gacha.phase = GACHA_REVEALING


def finish_gacha_reveal(gacha, selection, menu):
    selection.unlocked.add((gacha.current["shape"], gacha.current["color_index"]))
    if gacha.index >= GACHA_COUNT - 1:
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
        or gacha.phase == GACHA_REVEALING
        or selection.animating
    )


def scale_rect(rect, scale):
    return pygame.Rect(
        int(rect.x * scale),
        int(rect.y * scale),
        max(1, int(math.ceil(rect.w * scale))),
        max(1, int(math.ceil(rect.h * scale))),
    )


def handle_mouse_down(mouse_pos, now, menu, gacha, selection, gacha_rng):
    dirty_rects = []
    full_redraw = False

    if gacha.phase == GACHA_SHOWING and menu.phase == MENU_CLOSED:
        if gacha.index < GACHA_COUNT - 1:
            advance_gacha_item(gacha, now)
            full_redraw = True
        return dirty_rects, full_redraw
    if gacha.phase == GACHA_REVEALING:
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
        if point_in_circle(mouse_pos, get_menu_gacha_center(), BUTTON_RADIUS):
            start_gacha_sequence(gacha, menu, gacha_rng, now)
            full_redraw = True
        return dirty_rects, full_redraw

    if menu.phase == MENU_OPEN and menu.mode == MENU_MODE_SELECT:
        cell = get_selection_cell(mouse_pos, (SCREEN_WIDTH, SCREEN_HEIGHT))
        if cell:
            row, col = cell
            shape = SHAPES[row]
            if (shape, col) in selection.unlocked:
                selection.selected_item = {
                    "shape": shape,
                    "color": ICON_COLORS[col],
                    "color_index": col,
                }
                selection.selected_key = (shape, col)
                selection.animating = True
                selection.start_time = now
                full_redraw = True
        return dirty_rects, full_redraw

    return dirty_rects, full_redraw


def main():
    pygame.init()
    window = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.RESIZABLE)
    pygame.display.set_caption("Menu Reveal Demo")
    clock = pygame.time.Clock()

    render_surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))

    bg_rng = random.Random(SEED)
    gacha_rng = random.Random(SEED + 3)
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
    draw_cached_button(menu_ui_gacha, get_menu_gacha_center(), cached_gacha_button)

    grid_layer = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    screen_rect = pygame.Rect(0, 0, SCREEN_WIDTH, SCREEN_HEIGHT)

    menu = MenuState()
    gacha = GachaState()
    selection = SelectionState()

    max_radius = math.hypot(SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2) + 4
    scaled_surface = None
    scaled_size = None
    last_window_size = window.get_size()
    has_full_render = False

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
            elif event.type == pygame.MOUSEBUTTONDOWN:
                mouse_pos = map_mouse_to_virtual(
                    event.pos, scale, offset_x, offset_y, scaled_w, scaled_h
                )
                if mouse_pos is None:
                    continue
                event_dirty, event_full = handle_mouse_down(
                    mouse_pos, now, menu, gacha, selection, gacha_rng
                )
                dirty_rects.extend(event_dirty)
                full_redraw_input = full_redraw_input or event_full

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
            if menu.progress > 0.0:
                menu_background_alpha.set_alpha(int(255 * menu.progress))
                render_surface.blit(menu_background_alpha, (0, 0))

            if menu.progress > 0.05:
                ui = menu_ui_gacha if menu.mode == MENU_MODE_GACHA else menu_ui_close
                ui.set_alpha(int(255 * min(1.0, menu.progress * 1.4)))
                render_surface.blit(ui, (0, 0))

            if menu.phase == MENU_CLOSED and gacha.phase == GACHA_IDLE:
                render_surface.blit(main_ui, (0, 0))

                if selection.selected_item:
                    draw_center_item(render_surface, selection.selected_item, 1.1)

            if menu.phase == MENU_OPEN and menu.mode == MENU_MODE_SELECT:
                grid_layer.fill((0, 0, 0, 0))
                select_scale = get_selection_scale(selection, now)
                draw_selection_grid(grid_layer, selection.unlocked, selection.selected_key, select_scale)
                grid_layer.set_alpha(int(255 * min(1.0, menu.progress * 1.2)))
                render_surface.blit(grid_layer, (0, 0))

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
                        draw_cached_icon(
                            render_surface,
                            (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2),
                            icon_scale,
                            gacha.current["color"],
                            gacha.current["shape"],
                        )

            if (
                gacha.phase == GACHA_SHOWING
                and menu.phase == MENU_CLOSED
                and gacha.current
                and not selection.selected_item
            ):
                draw_center_item(render_surface, gacha.current, 1.0)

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

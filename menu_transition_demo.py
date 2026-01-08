import math
import random
import time

import pygame
import pygame.gfxdraw


SCREEN_WIDTH = 960
SCREEN_HEIGHT = 640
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
RING_BAND_WIDTH = 22
RING_START_DELAY = 0.1

ICON_DURATION = 1.5
ICON_DELAY = 0.4
ICON_BASE_RADIUS = 46
ICON_OVERSHOOT = 0.3

GACHA_COUNT = 10
SELECT_ANIM_DURATION = 0.45

SPEED_PROFILE = "fast_start_fast_end"
EASE_OUT_STOP = 0.9

BACKGROUND_SQUARES = 0
BACKGROUND_SQUARE_SIZE = (24, 52)

BUTTON_RADIUS = 44
BUTTON_MARGIN = 24

MENU_BLOB_COUNT = 6
MENU_BLOB_MIN = 120
MENU_BLOB_MAX = 220

SHAPES = ["circle", "diamond", "hex", "spark"]
LOCKED_COLOR = (150, 155, 160)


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


def draw_item_icon(surface, center, scale, color, shape):
    size = int(ICON_BASE_RADIUS * scale)
    if size <= 0:
        return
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


def draw_button(surface, center, fill_color, icon_color, kind):
    shadow_color = (18, 20, 24, 90)
    pygame.gfxdraw.filled_circle(surface, center[0], center[1] + 4, BUTTON_RADIUS + 2, shadow_color)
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
        offset = 16
        thickness = 6
        draw_thick_line(surface, (cx - offset, cy - offset), (cx + offset, cy + offset), thickness, color)
        draw_thick_line(surface, (cx + offset, cy - offset), (cx - offset, cy + offset), thickness, color)
    elif kind == "gacha":
        points = []
        outer = 18
        inner = 8
        for i in range(10):
            angle = math.radians(36 * i - 90)
            radius = outer if i % 2 == 0 else inner
            points.append((cx + math.cos(angle) * radius, cy + math.sin(angle) * radius))
        pygame.gfxdraw.filled_polygon(surface, points, color)
        pygame.gfxdraw.aapolygon(surface, points, color)
    elif kind == "grid":
        size = 18
        gap = 4
        for row in range(2):
            for col in range(2):
                x = cx - size + col * (size + gap)
                y = cy - size + row * (size + gap)
                rect = pygame.Rect(x, y, size, size)
                pygame.draw.rect(surface, color, rect, border_radius=4)


def point_in_circle(point, center, radius):
    dx = point[0] - center[0]
    dy = point[1] - center[1]
    return dx * dx + dy * dy <= radius * radius


def draw_selection_grid(surface, unlocked, selected, select_scale):
    width, height = surface.get_size()
    cols = len(ICON_COLORS)
    rows = len(SHAPES)
    cell_size = 88
    gap = 18
    total_w = cols * cell_size + (cols - 1) * gap
    total_h = rows * cell_size + (rows - 1) * gap
    start_x = (width - total_w) // 2
    start_y = (height - total_h) // 2

    for row, shape in enumerate(SHAPES):
        for col, color in enumerate(ICON_COLORS):
            cx = start_x + col * (cell_size + gap) + cell_size // 2
            cy = start_y + row * (cell_size + gap) + cell_size // 2
            item_color = color if (shape, col) in unlocked else LOCKED_COLOR
            scale = select_scale if selected == (shape, col) else 1.0
            draw_item_icon(surface, (cx, cy), scale, item_color, shape)


def get_selection_cell(point):
    width = SCREEN_WIDTH
    height = SCREEN_HEIGHT
    cols = len(ICON_COLORS)
    rows = len(SHAPES)
    cell_size = 88
    gap = 18
    total_w = cols * cell_size + (cols - 1) * gap
    total_h = rows * cell_size + (rows - 1) * gap
    start_x = (width - total_w) // 2
    start_y = (height - total_h) // 2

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


def main():
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    pygame.display.set_caption("Menu Reveal Demo")
    clock = pygame.time.Clock()

    bg_rng = random.Random(SEED)
    gacha_rng = random.Random(SEED + 3)
    background = build_background((SCREEN_WIDTH, SCREEN_HEIGHT), bg_rng)
    menu_background = build_menu_background((SCREEN_WIDTH, SCREEN_HEIGHT), bg_rng)

    menu_open = False
    menu_animating = False
    menu_target_open = False
    menu_mode = "gacha"
    menu_progress = 0.0
    menu_start_time = 0.0

    gacha_active = False
    gacha_animating = False
    gacha_start_time = 0.0
    gacha_items = []
    gacha_index = 0
    current_item = None
    item_visible = False
    unlocked = set()
    selected_item = None
    selected_key = None
    select_animating = False
    select_start_time = 0.0

    max_radius = math.hypot(SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2) + 4

    running = True
    while running:
        now = time.time()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.MOUSEBUTTONDOWN:
                mouse_pos = event.pos
                if gacha_active:
                    if not gacha_animating and not menu_open and gacha_index < GACHA_COUNT - 1:
                        gacha_index += 1
                        current_item = gacha_items[gacha_index]
                        gacha_start_time = now
                        gacha_animating = True
                        item_visible = False
                elif not menu_open and not menu_animating:
                    gacha_button = (BUTTON_MARGIN + BUTTON_RADIUS, SCREEN_HEIGHT - BUTTON_MARGIN - BUTTON_RADIUS)
                    select_button = (
                        SCREEN_WIDTH - BUTTON_MARGIN - BUTTON_RADIUS,
                        SCREEN_HEIGHT - BUTTON_MARGIN - BUTTON_RADIUS,
                    )
                    if point_in_circle(mouse_pos, gacha_button, BUTTON_RADIUS):
                        menu_animating = True
                        menu_target_open = True
                        menu_start_time = now
                        menu_mode = "gacha"
                    elif point_in_circle(mouse_pos, select_button, BUTTON_RADIUS):
                        menu_animating = True
                        menu_target_open = True
                        menu_start_time = now
                        menu_mode = "select"
                else:
                    close_center = (SCREEN_WIDTH - BUTTON_MARGIN - BUTTON_RADIUS, BUTTON_MARGIN + BUTTON_RADIUS)
                    gacha_center = (SCREEN_WIDTH // 2, SCREEN_HEIGHT - BUTTON_MARGIN - BUTTON_RADIUS)
                    if point_in_circle(mouse_pos, close_center, BUTTON_RADIUS):
                        menu_animating = True
                        menu_target_open = False
                        menu_start_time = now
                    elif menu_open and menu_mode == "gacha" and point_in_circle(mouse_pos, gacha_center, BUTTON_RADIUS):
                        gacha_items = [
                            {
                                "color": ICON_COLORS[color_index],
                                "color_index": color_index,
                                "shape": gacha_rng.choice(SHAPES),
                            }
                            for color_index in [
                                gacha_rng.randrange(len(ICON_COLORS)) for _ in range(GACHA_COUNT)
                            ]
                        ]
                        gacha_index = 0
                        current_item = gacha_items[gacha_index]
                        gacha_start_time = now
                        gacha_active = True
                        gacha_animating = True
                        item_visible = False
                        menu_open = False
                        menu_animating = False
                        menu_progress = 0.0
                    elif menu_open and menu_mode == "select":
                        cell = get_selection_cell(mouse_pos)
                        if cell:
                            row, col = cell
                            shape = SHAPES[row]
                            if (shape, col) in unlocked:
                                selected_item = {
                                    "shape": shape,
                                    "color": ICON_COLORS[col],
                                    "color_index": col,
                                }
                                selected_key = (shape, col)
                                select_animating = True
                                select_start_time = now
                                item_visible = False

        if menu_animating:
            elapsed = now - menu_start_time
            t = min(1.0, elapsed / MENU_FADE_DURATION)
            eased = ease_out_quad(t)
            if menu_target_open:
                menu_progress = eased
            else:
                menu_progress = 1.0 - eased
            if t >= 1.0:
                menu_animating = False
                menu_open = menu_target_open
                menu_progress = 1.0 if menu_open else 0.0

        screen.blit(background, (0, 0))
        if menu_progress > 0.0:
            menu_layer = menu_background.copy()
            menu_layer.set_alpha(int(255 * menu_progress))
            screen.blit(menu_layer, (0, 0))

        if menu_progress > 0.05:
            ui = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
            close_center = (SCREEN_WIDTH - BUTTON_MARGIN - BUTTON_RADIUS, BUTTON_MARGIN + BUTTON_RADIUS)
            draw_button(ui, close_center, ACCENT_SECONDARY, ACCENT_DARK, "close")
            if menu_mode == "gacha":
                gacha_center = (SCREEN_WIDTH // 2, SCREEN_HEIGHT - BUTTON_MARGIN - BUTTON_RADIUS)
                draw_button(ui, gacha_center, ACCENT_PRIMARY, ACCENT_DARK, "gacha")
            ui.set_alpha(int(255 * min(1.0, menu_progress * 1.4)))
            screen.blit(ui, (0, 0))

        if not menu_open and not menu_animating and not gacha_active:
            main_ui = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
            gacha_button = (BUTTON_MARGIN + BUTTON_RADIUS, SCREEN_HEIGHT - BUTTON_MARGIN - BUTTON_RADIUS)
            select_button = (
                SCREEN_WIDTH - BUTTON_MARGIN - BUTTON_RADIUS,
                SCREEN_HEIGHT - BUTTON_MARGIN - BUTTON_RADIUS,
            )
            draw_button(main_ui, gacha_button, ACCENT_PRIMARY, ACCENT_DARK, "gacha")
            draw_button(main_ui, select_button, ACCENT_SECONDARY, ACCENT_DARK, "grid")
            screen.blit(main_ui, (0, 0))

            if selected_item:
                draw_item_icon(
                    screen,
                    (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2),
                    1.1,
                    selected_item["color"],
                    selected_item["shape"],
                )

        if menu_open and menu_mode == "select":
            grid_layer = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
            if select_animating:
                select_progress = min(1.0, (now - select_start_time) / SELECT_ANIM_DURATION)
                select_scale = spring_scale(select_progress)
                if select_progress >= 1.0:
                    select_animating = False
            else:
                select_scale = 1.0
            draw_selection_grid(grid_layer, unlocked, selected_key, select_scale)
            grid_layer.set_alpha(int(255 * min(1.0, menu_progress * 1.2)))
            screen.blit(grid_layer, (0, 0))

        if gacha_active:
            if gacha_animating:
                elapsed = now - gacha_start_time
                progress = min(1.0, elapsed / REVEAL_DURATION)
                eased = apply_speed_profile(progress)
                radius = eased * max_radius * REVEAL_OVERSHOOT

                draw_reveal(screen, radius)

                if elapsed >= RING_START_DELAY:
                    ring_elapsed = elapsed - RING_START_DELAY
                    ring_progress = min(1.0, ring_elapsed / RING_DURATION)
                    ring_eased = apply_speed_profile(ring_progress)
                    ring_radius = ring_eased * max_radius * RING_OVERSHOOT
                    inner_color = lerp_color(LIGHT_BG, DARK_BG, ring_eased)

                    draw_ring_transition(
                        screen,
                        ring_radius,
                        RING_BAND_WIDTH,
                        inner_color,
                        RING_COLORS,
                    )
                    if ring_elapsed >= ICON_DELAY:
                        icon_progress = min(1.0, (ring_elapsed - ICON_DELAY) / ICON_DURATION)
                        icon_scale = spring_scale(icon_progress)
                        draw_item_icon(
                            screen,
                            (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2),
                            icon_scale,
                            current_item["color"],
                            current_item["shape"],
                        )

                total_duration = max(REVEAL_DURATION, RING_START_DELAY + RING_DURATION)
                if elapsed >= total_duration:
                    gacha_animating = False
                    item_visible = True
                    unlocked.add((current_item["shape"], current_item["color_index"]))
                    if gacha_index >= GACHA_COUNT - 1:
                        gacha_active = False
                        menu_open = True
                        menu_animating = False
                        menu_target_open = True
                        menu_progress = 1.0
                        menu_mode = "gacha"
            elif item_visible and current_item and not menu_open and not selected_item:
                draw_item_icon(
                    screen,
                    (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2),
                    1.0,
                    current_item["color"],
                    current_item["shape"],
                )
        elif item_visible and current_item and not menu_open and not selected_item:
            draw_item_icon(
                screen,
                (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2),
                1.0,
                current_item["color"],
                current_item["shape"],
            )

        pygame.display.flip()
        clock.tick(FPS)

    pygame.quit()


if __name__ == "__main__":
    main()

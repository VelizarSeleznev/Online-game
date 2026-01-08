import math
import random
import time

import pygame


SCREEN_WIDTH = 960
SCREEN_HEIGHT = 640
FPS = 60
SEED = 9

DARK_BG = (30, 30, 30)
LIGHT_BG = (246, 246, 244)
ICON_COLORS = [
    (255, 220, 230),
    (210, 245, 230),
    (210, 230, 255),
    (255, 240, 200),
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

SPEED_PROFILE = "fast_start_fast_end"
EASE_OUT_STOP = 0.9

BACKGROUND_SQUARES = 0
BACKGROUND_SQUARE_SIZE = (24, 52)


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


def draw_center_icon(screen, scale, color):
    width, height = screen.get_size()
    center = (width // 2, height // 2)
    radius = int(ICON_BASE_RADIUS * scale)
    if radius <= 0:
        return
    pygame.draw.circle(screen, color, center, radius)


def main():
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    pygame.display.set_caption("Menu Reveal Demo")
    clock = pygame.time.Clock()

    bg_rng = random.Random(SEED)
    background = build_background((SCREEN_WIDTH, SCREEN_HEIGHT), bg_rng)

    animating = False
    phase = "dark"
    start_time = 0.0
    icon_visible = False
    icon_color = ICON_COLORS[0]
    max_radius = math.hypot(SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2) + 4

    running = True
    while running:
        now = time.time()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.MOUSEBUTTONDOWN and not animating:
                if phase == "dark":
                    animating = True
                    phase = "transition"
                    start_time = now
                    icon_visible = False
                    icon_color = bg_rng.choice(ICON_COLORS)

        if phase == "dark" and not animating:
            screen.blit(background, (0, 0))
            if icon_visible:
                draw_center_icon(screen, 1.0, icon_color)
        elif phase == "transition":
            screen.blit(background, (0, 0))

        if animating and phase == "transition":
            elapsed = now - start_time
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
                    icon_visible = True
                    icon_progress = min(1.0, (ring_elapsed - ICON_DELAY) / ICON_DURATION)
                    icon_scale = spring_scale(icon_progress)
                    draw_center_icon(screen, icon_scale, icon_color)

            total_duration = max(REVEAL_DURATION, RING_START_DELAY + RING_DURATION)
            if elapsed >= total_duration:
                animating = False
                phase = "dark"
                icon_visible = True

        pygame.display.flip()
        clock.tick(FPS)

    pygame.quit()


if __name__ == "__main__":
    main()

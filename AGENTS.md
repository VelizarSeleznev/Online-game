# AGENTS

## Project overview
- This repo contains a small pygame experiment and a standalone menu reveal demo.
- The menu animation in `menu_transition_demo.py` now presents a gray idle screen with two entry buttons (gacha and collection), a gacha menu that drives the ring+icon reveal animation, a collection grid with selectable unlocked items, fullscreen letterboxed scaling, and cached/dirty-rect rendering to reduce per-frame work.

## How to run
- Demo: `python menu_transition_demo.py`
- Online game client: `python main.py` (expects `server.py` running separately)

## Editing notes
- Keep the demo deterministic via `SEED`.
- Prefer updating timing and speed controls through the constants near the top of `menu_transition_demo.py`.
- For larger updates that add functionality, update the project overview to reflect the new behavior.

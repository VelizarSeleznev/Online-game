import json
import socketserver
import threading
import time
import uuid
import sqlite3
import random

SOCKET_BUFFER = 8192


WINDOW_WIDTH = 960
WINDOW_HEIGHT = 640
STARTING_POS = (WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2)
PLAYER_SIZE = 40
PLAYER_SPEED = 5
PING_INTERVAL = 1.0
INACTIVE_TIMEOUT = 3.0
PLAYER_COLOR = (160, 160, 160)
GACHA_SHAPES = ["circle", "diamond", "hex", "spark"]
GACHA_COLOR_COUNT = 5
GACHA_SECRET_COLOR_INDEX = 5
GACHA_SECRET_CHANCE = 0.01


def ensure_column(conn, table, column, definition):
    c = conn.cursor()
    c.execute(f"PRAGMA table_info({table})")
    existing = {row[1] for row in c.fetchall()}
    if column not in existing:
        c.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def players_db_setup():
    conn = sqlite3.connect('players.db')
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS players (
            uid TEXT PRIMARY KEY,
            x INTEGER,
            y INTEGER
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS player_items (
            uid TEXT,
            shape TEXT,
            color_index INTEGER,
            secret INTEGER DEFAULT 0,
            PRIMARY KEY (uid, shape, color_index, secret)
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS player_selection (
            uid TEXT PRIMARY KEY,
            shape TEXT,
            color_index INTEGER,
            secret INTEGER DEFAULT 0
        )
    ''')
    ensure_column(conn, 'player_items', 'secret', 'INTEGER DEFAULT 0')
    ensure_column(conn, 'player_selection', 'secret', 'INTEGER DEFAULT 0')
    c.execute('''
        UPDATE player_items SET color_index = ?
        WHERE secret = 1 AND color_index != ?
    ''', (GACHA_SECRET_COLOR_INDEX, GACHA_SECRET_COLOR_INDEX))
    c.execute('''
        UPDATE player_selection SET color_index = ?
        WHERE secret = 1 AND color_index != ?
    ''', (GACHA_SECRET_COLOR_INDEX, GACHA_SECRET_COLOR_INDEX))
    conn.commit()
    conn.close()

def write_player_to_db(uid, x, y):
    conn = sqlite3.connect('players.db')
    c = conn.cursor()
    c.execute('''
        INSERT OR REPLACE INTO players (uid, x, y) VALUES (?, ?, ?)
    ''', (uid, x, y))
    conn.commit()
    conn.close()

def add_items_to_db(uid, items):
    if not items:
        return
    conn = sqlite3.connect('players.db')
    c = conn.cursor()
    rows = [(uid, item['shape'], item['color_index'], int(item.get('secret', False))) for item in items]
    c.executemany('''
        INSERT OR IGNORE INTO player_items (uid, shape, color_index, secret) VALUES (?, ?, ?, ?)
    ''', rows)
    conn.commit()
    conn.close()

def load_player_items(uid):
    conn = sqlite3.connect('players.db')
    c = conn.cursor()
    c.execute('''
        SELECT shape, color_index, secret FROM player_items WHERE uid = ?
    ''', (uid,))
    rows = c.fetchall()
    conn.close()
    return [
        {'shape': shape, 'color_index': color_index, 'secret': bool(secret)}
        for shape, color_index, secret in rows
    ]

def set_player_selection(uid, shape, color_index, secret):
    conn = sqlite3.connect('players.db')
    c = conn.cursor()
    c.execute('''
        INSERT OR REPLACE INTO player_selection (uid, shape, color_index, secret) VALUES (?, ?, ?, ?)
    ''', (uid, shape, color_index, int(secret)))
    conn.commit()
    conn.close()

def load_player_selection(uid):
    conn = sqlite3.connect('players.db')
    c = conn.cursor()
    c.execute('''
        SELECT shape, color_index, secret FROM player_selection WHERE uid = ?
    ''', (uid,))
    row = c.fetchone()
    conn.close()
    if not row:
        return None
    return {'shape': row[0], 'color_index': row[1], 'secret': bool(row[2])}

def generate_uid():
    return uuid.uuid4().hex[:8].upper()

def ensure_player(players, uid):
    if uid not in players:
        players[uid] = {
            'x': STARTING_POS[0],
            'y': STARTING_POS[1],
            'uid': uid,
            'color': PLAYER_COLOR,
            'addr': None,
            'last_seen': time.time(),
        }
        write_player_to_db(uid, players[uid]['x'], players[uid]['y'])

def clamp_position(player):
    player['x'] = max(0, min(WINDOW_WIDTH - PLAYER_SIZE, player['x']))
    player['y'] = max(0, min(WINDOW_HEIGHT - PLAYER_SIZE, player['y']))

def serialize_players(players):
    return [
        {
            'uid': p['uid'],
            'x': p['x'],
            'y': p['y'],
            'color': p['color'],
            'selected_item': load_player_selection(p['uid']),
        }
        for p in players.values()
    ]

def handle_init(message, addr, players):
    uid = message.get('uid')
    if not uid:
        uid = generate_uid()
        while uid in players:
            uid = generate_uid()
    ensure_player(players, uid)
    players[uid]['addr'] = addr
    players[uid]['last_seen'] = time.time()
    unlocked = load_player_items(uid)
    selected = load_player_selection(uid)
    response = {
        'type': 'init',
        'uid': uid,
        'width': WINDOW_WIDTH,
        'height': WINDOW_HEIGHT,
        'players': serialize_players(players),
        'unlocked': unlocked,
        'selected_item': selected,
    }
    return response, f"Init request from {addr}, uid={uid}"

def handle_input(message, addr, players):
    uid = message.get('uid')
    if not uid:
        return None
    ensure_player(players, uid)
    players[uid]['addr'] = addr
    players[uid]['last_seen'] = time.time()

    input_data = message.get('input', {})
    if input_data.get('up'):
        players[uid]['y'] -= PLAYER_SPEED
    if input_data.get('down'):
        players[uid]['y'] += PLAYER_SPEED
    if input_data.get('left'):
        players[uid]['x'] -= PLAYER_SPEED
    if input_data.get('right'):
        players[uid]['x'] += PLAYER_SPEED

    clamp_position(players[uid])
    write_player_to_db(uid, players[uid]['x'], players[uid]['y'])

    return {
        'type': 'state',
        'players': serialize_players(players),
    }

def handle_pong(message, addr, players):
    uid = message.get('uid')
    if not uid or uid not in players:
        return None
    players[uid]['addr'] = addr
    players[uid]['last_seen'] = time.time()
    return None

def generate_gacha_items(count):
    items = []
    for _ in range(count):
        secret = random.random() < GACHA_SECRET_CHANCE
        color_index = (
            GACHA_SECRET_COLOR_INDEX if secret else random.randrange(GACHA_COLOR_COUNT)
        )
        items.append(
            {
                'shape': random.choice(GACHA_SHAPES),
                'color_index': color_index,
                'secret': secret,
            }
        )
    return items

def handle_gacha_roll(message, addr, players):
    uid = message.get('uid')
    if not uid:
        return None
    ensure_player(players, uid)
    players[uid]['last_seen'] = time.time()
    count = message.get('count', 1)
    if count not in (1, 10):
        count = 1
    items = generate_gacha_items(count)
    add_items_to_db(uid, items)
    unlocked = load_player_items(uid)
    return {
        'type': 'gacha_result',
        'items': items,
        'unlocked': unlocked,
    }

def handle_select_item(message, addr, players):
    uid = message.get('uid')
    shape = message.get('shape')
    color_index = message.get('color_index')
    secret = bool(message.get('secret', False))
    if not uid or shape not in GACHA_SHAPES or not isinstance(color_index, int):
        return None
    if secret:
        color_index = GACHA_SECRET_COLOR_INDEX
    ensure_player(players, uid)
    players[uid]['last_seen'] = time.time()
    set_player_selection(uid, shape, color_index, secret)
    return {
        'type': 'select_ack',
        'selected_item': {'shape': shape, 'color_index': color_index, 'secret': secret},
    }

def process_message(message, addr, players):
    if not isinstance(message, dict):
        return None, None
    if message.get('type') == 'init':
        response, log_line = handle_init(message, addr, players)
        return response, log_line
    if message.get('type') == 'input':
        response = handle_input(message, addr, players)
        return response, None
    if message.get('type') == 'pong':
        handle_pong(message, addr, players)
        return None, None
    if message.get('type') == 'gacha_roll':
        response = handle_gacha_roll(message, addr, players)
        return response, None
    if message.get('type') == 'select_item':
        response = handle_select_item(message, addr, players)
        return response, None
    return None, f"Received message from {message.get('uid', addr)}"

def prune_inactive(players, players_lock):
    while True:
        time.sleep(PING_INTERVAL)
        now = time.time()
        with players_lock:
            stale_uids = [
                uid for uid, player in players.items()
                if now - player.get('last_seen', now) > INACTIVE_TIMEOUT
            ]
            for uid in stale_uids:
                players.pop(uid, None)


class GameRequestHandler(socketserver.StreamRequestHandler):
    def handle(self):
        while True:
            line = self.rfile.readline()
            if not line:
                break
            try:
                message = json.loads(line.decode())
            except json.JSONDecodeError:
                continue
            with self.server.players_lock:
                response, log_line = process_message(
                    message,
                    self.client_address,
                    self.server.players,
                )
            if response is not None:
                self.wfile.write((json.dumps(response) + "\n").encode())
                self.wfile.flush()
            if log_line:
                print(log_line)


class ThreadedTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True


def run_server(host='localhost', port=12345):
    players_db_setup()
    players = {}
    players_lock = threading.Lock()

    cleanup_thread = threading.Thread(
        target=prune_inactive,
        args=(players, players_lock),
        daemon=True,
    )
    cleanup_thread.start()

    with ThreadedTCPServer((host, port), GameRequestHandler) as server:
        server.players = players
        server.players_lock = players_lock
        server.serve_forever(poll_interval=0.1)

if __name__ == "__main__":
    run_server()

import socket, json, time
import uuid
import sqlite3
import random


WINDOW_WIDTH = 960
WINDOW_HEIGHT = 640
STARTING_POS = (WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2)
PLAYER_SIZE = 40
PLAYER_SPEED = 5
PING_INTERVAL = 1.0
INACTIVE_TIMEOUT = 3.0
PLAYER_COLORS = [
    (239, 71, 111),
    (255, 209, 102),
    (6, 214, 160),
    (17, 138, 178),
    (131, 56, 236),
]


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

def generate_uid():
    return uuid.uuid4().hex[:8].upper()

def ensure_player(players, uid):
    if uid not in players:
        players[uid] = {
            'x': STARTING_POS[0],
            'y': STARTING_POS[1],
            'uid': uid,
            'color': random.choice(PLAYER_COLORS),
            'addr': None,
            'last_seen': time.time(),
        }
        write_player_to_db(uid, players[uid]['x'], players[uid]['y'])

def clamp_position(player):
    player['x'] = max(0, min(WINDOW_WIDTH - PLAYER_SIZE, player['x']))
    player['y'] = max(0, min(WINDOW_HEIGHT - PLAYER_SIZE, player['y']))

def serialize_players(players):
    return [
        {'uid': p['uid'], 'x': p['x'], 'y': p['y'], 'color': p['color']}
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
    response = {
        'type': 'init',
        'uid': uid,
        'width': WINDOW_WIDTH,
        'height': WINDOW_HEIGHT,
        'players': serialize_players(players),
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
    return None, f"Received message from {message.get('uid', addr)}"

def ping_and_prune(sock, players, last_ping_time):
    now = time.time()
    if now - last_ping_time >= PING_INTERVAL:
        for player in players.values():
            if player.get('addr'):
                ping = {'type': 'ping'}
                sock.sendto(json.dumps(ping).encode(), player['addr'])
        last_ping_time = now

    stale_uids = [
        uid for uid, player in players.items()
        if now - player.get('last_seen', now) > INACTIVE_TIMEOUT
    ]
    for uid in stale_uids:
        players.pop(uid, None)
    return last_ping_time

def run_server(host='localhost', port=12345):
    players_db_setup()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((host, port))
    sock.setblocking(False)

    players = {}
    last_ping_time = time.time()

    while True:
        try:
            data, addr = sock.recvfrom(1024)
            try:
                message = json.loads(data.decode())
            except json.JSONDecodeError:
                message = None

            response, log_line = process_message(message, addr, players)
            if response is not None:
                sock.sendto(json.dumps(response).encode(), addr)
            if log_line:
                print(log_line)
        except BlockingIOError:
            pass  # No data received, continue looping
        last_ping_time = ping_and_prune(sock, players, last_ping_time)
        time.sleep(0.01)

if __name__ == "__main__":
    run_server()

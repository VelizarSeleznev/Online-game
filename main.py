import socket, json, time

import pygame


SERVER_IP = 'localhost'
SERVER_PORT = 12345


def init_session(sock, existing_uid, retries=3):
    request = json.dumps({'type': 'init', 'uid': existing_uid}).encode()
    for attempt in range(1, retries + 1):
        sock.sendto(request, (SERVER_IP, SERVER_PORT))
        try:
            data, _ = sock.recvfrom(1024)
        except socket.timeout:
            if attempt == retries:
                raise
            continue
        payload = json.loads(data.decode())
        if payload.get('type') != 'init':
            raise RuntimeError("Unexpected init response from server")
        uid = payload['uid']
        with open('uid.txt', 'w') as f:
            f.write(uid)
        return uid, payload['width'], payload['height'], payload.get('players', [])
    raise RuntimeError("Init session failed without response")

def load_uid():
    try:
        with open('uid.txt', 'r') as f:
            uid = f.read().strip()
            print(f"Loaded UID from file: {uid}")
            return uid
    except FileNotFoundError:
        return None


class Player:
    def __init__(self, x, y, size, color):
        self.size = size
        self.x = x
        self.y = y
        self.color = color

    def draw(self, surface):
        pygame.draw.rect(surface, self.color, (self.x, self.y, self.size, self.size))

class GameClient:
    def __init__(self, host, port, timeout=2.0):
        self.host = host
        self.port = port
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(timeout)

    def init(self, existing_uid):
        return init_session(self.sock, existing_uid)

    def start_nonblocking(self):
        self.sock.setblocking(False)

    def send_input(self, uid, input_data):
        data = json.dumps({'type': 'input', 'input': input_data, 'uid': uid}).encode()
        self.sock.sendto(data, (self.host, self.port))

    def recv_messages(self):
        while True:
            try:
                data, _ = self.sock.recvfrom(1024)
            except BlockingIOError:
                break
            try:
                payload = json.loads(data.decode())
            except json.JSONDecodeError:
                continue
            yield payload

    def send_pong(self, uid):
        data = json.dumps({'type': 'pong', 'uid': uid}).encode()
        self.sock.sendto(data, (self.host, self.port))

class Game:
    def __init__(self, screen_width, screen_height, square_size=40):
        self.screen_width = screen_width
        self.screen_height = screen_height
        self.square_size = square_size
        self.players = {}

    def load_players(self, players_data):
        for p in players_data:
            self.players[p['uid']] = Player(
                p['x'], p['y'], self.square_size, tuple(p['color'])
            )

    def apply_state(self, players_data):
        active_uids = {p['uid'] for p in players_data}
        for uid in list(self.players.keys()):
            if uid not in active_uids:
                self.players.pop(uid, None)
        for p in players_data:
            if p['uid'] not in self.players:
                self.players[p['uid']] = Player(
                    p['x'], p['y'], self.square_size, tuple(p['color'])
                )
            else:
                self.players[p['uid']].x = p['x']
                self.players[p['uid']].y = p['y']
                self.players[p['uid']].color = tuple(p['color'])

    def draw(self, screen):
        screen.fill((30, 30, 30))
        for player in self.players.values():
            player.draw(screen)

def main():
    pygame.init()
    client = GameClient(SERVER_IP, SERVER_PORT, timeout=2.0)

    last_send = 0.0
    uid = load_uid()
    uid, screen_width, screen_height, players_data = client.init(uid)
    client.start_nonblocking()

    try:
        screen = pygame.display.set_mode((screen_width, screen_height))
        pygame.display.set_caption("WASD Square")
        clock = pygame.time.Clock()

        game = Game(screen_width, screen_height, square_size=40)
        game.load_players(players_data)

        running = True
        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False

            keys = pygame.key.get_pressed()
            input_data = {
                'up': keys[pygame.K_w],
                'down': keys[pygame.K_s],
                'left': keys[pygame.K_a],
                'right': keys[pygame.K_d],
            }
            now = time.time()
            if now - last_send > 1/30:
                client.send_input(uid, input_data)
                last_send = now

            for payload in client.recv_messages():
                if payload.get('type') == 'state':
                    game.apply_state(payload.get('players', []))
                elif payload.get('type') == 'ping':
                    client.send_pong(uid)

            game.draw(screen)
            pygame.display.flip()
            clock.tick(60)
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()

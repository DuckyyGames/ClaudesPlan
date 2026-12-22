"""Shows the song playing in Claude Rain on your Discord profile.

Run "py discord_rpc.py" with Discord open. It opens the visualizer; close this window to stop.
"""
import json, os, struct, sys, threading, webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

CLIENT_ID = '1584726667694178476'  # Application ID from https://discord.com/developers/applications (not a secret)
LOGO = 'https://duckyygames.github.io/ClaudesPlan/claude.png'  # Discord downloads this, so it has to be online
ORIGIN = 'http://127.0.0.1:8777'
PIPE = r'\\.\pipe\discord-ipc-0'  # shortcut: Windows only, use the discord-ipc-0 Unix socket to support Mac/Linux

pipe = None
lock = threading.Lock()


def exchange(op, payload):
    data = json.dumps(payload).encode()
    pipe.write(struct.pack('<II', op, len(data)) + data)
    size = struct.unpack('<II', pipe.read(8))[1]
    reply = json.loads(pipe.read(size))
    if 'code' in reply or reply.get('evt') == 'ERROR':
        raise ValueError(reply.get('message') or reply['data']['message'])


def activity(song):
    if not song:
        return None
    times = {k: int(song[k]) for k in ('start', 'end') if song.get(k)}
    # type 2 is "Listening to"; Discord rejects details outside 2-128 characters.
    return {'type': 2, 'details': song['title'][:128].ljust(2, '\u200b'), 'timestamps': times,
            'assets': {'large_image': LOGO, 'large_text': 'Claude Rain'}}


def show(song):
    global pipe
    with lock:
        for retry in (True, False):  # the second try reconnects if Discord was restarted
            try:
                if not pipe:
                    pipe = open(PIPE, 'r+b', buffering=0)
                    exchange(0, {'v': 1, 'client_id': CLIENT_ID})
                exchange(1, {'cmd': 'SET_ACTIVITY', 'nonce': os.urandom(8).hex(),
                             'args': {'pid': os.getpid(), 'activity': activity(song)}})
                print('Showing:', song['title'] if song else '(nothing)')
                return
            except (OSError, ValueError, struct.error) as e:
                if pipe:
                    pipe.close()
                pipe = None
                if not retry:
                    print('Discord is not reachable. Is it open?' if isinstance(e, FileNotFoundError) else f'Discord error: {e}')


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args):
        super().__init__(*args, directory=Path(__file__).parent)

    def do_POST(self):
        # Other websites can also send requests to this port, so only accept our own page.
        if self.path != '/presence' or self.headers['Origin'] != ORIGIN:
            return self.send_error(403)
        show(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


if __name__ == '__main__':
    if '--test' in sys.argv:
        assert activity(None) is None
        assert len(activity({'title': 'x'})['details']) == 2 and len(activity({'title': 'x' * 200})['details']) == 128
        assert activity({'title': 'Song', 'start': 1.5, 'end': None})['timestamps'] == {'start': 1}
        sys.exit(print('self-check passed'))
    if not CLIENT_ID:
        sys.exit('Paste your Discord Application ID into CLIENT_ID at the top of discord_rpc.py first.')
    server = ThreadingHTTPServer(('127.0.0.1', 8777), Handler)
    print(f'Claude Rain is running at {ORIGIN}. Close this window to stop.')
    webbrowser.open(ORIGIN)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass

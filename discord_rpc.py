"""Shows the song playing in Claude Rain on your Discord profile.

Run "py discord_rpc.py" with Discord open. It opens the visualizer's website; close this window to stop.
"""
import json, os, struct, sys, threading, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CLIENT_ID = '1584726667694178476'  # Application ID from https://discord.com/developers/applications (not a secret)
ORIGIN = 'https://duckyygames.github.io'
SITE = ORIGIN + '/ClaudesPlan/'
PIPE = r'\\.\pipe\discord-ipc-0'  # shortcut: Windows only, use the discord-ipc-0 Unix socket to support Mac/Linux

SILENCE = 40  # seconds without a check-in (the page sends one every 15) before the status is cleared

pipe = None
last_message = ''
clear_timer = threading.Timer(0, lambda: None)
lock = threading.Lock()


def exchange(op, payload):
    data = json.dumps(payload).encode()
    pipe.write(struct.pack('<II', op, len(data)) + data)
    size = struct.unpack('<II', pipe.read(8))[1]
    reply = json.loads(pipe.read(size))
    if 'code' in reply or reply.get('evt') == 'ERROR':
        raise ValueError(reply.get('message') or reply['data']['message'])


def say(message):
    global last_message
    if message != last_message:
        print(message)
    last_message = message


def activity(song):
    if not song:
        return None
    times = {k: int(song[k]) for k in ('start', 'end') if song.get(k)}
    # type 2 is "Listening to"; Discord rejects text outside 2-128 characters.
    return {'type': 2, 'details': 'Vibecode Maxing', 'state': song['title'][:128].ljust(2, '\u200b'),
            'timestamps': times, 'assets': {'large_image': SITE + 'claude.png'}}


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
                say(f"Showing: {song['title'] if song else '(nothing)'}")
                return
            except (OSError, ValueError, struct.error) as e:
                if pipe:
                    pipe.close()
                pipe = None
                if not retry:
                    say('Discord is not reachable. Is it open?' if isinstance(e, FileNotFoundError) else f'Discord error: {e}')


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        global clear_timer
        # Other websites can also send requests to this port, so only accept our own page.
        if self.path != '/presence' or self.headers['Origin'] != ORIGIN:
            return self.send_error(403)
        song = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        clear_timer.cancel()
        if song:
            clear_timer = threading.Timer(SILENCE, show, [None])
            clear_timer.daemon = True
            clear_timer.start()
        show(song)
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


if __name__ == '__main__':
    if '--test' in sys.argv:
        assert activity(None) is None
        assert len(activity({'title': 'x'})['state']) == 2 and len(activity({'title': 'x' * 200})['state']) == 128
        assert activity({'title': 'Song', 'start': 1.5, 'end': None})['timestamps'] == {'start': 1}
        sys.exit(print('self-check passed'))
    if not CLIENT_ID:
        sys.exit('Paste your Discord Application ID into CLIENT_ID at the top of discord_rpc.py first.')
    server = ThreadingHTTPServer(('127.0.0.1', 8777), Handler)
    print(f'Ready. Play a song at {SITE} and keep this window open.')
    webbrowser.open(SITE + '#discord')  # turns the status on for this browser
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass

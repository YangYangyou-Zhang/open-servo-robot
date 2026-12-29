"""Run with python desktop.py [--simulate]. No serial device opens by default."""
import argparse
import os
import sys
import threading
import time
from pathlib import Path

from flask import Flask, request, send_file
from serial import Serial
from serial.tools.list_ports import comports

# Each desktop folder ships its own modules and page. Only the default
# recording location differs between a checkout and a standalone copy.
HERE = Path(__file__).resolve().parent
IN_REPO = HERE.parent.name == 'src' and (HERE.parent.parent / 'tools/build.py').is_file()
ROOT = HERE.parent.parent if IN_REPO else HERE
PAGE = HERE / 'index.html'
sys.path.insert(0, str(HERE))

from action_core import Player
from controller import Controller, FileReply, WaitReply, Preparing, error_reply
from LX225BusServo_mi import LX225BusServo
from sim_uart import SimUART


class Desktop:
    def __init__(self, directory, simulate=False, sync_group=()):
        self.lock = threading.RLock()
        self.exit = threading.Event()
        self.wake = threading.Event()
        self.sync_group = sync_group
        self.api = Controller('py', os.path.abspath(directory))
        self.api.ports = self.port_names
        self.api.port_details = self.port_records
        self.api.connect = self.connect
        if simulate:
            self.connect('SIM', 115200)
        self.worker = threading.Thread(target=self.loop, daemon=True, name='servo-player')
        self.worker.start()

    def port_records(self):
        records = []
        for p in comports():
            description = (getattr(p, 'description', '') or '').strip()
            suffix = ' (%s)' % p.device
            if description.endswith(suffix):
                description = description[:-len(suffix)].strip()
            records.append(dict(device=p.device, description=description))
        return records

    def port_names(self):
        return [p['device'] for p in self.port_records()]

    def connect(self, port, baud):
        api = self.api
        if port != 'SIM' and port not in api.ports():
            raise ValueError('请选择本机可用串口')
        old = api.player
        if old.bus:
            # A disconnected adapter can leave a failed stop on the old player.
            # Explicit reconnect must discard that handle instead of blocking.
            old.stop()
            if not api.simulated:
                try:
                    old.bus.uart.close()
                except Exception:
                    pass
        api.player = Player()
        api._reset_control()
        api._invalidate()
        api.upload_token = None
        api.port, api.ids, api.simulated = '', [], False
        sim = port == 'SIM'
        uart = SimUART() if sim else Serial(port, baud, timeout=0, write_timeout=0.1)
        api.player = Player(LX225BusServo(uart, 0 if sim else 0.001), self.sync_group)
        api.port, api.baudrate, api.simulated = port, baud, sim

    def loop(self):
        while not self.exit.is_set():
            with self.lock:
                player = self.api.player
                player.tick()
                playing = player.state == 'playing'
                deadline = player.deadline
            if playing:
                # Event.wait(0.001) can cost a whole Windows clock tick per
                # servo. Yield between writes and sleep only for timed phases.
                left = 0 if deadline is None else max(0, deadline - player.now())
                time.sleep(min(left, 4) / 1000)
            else:
                self.wake.wait(0.02)
                self.wake.clear()

    def close(self):
        self.exit.set()
        self.wake.set()
        self.worker.join(2)
        with self.lock:
            self.api.player.stop()
            if self.api.player.bus and not self.api.simulated:
                self.api.player.bus.uart.close()


def create_app(directory=None, simulate=False, sync_group=()):
    app = Flask(__name__, static_folder=None)
    app.config['MAX_CONTENT_LENGTH'] = 16 * 1024
    runtime = Desktop(directory or ROOT / 'actions', simulate, sync_group)
    app.extensions['servo'] = runtime

    @app.get('/')
    def index():
        return send_file(PAGE, max_age=0)

    @app.route('/<path:path>', methods=['GET', 'POST'])
    def handle(path):
        if request.method == 'HEAD' or request.headers.get('Sec-Fetch-Site') == 'cross-site':
            return {'error': '请在本机控制页面操作'}, 403
        body = request.get_data(cache=False)
        with runtime.lock:
            result, status = runtime.api.dispatch(path, request.method, request.args,
                                                  body, request.content_type or '')
            runtime.wake.set()
            if isinstance(result, FileReply):
                return send_file(result.path, as_attachment=True, mimetype='application/json')
        if isinstance(result, Preparing):
            pending = result
            try:
                while True:
                    with runtime.lock:
                        result = pending.step()
                    if result is not None:
                        runtime.wake.set()
                        break
                    if pending.count % 16 == 0:
                        time.sleep(0)
            except Exception as exc:
                return error_reply(exc)
        if isinstance(result, WaitReply):
            while result.job['state'] == 'playing':
                time.sleep(0.02)
            return result.result()
        if path == 'export_sequence' and status == 200:
            return result, status, {'Content-Disposition': 'attachment; filename="actions.json"'}
        return result, status

    @app.errorhandler(413)
    def too_large(_):
        return {'error': '单个请求超过 16 KiB，请使用分块上传'}, 413

    @app.after_request
    def cache_control(response):
        response.headers['Cache-Control'] = 'no-store'
        return response

    return app


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='OpenServoRobot v0.2')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', default=5000, type=int)
    parser.add_argument('--simulate', action='store_true')
    parser.add_argument('--open', action='store_true', help='open the local web UI')
    parser.add_argument('--directory', default=str(ROOT / 'actions'))
    parser.add_argument('--sync-ids', default='', help='exclusive bus group, e.g. 1,2,3')
    args = parser.parse_args()
    ids = tuple(int(i) for i in args.sync_ids.split(',') if i)
    server = create_app(args.directory, args.simulate, ids)
    try:
        from werkzeug.serving import make_server
        http = make_server(args.host, args.port, server, threaded=True)
        addr = '127.0.0.1' if args.host == '0.0.0.0' else args.host
        url = 'http://%s:%d/' % (addr, http.server_port)
        print('OpenServoRobot v0.2', url, flush=True)
        if args.open:
            import webbrowser
            webbrowser.open(url)
        http.serve_forever()
    finally:
        server.extensions['servo'].close()

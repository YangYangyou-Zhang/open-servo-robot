"""MicroPython entry point. Boot from the packaged board directory."""
import asyncio
import gc
import os
import time
import board_config as cfg
from microdot import Microdot, Request, send_file, urldecode
from controller import Controller, WaitReply, FileReply, Preparing, error_reply
from LX225BusServo_mi import LX225BusServo


def network_up():
    import network
    sta = network.WLAN(network.STA_IF)
    ap = network.WLAN(network.AP_IF)
    if cfg.STA_SSID:
        sta.active(True)
        try:
            sta.connect(cfg.STA_SSID, cfg.STA_PASSWORD)
            for _ in range(40):
                if sta.isconnected():
                    ap.active(False)
                    return sta.ifconfig()[0]
                time.sleep_ms(250)
        except OSError:
            pass
    sta.active(False)
    key = cfg.AP_PASSWORD
    if not key:
        try:
            with open('.ap-key') as f:
                key = f.read().strip()
        except OSError:
            import binascii
            key = binascii.hexlify(os.urandom(8)).decode()
            with open('.ap-key', 'w') as f:
                f.write(key)
    if not 8 <= len(key) <= 63:
        raise ValueError('AP password must be 8..63 characters')
    ap.active(True)
    try:
        ap.config(essid=cfg.AP_SSID, password=key, authmode=3)
    except Exception:
        ap.active(False)
        raise
    print('AP', cfg.AP_SSID, 'password', key)
    return ap.ifconfig()[0]


def make_bus():
    if cfg.SIMULATE:
        from sim_uart import SimUART
        uart = SimUART()
    else:
        from machine import UART
        uart = UART(cfg.UART_PORT, baudrate=cfg.BAUDRATE, tx=cfg.UART_TX,
                    rx=cfg.UART_RX, timeout=1, timeout_char=1)
    return LX225BusServo(uart, 0 if cfg.SIMULATE else 0.001)


def make_controller():
    return Controller('mpy', 'actions', make_bus(), 'UART%d' % cfg.UART_PORT,
                      cfg.BAUDRATE, cfg.SIMULATE, '.', cfg.SYNC_IDS, cfg.MAX_FILE_BYTES)


def make_app(api):
    app = Microdot()
    Request.max_content_length = Request.max_body_length = 16384

    @app.get('/')
    async def home(request):
        return send_file('index.html', content_type='text/html; charset=utf-8', max_age=0)

    @app.route('/<path:path>', methods=['GET', 'POST'])
    async def handle(request, path):
        if request.method == 'HEAD' or request.headers.get('Sec-Fetch-Site') == 'cross-site':
            return {'error': '请在本机控制页面操作'}, 403
        result, status = api.dispatch(urldecode(path.replace('+', '%2B')), request.method,
                                      request.args, request.body, request.content_type or '')
        if isinstance(result, FileReply):
            return send_file(result.path, content_type='application/json', max_age=0)
        if isinstance(result, Preparing):
            pending = result
            try:
                last_yield = time.ticks_ms()
                while True:
                    result = pending.step()
                    if result is not None:
                        break
                    # Bound each validation slice without paying a scheduler
                    # tick for every short frame on small ESP32 variants.
                    if time.ticks_diff(time.ticks_ms(), last_yield) >= 24:
                        await asyncio.sleep_ms(1)
                        last_yield = time.ticks_ms()
            except Exception as exc:
                return error_reply(exc)
            finally:
                pending.abort()
        if isinstance(result, WaitReply):
            while result.job['state'] == 'playing':
                await asyncio.sleep_ms(20)
            result, status = result.result()
        return result, status, {'Cache-Control': 'no-store'}

    @app.errorhandler(413)
    async def too_large(request):
        return {'error': '单个请求超过 16 KiB，请使用分块上传'}, 413
    return app


async def drive(api):
    while True:
        player = api.player
        player.tick()
        if player.state == 'playing' and player.phase not in ('run', 'hold'):
            await asyncio.sleep_ms(0)
        else:
            await asyncio.sleep_ms(2 if player.state == 'playing' else 10)


async def serve(api, port):
    app = make_app(api)
    worker = asyncio.create_task(drive(api))
    gc.collect()
    print('Free heap', gc.mem_free(), 'bus', 'SIM' if api.simulated else api.port)
    try:
        await app.start_server(host='0.0.0.0', port=port)
    finally:
        worker.cancel()
        api.player.stop()


if __name__ == '__main__':
    address = network_up()
    print('OpenServoRobot http://%s:%d/' % (address, cfg.HTTP_PORT))
    asyncio.run(serve(make_controller(), cfg.HTTP_PORT))

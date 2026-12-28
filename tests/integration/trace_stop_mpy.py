"""Run in RAM with mpremote on a spare board. No physical bus is opened."""
import asyncio
import time
import main

if not main.cfg.SIMULATE:
    raise RuntimeError('Simulator only')
api = main.make_controller()
uart = api.player.bus.uart
write = uart.write
dispatch = api.dispatch
started = elapsed = None


def timed_write(packet):
    global elapsed
    if started is not None and elapsed is None and packet[4] == 29 and packet[5] == 1 and packet[7] == packet[8] == 0:
        elapsed = time.ticks_diff(time.ticks_us(), started)
    return write(packet)


def timed_dispatch(path, *args):
    global started, elapsed
    if path == 'api/stop':
        elapsed = None
        started = time.ticks_us()
        try:
            response, code = dispatch(path, *args)
            response['first_zero_us'] = elapsed
            return response, code
        finally:
            started = None
    return dispatch(path, *args)


uart.write = timed_write
api.dispatch = timed_dispatch
main.network_up()
asyncio.run(main.serve(api, main.cfg.HTTP_PORT))

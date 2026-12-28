"""Read only. Stop the web service before opening the same serial device."""
import sys
from LX225BusServo_mi import LX225BusServo, integer


def scan(bus, start=1, end=31):
    integer(start, 0, 253, 'start')
    integer(end, start, 253, 'end')
    print('ID position mode speed_setpoint locked voltage_mV temp_C')
    count = 0
    for sid in range(start, end + 1):
        if bus.get_servo_id(sid) != sid:
            continue
        count += 1
        mode, speed = bus.get_mode(sid) or (None, None)
        print(sid, bus.read_angle(sid), mode, speed, bus.is_locked(sid),
              bus.get_vin(sid), bus.get_temp(sid))
    print('Found', count, 'in', start, '..', end)
    return count


def run():
    if sys.implementation.name == 'micropython':
        from main import make_bus, cfg
        print('SIM' if cfg.SIMULATE else 'UART%d' % cfg.UART_PORT, cfg.BAUDRATE)
        bus = make_bus()
        try:
            scan(bus)
        finally:
            if not cfg.SIMULATE:
                bus.uart.deinit()
    else:
        import argparse
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument('--port', default='SIM', help='default SIM, e.g. COM3 or /dev/ttyUSB0')
        parser.add_argument('--baudrate', type=int, default=115200)
        parser.add_argument('--start', type=int, default=1)
        parser.add_argument('--end', type=int, default=31)
        args = parser.parse_args()
        print(args.port, args.baudrate)
        if args.port == 'SIM':
            from sim_uart import SimUART
            scan(LX225BusServo(SimUART(), 0), args.start, args.end)
        else:
            from serial import Serial
            with Serial(args.port, args.baudrate, timeout=0, write_timeout=0.1) as uart:
                scan(LX225BusServo(uart), args.start, args.end)


if __name__ == '__main__':
    run()

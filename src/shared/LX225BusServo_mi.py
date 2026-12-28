"""LX-225 half-duplex UART. The caller serializes all transactions."""
import time

try:
    from time import ticks_ms, ticks_diff, ticks_add, sleep_us
except ImportError:
    def ticks_ms():
        # Python 3.12 on Windows can quantize monotonic() to ~15.6 ms.
        return time.perf_counter_ns() // 1000000

    def ticks_add(t, ms):
        return t + ms

    def ticks_diff(a, b):
        return a - b

    def sleep_us(us):
        time.sleep(us / 1000000)


def integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError('%s 应为 %d 到 %d 的整数' % (label, low, high))
    return value


def word(value):
    return (value & 255, (value >> 8) & 255)


def signed(lo, hi):
    return lo + (hi << 8) - (65536 if hi & 128 else 0)


def packet(sid, cmd, args=()):
    raw = bytearray((85, 85, sid, len(args) + 3, cmd))
    raw.extend(bytes(args))
    raw.append(~sum(raw[2:]) & 255)
    return raw


class LX225BusServo:
    def __init__(self, uart, sys_time_sleep=0.001, timeout_ms=12):
        self.uart = uart
        self.timeout_ms = timeout_ms
        self.gap_us = int(sys_time_sleep * 1000000)

    @staticmethod
    def check_sum(data):
        return ~sum(data) & 255

    def _waiting(self):
        if hasattr(self.uart, 'any'):
            return self.uart.any()
        return self.uart.in_waiting

    def _exchange(self, sid, cmd, args=(), count=0):
        integer(sid, 0, 254, 'ID')
        if sid == 254 and count and cmd != 14:
            raise ValueError('读取状态必须指定单个 ID')
        frame = packet(sid, cmd, args)
        # Drain previous write echoes without waiting for a non-existent ACK.
        for _ in range(4):
            n = self._waiting()
            if not n:
                break
            self.uart.read(min(n, 64))
        if self.uart.write(frame) != len(frame):
            raise OSError('串口写入不完整')
        if not count:
            if self.gap_us:
                sleep_us(self.gap_us)
            return True
        start = ticks_ms()
        buf = bytearray()
        while ticks_diff(ticks_ms(), start) < self.timeout_ms:
            n = self._waiting()
            chunk = self.uart.read(min(64, n)) if n else None
            if not chunk:
                sleep_us(150)
                continue
            buf.extend(chunk)
            while len(buf) >= 4:
                if buf[0] != 85 or buf[1] != 85 or buf[3] < 3 or buf[3] > 7:
                    buf = buf[1:]
                    continue
                size = buf[3] + 3
                if len(buf) < size:
                    break
                if (sum(buf[2:size]) & 255) != 255:
                    buf = buf[1:]
                    continue
                reply = buf[:size]
                buf = buf[size:]
                if reply == frame or reply[4] != cmd or size != count + 6:
                    continue
                if sid != 254 and reply[2] != sid:
                    continue
                if cmd == 14 and (reply[5] != reply[2] or reply[5] > 253):
                    continue
                return reply[5:-1]
        return None

    def get_servo_id(self, id=254):
        r = self._exchange(id, 14, count=1)
        return None if r is None else r[0]

    def rename_servo(self, id, new_id):
        return self._exchange(id, 13, (integer(new_id, 0, 253, '新 ID'),))

    def _position(self, id, cmd, angle, duration):
        integer(angle, 0, 1000, '位置')
        integer(duration, 0, 30000, '运动时间')
        return self._exchange(id, cmd, word(angle) + word(duration))

    def set_angle(self, id, angle=500, time=500):
        return self._position(id, 1, angle, time)

    def set_mission_angle(self, id, angle=500, time=500):
        return self._position(id, 7, angle, time)

    def get_mission_angle(self, id):
        r = self._exchange(id, 8, count=4)
        if r is None:
            return None
        return r[0] + (r[1] << 8), r[2] + (r[3] << 8)

    def mission_launch(self, id=254):
        return self._exchange(id, 11)

    def stop(self, id):
        return self._exchange(id, 12)

    def set_speed(self, id, speed=0, mode=1):
        integer(mode, 0, 1, '模式')
        integer(speed, -1000, 1000, '速度')
        if not mode and speed:
            raise ValueError('位置模式切换时速度必须为零')
        return self._exchange(id, 29, (mode, 0) + word(speed))

    def get_mode(self, id):
        r = self._exchange(id, 30, count=4)
        if r is None or r[0] > 1:
            return None
        return r[0], signed(r[2], r[3])

    def get_vin(self, id):
        r = self._exchange(id, 27, count=2)
        return None if r is None else r[0] + (r[1] << 8)

    def get_temp(self, id):
        r = self._exchange(id, 26, count=1)
        return None if r is None else r[0]

    def servo_off(self, id):
        return self._exchange(id, 31, (0,))

    def servo_on(self, id):
        return self._exchange(id, 31, (1,))

    def is_locked(self, id):
        r = self._exchange(id, 32, count=1)
        return None if r is None or r[0] > 1 else bool(r[0])

    def read_angle(self, id):
        r = self._exchange(id, 28, count=2)
        return None if r is None else signed(r[0], r[1])

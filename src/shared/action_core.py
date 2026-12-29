"""Cooperative player shared by the PC worker and the board's event loop."""
from LX225BusServo_mi import integer, ticks_ms, ticks_add, ticks_diff


class Busy(Exception):
    pass


def check_id(sid):
    return integer(sid, 0, 253, 'ID')


def check_ids(ids):
    if not isinstance(ids, list) or not ids:
        raise ValueError('请选择舵机')
    for sid in ids:
        check_id(sid)
    if len(set(ids)) != len(ids):
        raise ValueError('ID 重复')
    return ids


def validate(action, index=1):
    sid = '?'
    try:
        if not isinstance(action, dict):
            raise ValueError('动作应为对象')
        delay = integer(action.get('delay'), 0, 30000, '运动时间')
        hold = integer(action.get('hold_ms', 0), 0, 60000, '停留时间')
        items = action.get('servos')
        if not isinstance(items, list) or not items:
            raise ValueError('动作缺少舵机')
        seen = set()
        for item in items:
            if not isinstance(item, dict):
                raise ValueError('舵机数据格式错误')
            sid = check_id(item.get('id'))
            if sid in seen:
                raise ValueError('同一帧 ID 重复')
            seen.add(sid)
            mode = integer(item.get('mode', 0), 0, 1, '模式')
            if mode:
                if 'position' in item:
                    raise ValueError('速度模式请只填写 speed，不要填写 position')
                if integer(item.get('speed'), -1000, 1000, '速度 speed') and not delay:
                    raise ValueError('非零速度需要运行时间')
            else:
                integer(item.get('position'), 0, 1000, '位置 position')
            item['mode'] = mode
        return {'delay': delay, 'hold_ms': hold, 'servos': items}
    except ValueError as e:
        raise ValueError('第 %d 帧，ID %s，%s' % (index, sid, e))


class Player:
    def __init__(self, bus=None, sync_group=(), clock=ticks_ms):
        self.bus, self.sync_group, self.now = bus, sync_group, clock
        self.state, self.error = 'idle', None
        self.job = None
        self.frame = self.total = self.cycle = self.repeat = 0
        self.motors, self.moving = set(), set()
        self.jog_token = None
        self.closed_tokens = []
        self.deadline = None
        self.iterator = None
        self.manual = {}

    def idle(self):
        if self.state in ('playing', 'paused', 'jog'):
            raise Busy('正在执行，请先停止')
        if self.motors or self.moving:
            raise Busy('上次停止未确认，请检查接线并重新停止')

    def require(self):
        if self.bus is None:
            raise Busy('请先连接串口或模拟总线')

    def mode_of(self, sid):
        result = self.bus.get_mode(sid)
        if result is None:
            raise OSError('ID %d 模式读取失败' % sid)
        return result

    def ensure(self, sid, mode, reset=False):
        check_id(sid)
        integer(mode, 0, 1, '模式')
        current, speed = self.mode_of(sid)
        if current and (speed or reset or not mode):
            self.motors.add(sid)
            self._zero(sid)
        if current != mode:
            if mode:
                self.bus.stop(sid)
                self.manual.pop(sid, None)
            self.bus.set_speed(sid, 0, mode)
            read = self.mode_of(sid)
            if read[0] != mode or (mode and read[1]):
                raise OSError('ID %d 模式切换未确认' % sid)

    def position(self, sid, value, delay):
        self.idle()
        self.require()
        integer(value, 0, 1000, '位置')
        integer(delay, 0, 30000, '运动时间')
        self.ensure(sid, 0)
        if self.bus.is_locked(sid) is not True:
            raise ValueError('请先锁定该舵机再移动')
        self.manual[sid] = ticks_add(self.now(), delay + 100)
        self.bus.set_angle(sid, value, delay)

    def hold(self, sid):
        """Enable position torque at the measured angle instead of a stale target."""
        self.require()
        position = self.bus.read_angle(sid)
        if position is None:
            raise OSError('ID %d 未读到当前位置' % sid)
        self.bus.set_angle(sid, position, 0)
        self.bus.servo_on(sid)
        self.bus.set_angle(sid, position, 0)
        if self.bus.is_locked(sid) is not True:
            raise OSError('ID %d 锁定未确认' % sid)
        return position

    def move_and_lock(self, sid, position, delay):
        """Send the requested move first, then enable torque and confirm lock."""
        self.idle()
        self.require()
        integer(position, 0, 1000, '位置')
        integer(delay, 0, 30000, '运动时间')
        self.ensure(sid, 0)
        self.bus.set_angle(sid, position, delay)
        self.bus.servo_on(sid)
        if self.bus.is_locked(sid) is not True:
            raise OSError('ID %d 自动锁定未确认' % sid)
        self.manual[sid] = ticks_add(self.now(), delay + 100)

    def capture(self, data):
        self.idle()
        self.require()
        selected = data.get('servos')
        if not isinstance(selected, list) or not selected:
            raise ValueError('请选择要录制的舵机')
        items = []
        for entry in selected:
            if not isinstance(entry, dict):
                raise ValueError('无效的舵机选择')
            sid = check_id(entry.get('id'))
            mode = integer(entry.get('mode', 0), 0, 1, '模式')
            if self.mode_of(sid)[0] != mode:
                raise ValueError('ID %d 模式已变化，请刷新后重试' % sid)
            if self.bus.is_locked(sid) is not True:
                raise ValueError('请先锁定 ID %d 再录制' % sid)
            item = {'id': sid, 'mode': mode}
            if mode:
                item['speed'] = entry.get('speed')
            else:
                value = self.bus.read_angle(sid)
                if value is None:
                    raise OSError('ID %d 位置读取失败，未录制' % sid)
                item['position'] = value
            items.append(item)
        return validate({'delay': data.get('delay', 1000), 'hold_ms': data.get('hold_ms', 0), 'servos': items})

    def _zero(self, sid):
        self.bus.set_speed(sid, 0, 1)
        if self.mode_of(sid) != (1, 0):
            raise OSError('ID %d 未确认零速' % sid)
        self.motors.discard(sid)

    def _brake(self, positions=True):
        # Issue ALL stop writes before waiting for even one reply.
        failed = []
        for sid in self.motors:
            try:
                self.bus.set_speed(sid, 0, 1)
            except Exception:
                failed.append(sid)
        if positions:
            self.moving.update(self.manual)
            self.manual.clear()
            for sid in list(self.moving):
                try:
                    self.bus.stop(sid)
                    self.moving.discard(sid)
                except Exception:
                    failed.append(sid)
        for sid in list(self.motors):
            try:
                if sid not in failed and self.bus.get_mode(sid) == (1, 0):
                    self.motors.discard(sid)
                elif sid not in failed:
                    failed.append(sid)
            except Exception:
                failed.append(sid)
        return '停止未确认，检查供电和总线 ID %s' % failed if failed else None

    def _retire(self, token):
        if token and token not in self.closed_tokens:
            self.closed_tokens.append(token)
            if len(self.closed_tokens) > 24:
                self.closed_tokens.pop(0)

    def stop(self, error=None):
        self._retire(self.jog_token)
        self.jog_token = None
        iterator = self.iterator
        self.iterator = self.current = self.source = None
        warning = self._brake()
        if iterator is not None and hasattr(iterator, 'close'):
            try:
                iterator.close()
            except Exception:
                warning = warning or '无法关闭动作文件'
        self.error = warning or error
        self.state = 'error' if self.error else 'stopped'
        if self.job is not None and self.job['state'] == 'playing':
            self.job['state'] = self.state
            self.job['error'] = self.error

    def jog(self, data):
        self.require()
        sid = check_id(data.get('id'))
        token = data.get('token')
        seq = integer(data.get('seq'), 0, 2147483647, '序号')
        speed = integer(data.get('speed'), -1000, 1000, '速度')
        if not isinstance(token, str) or not 1 <= len(token) <= 100:
            raise ValueError('缺少按键标识')
        if token in self.closed_tokens:
            raise Busy('此次点动已结束')
        if self.state == 'jog':
            if token != self.jog_token or sid != self.jog_id or seq <= self.jog_seq:
                raise Busy('点动冲突或指令已过期')
            if ticks_diff(self.now(), self.deadline) >= 0:
                self.stop()
                raise Busy('点动已超时')
        else:
            self.idle()
            if self.bus.is_locked(sid) is not True:
                raise ValueError('请先锁定该舵机再点动')
            self.ensure(sid, 1, True)
            self.error = None
            self.state, self.jog_token, self.jog_id = 'jog', token, sid
        self.jog_seq = seq
        self.deadline = ticks_add(self.now(), 900)
        self.motors.add(sid)
        try:
            self.bus.set_speed(sid, speed)
        except Exception as e:
            self.stop(str(e))
            raise

    def end_jog(self, token):
        if not isinstance(token, str) or not 1 <= len(token) <= 100:
            raise ValueError('缺少按键标识')
        self._retire(token)
        if self.jog_token == token:
            self.stop()

    def start(self, source, count, repeat=1, sync=False):
        self.idle()
        self.require()
        if sync and not self.sync_group:
            raise ValueError('同步启动需要预先指定独占总线上的完整 ID 组')
        if not count:
            raise ValueError('空动作')
        self.repeat = integer(repeat, 1, 99, '循环次数')
        self.iterator = iter(source())
        self.total, self.cycle, self.frame = count, 1, 0
        self.source, self.sync, self.error = source, sync, None
        self.current = self.deadline = None
        self.state, self.phase = 'playing', 'next'
        self.job = {'state': self.state}
        return self.job

    def pause(self):
        if self.state != 'playing':
            raise Busy('当前没有正在执行的动作')
        self.remaining = None if self.deadline is None else max(0, ticks_diff(self.deadline, self.now()))
        warning = self._brake()
        if warning:
            self.stop(warning)
            raise OSError(warning)
        self.state = 'paused'

    def resume(self):
        if self.state != 'paused':
            raise Busy('没有暂停的动作')
        if self.phase == 'hold':
            self.deadline = ticks_add(self.now(), self.remaining)
        elif self.current is not None:
            if self.remaining == 0:
                self.phase = 'hold'
                self.deadline = ticks_add(self.now(), self.current['hold_ms'])
            else:
                if self.remaining is not None:
                    self.duration = self.remaining
                self.phase, self.index, self.deadline = 'prepare', 0, None
        self.state = 'playing'

    def _next(self):
        if self.frame == self.total:
            # Exhaust the generator to release the file even on a non-refcounting VM.
            try:
                next(self.iterator)
            except StopIteration:
                pass
            else:
                raise ValueError('播放时动作帧数改变')
            if self.cycle == self.repeat:
                self.state = self.job['state'] = 'done'
                self.iterator = self.source = self.current = None
                return
            self.cycle += 1
            self.frame = 0
            self.iterator = iter(self.source())
        self.current = next(self.iterator)
        self.frame += 1
        self.index, self.phase = 0, 'prepare'
        self.duration = self.current['delay']
        if self.sync:
            group = {s['id'] for s in self.current['servos'] if not s['mode']}
            if group != set(self.sync_group):
                raise ValueError('同步帧必须覆盖完整位置组')

    def _advance(self):
        if self.phase == 'next':
            self._next()
            return
        if self.phase in ('run', 'hold'):
            if ticks_diff(self.now(), self.deadline) < 0:
                return
            if self.phase == 'run':
                warning = self._brake(False)
                if warning:
                    raise OSError(warning)
                self.moving.clear()
                self.phase = 'hold'
                self.deadline = ticks_add(self.now(), self.current['hold_ms'])
            else:
                self.phase, self.deadline, self.current = 'next', None, None
            return
        items = self.current['servos']
        if self.index < len(items):
            servo = items[self.index]
            self.index += 1
            sid, mode = servo['id'], servo['mode']
            if self.phase == 'prepare':
                self.ensure(sid, mode)
                if self.bus.is_locked(sid) is not True:
                    raise ValueError('ID %d 未锁定或未响应' % sid)
            elif self.phase == 'position' and not mode:
                self.moving.add(sid)
                move = self.bus.set_mission_angle if self.sync else self.bus.set_angle
                move(sid, servo['position'], self.duration)
                if self.sync and self.bus.get_mission_angle(sid) != (servo['position'], self.duration):
                    raise OSError('ID %d 预载位置或时间未确认，取消同步启动' % sid)
            elif self.phase == 'speed' and mode:
                self.motors.add(sid)
                self.bus.set_speed(sid, servo['speed'])
            return
        self.index = 0
        if self.phase == 'prepare':
            self.phase = 'position'
        elif self.phase == 'position':
            if self.sync:
                self.bus.mission_launch()
            self.phase = 'speed'
        else:
            self.phase = 'run'
            self.deadline = ticks_add(self.now(), self.duration)

    def tick(self):
        try:
            if self.manual:
                for sid in list(self.manual):
                    if ticks_diff(self.now(), self.manual[sid]) >= 0:
                        del self.manual[sid]
            if self.state == 'jog' and ticks_diff(self.now(), self.deadline) >= 0:
                self.stop()
            elif self.state == 'playing':
                self._advance()
        except Exception as exc:
            self.stop(str(exc) or '播放数据不完整')

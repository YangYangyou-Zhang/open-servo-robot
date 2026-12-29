"""HTTP-independent operations. Serialize calls and player.tick() per bus."""
import gc
import json
import os
from action_core import Player, Busy, check_id, check_ids, validate, integer
from store import Store


class FileReply:
    def __init__(self, path):
        self.path = path


class Preparing:
    """Cancellable full-file check. Yield to the web server between frames."""
    def __init__(self, api, data, legacy=False, text=False, upload=False):
        self.api, self.data = api, data
        self.legacy, self.text = legacy, text
        self.count = 0
        self.cancelled = False
        p, store = api.player, api.store
        p.idle()
        if api.preflight:
            raise Busy('正在校验其他动作')
        self.upload = upload
        # Keep small validated sequences compact so playback doesn't have to
        # parse a pretty-printed file again between movements on the ESP.
        self.cache = None if upload or 'action' in data else []
        self.cache_size = 0
        if upload:
            self.iterator = store.check_upload(data['token'])
            api.preflight = self
            return
        p.require()
        if sum(k in data for k in ('action', 'name', 'token')) > 1:
            raise ValueError('一次只能播放一个来源')
        if 'action' in data:
            one = validate(data['action'])
            self.source = lambda: (one,)
            rows = self.source()
        elif 'name' in data:
            api._invalidate()
            self.source = store.frames
            rows = store.inspect(data['name'])
        else:
            if 'token' in data and (not api.active_token or api.active_token != data['token']):
                raise Busy('动作选择已改变，请重新加载')
            if api.draft is None and store.active is None:
                raise ValueError('请先加载有效动作')
            self.source = store.frames if api.draft is None else lambda: api.draft
            rows = self.source()
        self.iterator = iter(rows)
        api.preflight = self

    def step(self):
        try:
            if self.cancelled:
                raise Busy('已取消动作校验')
            try:
                frame = next(self.iterator)
            except StopIteration:
                api = self.api
                api.preflight = None
                if self.upload:
                    api.active_token = self.data['token']
                    return {'count': self.count, 'success': True, 'token': api.active_token}
                if self.cache:
                    self.source = lambda rows=self.cache: map(json.loads, rows)
                job = api.player.start(self.source, self.count, self.data.get('repeat', 1),
                                       self.data.get('sync') is True)
                return WaitReply(job, self.text) if self.legacy else api.status()
            if not self.upload and self.data.get('sync') is True:
                group = set(self.api.player.sync_group)
                if not group or set(s['id'] for s in frame['servos'] if not s['mode']) != group:
                    raise ValueError('所有同步帧均需覆盖指定的位置组')
            if self.cache is not None:
                try:
                    row = json.dumps(frame).encode()
                    self.cache_size += len(row) + 32
                    if self.cache_size <= 8192:
                        self.cache.append(row)
                    else:
                        self.cache = None
                except MemoryError:
                    self.cache = None
                    gc.collect()
            self.count += 1
        except Exception:
            self.abort()
            raise

    def abort(self):
        self.cache = None
        if self.api.preflight is self:
            self.api.preflight = None
            if hasattr(self.iterator, 'close'):
                self.iterator.close()


class WaitReply:
    def __init__(self, job, text=False):
        self.job, self.text = job, text

    def result(self):
        if self.job['state'] != 'done':
            return {'error': self.job.get('error') or '运行已中止'}, 409
        return ('执行完毕' if self.text else {'success': True}), 200


def body_file(raw, content_type):
    # Legacy browsers submit one file. New clients use bounded raw chunks.
    if 'multipart/form-data' not in content_type or 'boundary=' not in content_type:
        raise ValueError('需要上传动作文件')
    boundary = content_type.split('boundary=', 1)[1].split(';')[0].strip().strip('"').encode()
    head = raw.find(b'\r\n\r\n')
    if not boundary or head < 0 or head > 1024 or not raw.startswith(b'--' + boundary + b'\r\n'):
        raise ValueError('表单头无效')
    end = raw.find(b'\r\n--' + boundary + b'--', head + 4)
    part = raw[:head].split(b'filename="', 1)
    if end < 0 or len(part) != 2 or b'"' not in part[1]:
        raise ValueError('文件不完整')
    return part[1].split(b'"', 1)[0].decode(), raw[head+4:end]


def error_reply(exc):
    if isinstance(exc, Busy):
        code = 409
    elif isinstance(exc, MemoryError):
        gc.collect()
        return {'error': '内存不足，请减少单帧舵机数或分块上传'}, 507
    elif isinstance(exc, OSError):
        code = 404 if exc.args and exc.args[0] == 2 else 503
    else:
        code = 400
    return {'success': False, 'error': str(exc) or '请求失败'}, code


GETS = ('status', 'ports', 'files', 'download')
LEGACY_GETS = ('scan_servos', 'get_positions', 'get_modes', 'get_actions', 'get_servo_position',
               'execute_all_actions', 'save_action', 'get_all_json', 'export_sequence')


class Controller:
    def __init__(self, platform, directory, bus=None, port='', baudrate=115200,
                 simulated=False, legacy=None, sync_group=(), max_bytes=262144):
        self.platform = platform
        self.store = Store(directory, validate, legacy, max_bytes)
        self.active_token = None
        self.upload_token = None
        self.port, self.baudrate, self.simulated = port, baudrate, simulated
        self.player = Player(bus, sync_group)
        self.ids = []
        self.ports = self.connect = self.port_details = None
        self.draft = None
        self.storage_free = None
        self.preflight = None
        self._reset_control()

    def _reset_control(self):
        # The UI binds a command to the bus and the last global stop it saw.
        # This also invalidates in-flight requests across a controller reboot.
        self.control_id = ''.join('%02x' % b for b in os.urandom(8))

    def status(self):
        p = self.player
        return dict(platform=self.platform, connected=p.bus is not None, simulated=self.simulated,
                    port=self.port, baudrate=self.baudrate, max_bytes=self.store.max_bytes,
                    free=gc.mem_free() if hasattr(gc, 'mem_free') else None,
                    state=p.state, frame=p.frame, total=p.total, cycle=p.cycle,
                    repeat=p.repeat, error=p.error, sync=bool(p.sync_group),
                    preparing=bool(self.preflight), checked=self.preflight.count if self.preflight else 0,
                    storage_free=self.storage_free,
                    control_id=self.control_id, selected=self.store.active is not None)

    def _read(self, ids, scan=False):
        bus = self.player.bus
        found, failed = [], []
        if scan:
            self.ids = []
        for sid in ids:
            if scan and bus.get_servo_id(sid) != sid:
                continue
            mode = bus.get_mode(sid)
            pos = bus.read_angle(sid)
            lock = bus.is_locked(sid)
            if mode is None or pos is None or lock is None:
                failed.append(sid)
            found.append(dict(id=sid, mode=mode[0] if mode else None,
                              speed=mode[1] if mode else None, position=pos, locked=lock,
                              vin=bus.get_vin(sid), temp=bus.get_temp(sid)))
            if scan:
                self.ids.append(sid)
        return {'servos': found, 'failed': failed}

    def _lock(self, ids, lock):
        if type(lock) is not bool:
            raise ValueError('请指定锁定状态')
        p, failed, positions = self.player, [], {}
        for sid in check_ids(ids):
            try:
                mode, speed = p.mode_of(sid)
                if lock:
                    if mode:
                        p.ensure(sid, 1, True)
                        p.bus.servo_on(sid)
                    else:
                        # Re-locking must hold the measured shaft angle. The
                        # player writes it as target before and after torque on.
                        position = p.hold(sid)
                    if p.bus.is_locked(sid) is not True:
                        failed.append(sid)
                        continue
                    if not mode:
                        positions[sid] = position
                else:
                    if mode:
                        p.ensure(sid, 1, True)
                    p.bus.servo_off(sid)
                    p.manual.pop(sid, None)
                    if p.bus.is_locked(sid) is not False:
                        failed.append(sid)
            except OSError:
                failed.append(sid)
        count = len(ids) - len(failed)
        return dict(success=not failed, count=count, failed=failed,
                    positions=positions, locked_servos=count if lock else 0, failed_servos=len(failed))

    def _positions(self, items, delay):
        p = self.player
        if not isinstance(items, list) or not items:
            raise ValueError('请选择要移动的舵机')
        delay = integer(delay, 0, 30000, '运动时间')
        targets, seen = [], set()
        for item in items:
            if not isinstance(item, dict):
                raise ValueError('舵机位置数据格式有误')
            sid = check_id(item.get('id'))
            if sid in seen:
                raise ValueError('ID %d 重复' % sid)
            seen.add(sid)
            targets.append((sid, integer(item.get('position'), 0, 1000, '位置')))
        p.idle()
        p.require()
        # Check the whole group before changing torque or sending targets.
        # Commands already sent are not rolled back if a later write fails.
        statuses = []
        for sid, _ in targets:
            mode, _ = p.mode_of(sid)
            if mode != 0:
                raise ValueError('ID %d 不是位置模式，不能接收位置目标' % sid)
            locked = p.bus.is_locked(sid)
            if locked not in (True, False):
                raise OSError('ID %d 锁定状态读取失败，取消移动' % sid)
            statuses.append(locked)
        # Move all also works from released position servos. Every target is
        # validated first; each released servo receives its requested target,
        # then torque is enabled automatically and confirmed locked.
        for (sid, position), locked in zip(targets, statuses):
            if locked:
                p.position(sid, position, delay)
            else:
                p.move_and_lock(sid, position, delay)
        return {'success': True, 'moved': [sid for sid, _ in targets]}

    def _rename_id(self, data):
        old, new = integer(data['id'], 0, 254, 'ID'), check_id(data['new_id'])
        bus = self.player.bus
        if old == 254:
            if data.get('confirm') is not True or len(self.ids) > 1:
                raise ValueError('恢复前请只接一台舵机，重新扫描并确认')
            detected = bus.get_servo_id(254)
            if detected is None:
                raise ValueError('未发现可恢复的单台舵机')
            # A partial UI scan cannot exclude additional devices. Duplicate
            # addresses still require physical isolation before broadcasting.
            for sid in range(254):
                if sid != detected and bus.get_servo_id(sid) is not None:
                    raise ValueError('检测到其他 ID，禁止广播恢复')
        elif bus.get_servo_id(old) != old:
            raise ValueError('原 ID 不在线')
        if bus.get_servo_id(new) is not None:
            raise ValueError('目标 ID 已占用')
        bus.rename_servo(old, new)
        self.ids = []
        for _ in range(3):
            if bus.get_servo_id(new) == new:
                return {'success': True}
        raise OSError('新 ID 回读失败，请重新扫描')

    def _invalidate(self):
        self.store.active = None
        self.active_token = self.draft = None

    def _files(self, op, data, args, raw):
        store = self.store
        if op == 'begin':
            self._invalidate()
            self.upload_token = store.begin(data['name'], data['size'])
            return {'token': self.upload_token}
        if op == 'chunk':
            if not raw or len(raw) > 4096:
                raise ValueError('上传分块大小应为 1～4096 字节')
            if args.get('token') != self.upload_token:
                raise Busy('上传已过期')
            store.chunk(args['token'], int(args['offset']), raw)
        elif op == 'finish':
            if not self.upload_token or data['token'] != self.upload_token:
                raise Busy('上传已过期')
            self._invalidate()
            self.upload_token = None
            return Preparing(self, data, upload=True)
        elif op == 'rename':
            store.rename(data['name'], data['new_name'])
        elif op == 'delete':
            store.delete(data['name'])
        elif op == 'download':
            return FileReply(store.path(args['name']))
        else:
            if self.platform == 'mpy':
                stat = os.statvfs('/')
                self.storage_free = stat[0] * stat[4]
            return {'files': store.list()}
        return {'success': True}

    def _command(self, op, d, args, raw):
        p = self.player
        if op == 'status':
            return self.status()
        if op not in ('stop', 'jog_end') and 'control_id' in d and d['control_id'] != self.control_id:
            raise Busy('连接或停止状态已改变，请刷新后重试')
        if op == 'stop':
            if self.preflight:
                self.preflight.cancelled = True
            p.stop()
            self._reset_control()
            if p.error:
                raise OSError(p.error)
            return {'success': True, 'control_id': self.control_id}
        elif op == 'pause':
            p.pause()
        elif op == 'resume':
            p.resume()
        elif op == 'jog':
            p.jog(d)
        elif op == 'jog_end':
            p.end_jog(d.get('token'))
            if p.error:
                raise OSError(p.error)
        else:
            p.idle()
            if op in ('begin', 'chunk', 'finish', 'files', 'download', 'delete', 'rename'):
                return self._files(op, d, args, raw)
            if op == 'ports':
                if self.port_details:
                    details = self.port_details()
                    return {'ports': [item['device'] for item in details], 'port_details': details}
                return {'ports': self.ports() if self.ports else [], 'port_details': []}
            if op == 'connect' and self.connect:
                self.connect(d['port'], integer(d.get('baudrate', 115200), 1200, 2000000, '波特率'))
                return self.status()
            p.require()
            if op == 'scan':
                start, end = check_id(d.get('start', 1)), check_id(d.get('end', 31))
                if start > end:
                    raise ValueError('起始 ID 大于结束 ID')
                return self._read(range(start, end+1), True)
            if op == 'read':
                return self._read(check_ids(d['ids']))
            if op == 'capture':
                return {'action': p.capture(d)}
            if op == 'position':
                p.position(d['id'], d['position'], d.get('delay', 500))
            elif op == 'positions':
                return self._positions(d.get('servos'), d.get('delay', 500))
            elif op == 'mode':
                p.ensure(d['id'], d['mode'], True)
            elif op == 'rename_id':
                return self._rename_id(d)
            elif op == 'lock':
                return self._lock(d['ids'], d['lock'])
            elif op == 'play':
                return Preparing(self, d)
            else:
                raise ValueError('未知操作')
        return {'success': True}

    def _legacy(self, path, d, args, raw, content_type):
        p = self.player
        p.idle()
        if path.startswith('load_and_run_actions/'):
            return Preparing(self, {'name': path.split('/', 1)[1]}, True, True)
        if path == 'execute_all_actions':
            return Preparing(self, {}, True, self.platform == 'mpy')
        if path == 'get_all_json':
            return self.store.list()
        if path.startswith('remove_action/'):
            self.store.delete(path.split('/', 1)[1])
            return '删除成功'
        if path in ('upload', 'upload_json', 'import_sequence'):
            self._invalidate()
            name, body = body_file(raw, content_type)
            token = self.store.begin('' if path == 'import_sequence' else name, len(body))
            for offset in range(0, len(body), 4096):
                self.store.chunk(token, offset, body[offset:offset+4096])
            count = self.store.finish(token)
            if path == 'upload':
                self._invalidate()
            return {'success': True, 'message': '已导入 %d 帧' % count}
        if path == 'open_serial':
            d['baudrate'] = int(d['baudrate'])
            return self._command('connect', d, args, raw)
        if path == 'scan_servos':
            self._command('scan', d, args, raw)
            return {'servos': self.ids}
        if path in ('bulk_lock', 'bulk_unlock', 'toggle_lock'):
            ids, lock = ([d['id']], d['lock']) if path == 'toggle_lock' else (self.ids, path == 'bulk_lock')
            p.require()
            return self._lock(ids, lock)
        if path == 'set_position':
            return self._command('position', d, args, raw)
        if path == 'get_servo_position':
            p.require()
            sid = check_id(d['id'] if 'id' in d else int(args['id']))
            return {'position': p.bus.read_angle(sid)}
        if path in ('get_positions', 'get_modes'):
            p.require()
            return {str(i): p.bus.read_angle(i) if path == 'get_positions' else p.mode_of(i)[0] for i in self.ids}
        if self.platform != 'py' or path not in ('save_action', 'get_actions', 'delete_action', 'execute_action', 'export_sequence'):
            raise ValueError('未知操作')
        frames = self.draft
        if frames is None:
            frames = list(self.store.frames()) if self.store.active else []
        if path == 'save_action':
            entries = []
            for sid in self.ids:
                mode, speed = p.mode_of(sid)
                entries.append(dict(id=sid, mode=mode, speed=speed))
            frames.append(p.capture({'servos': entries}))
        elif path in ('get_actions', 'export_sequence'):
            return {'metadata': {'controller': 'LX225BusServo', 'total_actions': len(frames)},
                    'actions': frames, 'count': len(frames)}
        else:
            idx = integer(d['index'], 0, len(frames)-1, '帧编号')
            if path == 'execute_action':
                return Preparing(self, {'action': frames[idx]}, True)
            frames.pop(idx)
        # Only edits create a separate legacy draft. Reading a sequence must
        # not detach the validated file or let an old token play an edited copy.
        self._invalidate()
        self.draft = frames
        return {'success': True, 'new_count': len(frames)}

    def dispatch(self, path, method, args, raw, content_type):
        try:
            op = path[4:] if path.startswith('api/') else None
            if self.preflight and op not in ('status', 'stop'):
                raise Busy('正在校验动作，可停止取消')
            if op is not None:
                if method != ('GET' if op in GETS else 'POST'):
                    return {'error': '请求方法不匹配'}, 405
            elif method != 'POST' and path not in LEGACY_GETS:
                if not path.startswith('load_and_run_actions/') and not path.startswith('remove_action/'):
                    return {'error': '接口不存在'}, 404
            d = {}
            if raw and op != 'chunk' and path not in ('upload', 'upload_json', 'import_sequence'):
                if 'application/json' not in content_type:
                    raise ValueError('请发送 JSON 数据')
                d = json.loads(raw.decode())
                if not isinstance(d, dict):
                    raise ValueError('请求需要 JSON 对象')
            if op is None:
                return self._legacy(path, d, args, raw, content_type), 200
            return self._command(op, d, args, raw), 200
        except Exception as exc:
            return error_reply(exc)

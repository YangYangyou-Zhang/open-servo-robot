"""UTF-8 动作文件。每个动作目录由一个 Store 管理。"""
import os
import json


_FRAME = 4096
_BACKUP = '.upload-bak'
_ESC = {34: 34, 47: 47, 92: 92, 98: 8, 102: 12, 110: 10, 114: 13, 116: 9}


def _bad():
    raise ValueError('动作 JSON 格式错误')


def _bytes(f, size):
    while True:
        block = f.read(512)
        if not block:
            break
        size -= len(block)
        if size < 0:
            break
        yield from block
    if size:
        raise ValueError('读取时文件大小改变')
    yield -1


# MicroPython 的 json.loads 对分隔符等较宽松，在流上检查完整语法。
class _Reader:
    def __init__(self, f, size):
        self.src = _bytes(f, size)
        self.left = size
        self.nodes = None
        self.c = next(self.src)
        self.space()

    def pop(self):
        c = self.c
        if c < 0:
            _bad()
        if not self.left:
            raise ValueError('单帧超过 4096 字节')
        self.left -= 1
        self.c = next(self.src)
        return c

    def need(self, c):
        if self.pop() != c:
            _bad()

    def space(self):
        while self.c in (9, 10, 13, 32):
            self.pop()

    def hex4(self):
        n = 0
        for i in range(4):
            c = self.pop()
            if 48 <= c <= 57:
                n = n * 16 + c - 48
            elif 97 <= (c | 32) <= 102:
                n = n * 16 + (c | 32) - 87
            else:
                _bad()
        return n

    def string(self, limit):
        self.need(34)
        buf = bytearray()
        while self.c != 34:
            # 顶层只匹配 actions。长键和元数据也要逐字节检查语法。
            if limit and len(buf) >= limit:
                limit = 0
            c = self.pop()
            if c < 32:
                _bad()
            if c == 92:
                c = self.pop()
                if c == 117:  # \uXXXX，可含 UTF-16 代理对
                    u = self.hex4()
                    if 0xd800 <= u <= 0xdbff:
                        self.need(92)
                        self.need(117)
                        low = self.hex4()
                        if not 0xdc00 <= low <= 0xdfff:
                            _bad()
                        u = 65536 + (u - 0xd800) * 1024 + low - 0xdc00
                    elif 0xdc00 <= u <= 0xdfff:
                        _bad()
                    if limit:
                        buf.extend(chr(u).encode())
                    continue
                if c not in _ESC:
                    _bad()
                c = _ESC[c]
            if limit:
                buf.append(c)
            if c >= 128:  # 部分固件的 decode 不检查无效 UTF-8
                if not 194 <= c <= 244:
                    _bad()
                lo = 160 if c == 224 else 144 if c == 240 else 128
                hi = 159 if c == 237 else 143 if c == 244 else 191
                for i in range(1 + (c >= 224) + (c >= 240)):
                    b = self.pop()
                    if not lo <= b <= hi:
                        _bad()
                    lo, hi = 128, 191
                    if limit:
                        buf.append(b)
        self.pop()
        if limit:
            return str(buf, 'utf-8')

    def digits(self, buf):
        if not 48 <= self.c <= 57:
            _bad()
        while 48 <= self.c <= 57:
            if len(buf) >= 128:
                raise ValueError('JSON 数字过长')
            buf.append(self.pop())

    def value(self, keep, depth=0):
        if depth > 12:
            raise ValueError('JSON 嵌套过深')
        if self.nodes is not None:
            self.nodes -= 1
            if self.nodes < 0:
                raise ValueError('单帧字段过多')
        if self.c == 34:
            return self.string(keep)
        if self.c in (123, 91):
            obj = self.c == 123
            out = ({} if obj else []) if keep else None
            for key in self.items(obj, keep):
                v = self.value(keep, depth + 1)
                if keep:
                    if obj:
                        out[key] = v
                    else:
                        out.append(v)
            return out
        for word, val in ((b'true', True), (b'false', False), (b'null', None)):
            if self.c == word[0]:
                for c in word:
                    self.need(c)
                return val
        buf = bytearray()
        if self.c == 45:
            buf.append(self.pop())
        if self.c == 48:
            buf.append(self.pop())
        else:
            self.digits(buf)
        if self.c == 46:
            buf.append(self.pop())
            self.digits(buf)
        if self.c in (69, 101):
            buf.append(self.pop())
            if self.c in (43, 45):
                buf.append(self.pop())
            self.digits(buf)
        if keep:
            return json.loads(buf)

    def items(self, obj, keys=False):
        self.need(123 if obj else 91)
        end = 125 if obj else 93
        self.space()
        if self.c != end:
            while True:
                if obj:
                    key = self.string(keys)
                    self.space()
                    self.need(58)
                    self.space()
                    yield key
                else:
                    yield None
                self.space()
                if self.c != 44:
                    break
                self.pop()
                self.space()
        self.need(end)


def _name(name):
    if not isinstance(name, str) or len(name) > 96 or not name.endswith('.json'):
        raise ValueError('须使用 .json 动作文件名')
    s = name[:-5]
    for c in s:
        if not ('一' <= c <= '鿿' or 'a' <= c <= 'z' or 'A' <= c <= 'Z'
                or '0' <= c <= '9' or c in ' _-+()（）—，、'):
            raise ValueError('文件名含非法字符')
    u = s.upper()
    if (not s or s != s.strip() or len(name.encode()) > 96
            or u in ('CON', 'AUX', 'PRN', 'NUL')
            or (len(u) == 4 and u[:3] in ('COM', 'LPT') and u[3].isdigit())):
        raise ValueError('动作文件名不合法')
    return name


_stat = getattr(os, 'lstat', os.stat)


def _info(p):
    try:
        return _stat(p)
    except OSError as e:
        if not e.args or e.args[0] != 2:
            raise


def _remove(p):
    if _info(p):
        os.remove(p)


def _recover(p):
    bak = p + _BACKUP
    if _info(bak):
        if _info(p):
            os.remove(bak)
        else:
            os.rename(bak, p)


def _install(tmp, p):
    replace = getattr(os, 'replace', None)
    if replace:
        replace(tmp, p)
        return
    _recover(p)
    st = _info(p)
    if not st:
        os.rename(tmp, p)
        return
    if st[0] & 0xf000 != 0x8000:
        raise ValueError('目标不是普通文件')
    bak = p + _BACKUP
    os.rename(p, bak)
    try:
        os.rename(tmp, p)
    except:
        os.rename(bak, p)
        raise
    try:
        os.remove(bak)
    except OSError:
        pass  # 已提交，重启时再清理备份


def _count(frames):
    n = 0
    for frame in frames:
        n += 1
        del frame
    return n


class Store:
    def __init__(self, directory, validate, legacy=None, max_bytes=262144):
        if not directory or type(max_bytes) is not int or max_bytes <= 0:
            raise ValueError('动作目录或大小上限不合法')
        self.dir = str(directory).rstrip('/') + '/'
        self.old = str(legacy).rstrip('/') + '/' if legacy else None
        self.validate = validate
        self.max_bytes = max_bytes
        self.active = self.token = None
        # Only the board process writes the managed directory. Cache validated
        # file stats for listing, never use this cache to authorize motion.
        self.catalog = {}
        self.tmp = self.dir + '.upload'
        self.draft = self.dir + '.draft'
        if not _info(self.dir):
            os.mkdir(str(directory))
        for name in os.listdir(self.dir):
            if name in ('.upload', '.draft', '.draft' + _BACKUP):
                os.remove(self.dir + name)
            elif name.endswith('.json' + _BACKUP):
                try:
                    _recover(self.dir + _name(name[:-len(_BACKUP)]))
                except ValueError:
                    pass

    def _read(self, p, check=True):
        st = _info(p)
        if not st or st[0] & 0xf000 != 0x8000:
            raise ValueError('动作文件不存在')
        size = st[6]
        if size > self.max_bytes:
            raise ValueError('动作文件过大')
        with open(p, 'rb') as f:
            r = _Reader(f, size)
            n = 0
            for key in r.items(True, 7):
                if key != 'actions':
                    r.value(False)
                    continue
                if n:
                    _bad()
                for _ in r.items(False):
                    if r.c != 123:
                        _bad()
                    n += 1
                    r.left, r.nodes = _FRAME, 512
                    action = r.value(_FRAME if check else 0)
                    r.left, r.nodes = size, None
                    if check:
                        try:
                            action = self.validate(action, n)
                        except ValueError as e:
                            raise ValueError('第%d帧错误 %s' % (n, e))
                    yield action
                    del action
                if not n:
                    raise ValueError('动作列表为空')
            r.space()
            if not n or r.c != -1:
                _bad()

    def _lookup(self, name):
        p = self.dir + _name(name)
        if self.old and not _info(p):
            return self.old + name
        return p

    def _remember(self, p):
        if len(self.catalog) >= 64:
            self.catalog.clear()
        st = _info(p)
        if st:
            self.catalog[p] = (st[6], st[8])

    def path(self, name):
        p = self._lookup(name)
        st = _info(p)
        if not st or st[0] & 0xf000 != 0x8000:
            raise ValueError('动作文件不存在')
        if self.catalog.get(p) != (st[6], st[8]):
            _count(self._read(p, False))
            self._remember(p)
        return p

    def list(self):
        names = []
        for folder in (self.dir, self.old):
            if folder and _info(folder):
                for name in os.listdir(folder):
                    if name not in names and name.endswith('.json'):
                        try:
                            self.path(name)
                            names.append(name)
                        except (ValueError, OSError):
                            pass
        names.sort()
        return names

    def inspect(self, name):
        self.active = None
        p = self._lookup(name)
        yield from self._read(p)
        self._remember(p)
        self.active = p

    def select(self, name):
        return _count(self.inspect(name))

    def frames(self):
        if not self.active:
            raise ValueError('未加载动作')
        try:
            yield from self._read(self.active)
        except Exception:
            self.active = None
            raise

    def count(self):
        return _count(self.frames())

    def begin(self, name, size):
        p = self.dir + _name(name) if name != '' else self.draft
        if type(size) is not int or not 0 < size <= self.max_bytes:
            raise ValueError('上传大小不合法')
        # 新的有效请求取代中断的上传，旧令牌立即失效。
        self.token = None
        _remove(self.tmp)
        with open(self.tmp, 'wb'):
            pass
        self.dest, self.size, self.offset = p, size, 0
        self.token = ''.join('%02x' % b for b in os.urandom(8))
        return self.token

    def _check(self, token):
        if not self.token or token != self.token:
            raise ValueError('上传令牌无效')

    def chunk(self, token, offset, data):
        self._check(token)
        if type(offset) is not int or offset != self.offset or not isinstance(data, bytes) or not data:
            raise ValueError('上传偏移或数据错误')
        if offset + len(data) > self.size:
            raise ValueError('超出声明大小')
        try:
            with open(self.tmp, 'ab') as f:
                if f.write(data) != len(data):
                    raise OSError('上传写入不完整')
            self.offset += len(data)
        except OSError:
            self.token = None
            _remove(self.tmp)
            raise

    def check_upload(self, token):
        self._check(token)
        self.token = self.active = None
        try:
            if self.offset != self.size or _stat(self.tmp)[6] != self.size:
                raise ValueError('上传不完整')
            yield from self._read(self.tmp)
            _install(self.tmp, self.dest)
        except BaseException:
            _remove(self.tmp)
            raise
        self.active = self.dest
        self._remember(self.dest)

    def finish(self, token):
        return _count(self.check_upload(token))

    def _local(self, name):
        p = self.path(name)
        if p != self.dir + name:
            raise ValueError('旧目录的动作只读')
        _recover(p)
        return p

    def rename(self, name, new_name):
        p = self._local(name)
        new = self.dir + _name(new_name)
        if _info(new):
            raise ValueError('目标文件已存在')
        os.rename(p, new)
        self.catalog.pop(p, None)
        self._remember(new)
        if self.active == p:
            self.active = new

    def delete(self, name):
        p = self._local(name)
        os.remove(p)
        self.catalog.pop(p, None)
        if self.active == p:
            self.active = None

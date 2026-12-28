import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src', 'shared'))
import store


NAME = '俯卧撑——倒下，左单手 1.json'
OLD = b'{"actions":[{"id":1}]}'
NEW = b'{"actions":[{"id":2},{"id":3}]}'


def identity(action, index):
    return action


def write(path, raw):
    with open(path, 'wb') as f:
        f.write(raw)


def read(path):
    with open(path, 'rb') as f:
        return f.read()


class NoReplace:
    # 模拟没有 replace、且 rename 不允许覆盖的文件系统。
    def __init__(self, fail=()):
        self.fail = fail
        self.calls = 0

    def __getattr__(self, key):
        if key == 'replace':
            raise AttributeError(key)
        return getattr(os, key)

    def rename(self, src, dest):
        self.calls += 1
        if self.calls in self.fail or os.path.exists(dest):
            raise OSError('模拟重命名失败')
        os.rename(src, dest)


class StoreTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.old = temp.name
        self.dir = self.old + '/动作'
        self.file = self.dir + '/' + NAME
        self.s = store.Store(self.dir, identity, self.old)

    def put(self, raw, name=NAME, step=1024):
        t = self.s.begin(name, len(raw))
        for i in range(0, len(raw), step):
            self.s.chunk(t, i, raw[i:i + step])
        return self.s.finish(t)

    def inactive(self):
        self.assertIsNone(self.s.active)
        with self.assertRaises(ValueError):
            self.s.count()
        with self.assertRaises(ValueError):
            next(self.s.frames())

    def test_v01_examples(self):
        samples = os.path.join(ROOT, 'examples', 'legacy')
        paths = [os.path.join(samples, n) for n in sorted(os.listdir(samples)) if n.endswith('.json')]
        self.assertEqual(len(paths), 6)
        for path in paths:
            with self.subTest(path=path):
                raw = read(path)
                name = os.path.basename(path)
                actions = json.loads(raw)['actions']
                self.assertEqual(self.put(raw, name, 317), len(actions))
                self.assertEqual(self.s.select(name), len(actions))
                self.assertEqual(list(self.s.frames()), actions)
                self.assertEqual(read(self.s.path(name)), raw)

    def test_escapes_order_normalization_and_replay(self):
        calls = []

        def normalize(a, i):
            calls.append(i)
            return {'n': i, 'text': a['text']}

        self.s.validate = normalize
        raw = (br'{"other":{"actions":["}","],\""]},"actions" : ['
               + '\r\n\t {"text":"空 格'.encode()
               + json.dumps('中𠀀')[1:-1].encode() + br'\b\f\n\r\t\/\\\""}, {"text":-1.25e+2}],'
               + br'"metadata":{"x":[0,true,null,false,{},[]]}} ')
        expected = [{'n': i, 'text': a['text']} for i, a in enumerate(json.loads(raw)['actions'], 1)]
        self.assertEqual(self.put(raw, step=1), 2)
        self.assertEqual(self.s.active, self.file)
        self.assertEqual(read(self.file), raw)
        self.assertEqual(self.s.count(), 2)
        self.assertEqual(self.s.select(NAME), 2)
        for _ in range(2):
            self.assertEqual(list(self.s.frames()), expected)
        self.assertEqual(calls, [1, 2] * 5)

    def test_large_file_bounded_reads_and_lazy_playback(self):
        prefix = b'{"actions":[{"v":"'
        text = ' ' * (511 - len(prefix)) + '跨块'
        raw = (prefix + text.encode() + b'"}' + b',{"v":1}' * 5000
               + b'],"metadata":{"memo":"' + b'x' * 20000 + b'"}}')
        self.assertGreater(len(raw), 16384)
        sizes = []

        class Reader:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.f.close()

            def read(self, n):
                sizes.append(n)
                return self.f.read(n)

        def guarded(p, mode):
            f = open(p, mode)
            if mode != 'rb':
                return f
            r = Reader()
            r.f = f
            return r

        with patch.object(store, 'open', guarded, create=True):
            self.assertEqual(self.put(raw, step=901), 5001)
            self.assertEqual(self.s.count(), 5001)
            sizes.clear()
            it = self.s.frames()
            self.assertEqual(next(it), {'v': text})
            self.assertLess(sum(sizes), 2048)
            self.assertEqual(sum(1 for _ in it), 5000)
            self.assertTrue(all(0 < n <= 512 for n in sizes))
        write(self.file, raw + b'!')
        with self.assertRaises(ValueError):
            self.s.count()
        self.inactive()

    def test_escaped_keys_are_matched_without_buffering_metadata(self):
        key = json.dumps('中' * 32000).encode()
        actions = b'"\\u0061cti\\u006fns"'
        raw = b'{' + key + b':null,"actionsSuffix":[], ' + actions + b':[{}]}'
        sizes = []

        class TrackingBuffer(bytearray):
            def extend(self, data):
                super().extend(data)
                sizes.append(len(self))

        with patch.object(store, 'bytearray', TrackingBuffer, create=True):
            self.assertEqual(self.put(raw), 1)
        self.assertLessEqual(max(sizes), 10)
        with self.assertRaises(ValueError):
            self.put(OLD[:-1] + b',' + actions + b':[{}]}')

    def test_invalid_json(self):
        invalid = [b'', b'[]', b'{}', b'{"metadata":{"actions":[{}]}}',
                   b'{"actions":{}}', b'{"actions":[]}', b'{"actions":[1]}',
                   b'{"actions":[{}]}{}', OLD + b'\x00', OLD + b' junk',
                   b'{"actions":[{},]}', b'{"actions":[{} {}]}', b'{"actions"[{}]}',
                   b'{"actions":[{}],}', b'{"actions":[{}] "metadata":{}}',
                   br'{"actions":[{}],"actions":[{}]}', b'{"actions":[{}]}\x0b',
                   b'{"actions":[{"x":2,}]}', b'{"actions":[{]}}', b'{"actions":[{}]']
        for val in (b'NaN', b'Infinity', b'+1', b'1.', b'.2', b'01', b'-', b'1E-', b'[1,]',
                    b'"\n"', b'"\xff"', b'"\xe0\x80\x80"', b'"\xc1\xbb"', b'"\xf4\x90\x80\x80"',
                    b'"\xed\xa0\x80"', b'"\xe4\xb8"', br'"\x00"', br'"\uDC01"', br'"\uD800A"',
                    br'"\u0z00"', b'truefalse', b'{false:0}', b'"unfinished'):
            invalid.append(b'{"actions":[{}],"metadata":' + val + b'}')
            invalid.append(b'{"actions":[{"x":' + val + b'}]}')
        for raw in invalid:
            with self.subTest(data=raw):
                write(self.file, raw)
                with self.assertRaises(ValueError):
                    self.s.select(NAME)
                self.assertIsNone(self.s.active)

    def test_bounds(self):
        limit = self.s.max_bytes
        self.assertEqual(limit, 262144)
        raw = OLD + b' ' * (limit - len(OLD))
        self.assertEqual(self.put(raw, step=4096), 1)
        write(self.file, raw + b' ')
        with self.assertRaises(ValueError):
            self.s.select(NAME)
        self.inactive()
        self.s = store.Store(self.dir, identity, max_bytes=len(OLD))
        self.assertEqual(self.put(OLD), 1)
        for size in (0, -2, len(OLD) + 1, 2.0, True, None):
            with self.assertRaises(ValueError):
                self.s.begin(NAME, size)
        write(self.file, NEW)
        with self.assertRaises(ValueError):
            self.s.count()
        self.inactive()

    def test_frame_depth_and_heap_limits(self):
        def wrap(frame):
            return b'{"actions":[' + frame + b']}'
        frame = b'{' + b' ' * 4094 + b'}'
        self.assertEqual(self.put(wrap(frame)), 1)
        for bad in (b'{ ' + frame[1:], b'{"s":"' + '中'.encode() * 1400 + b'"}',
                    b'{"n":' + b'[' * 100 + b'0' + b']' * 100 + b'}',
                    b'{"x":[' + b'{},' * 512 + b'0]}', b'{"x":' + b'1' * 150 + b'}'):
            with self.assertRaises(ValueError):
                self.put(wrap(bad))
            self.inactive()
            self.assertEqual(read(self.file), wrap(frame))

    def test_one_upload_tokens_offsets_and_size(self):
        first = self.s.begin(NAME, len(NEW))
        self.assertIsInstance(first, str)
        self.s.chunk(first, 0, NEW[:4])
        t = self.s.begin(NAME, len(OLD))
        self.assertNotEqual(t, first)
        for token in (first, '', None):
            with self.assertRaises(ValueError):
                self.s.chunk(token, 0, OLD)
            with self.assertRaises(ValueError):
                self.s.finish(token)
        for offset, buf in ((-1, OLD), (3, OLD), (False, OLD), (0, b''), (0, OLD + b'!'), (0, 'x')):
            with self.assertRaises(ValueError):
                self.s.chunk(t, offset, buf)
        self.s.chunk(t, 0, OLD[:8])
        with self.assertRaises(ValueError):
            self.s.chunk(t, 0, OLD[:8])
        self.s.chunk(t, 8, OLD[8:])
        self.assertEqual(self.s.finish(t), 1)
        with self.assertRaises(ValueError):
            self.s.finish(t)
        self.assertEqual(read(self.file), OLD)

    def test_failed_upload_preserves_original_and_clears_active(self):
        self.put(OLD)
        for raw, extra in ((NEW, 1), (NEW + b'junk', 0), (b'{"actions":[]}', 0)):
            self.s.select(NAME)
            t = self.s.begin(NAME, len(raw) + extra)
            self.s.chunk(t, 0, raw)
            self.assertEqual(read(self.file), OLD)
            with self.assertRaises(ValueError):
                self.s.finish(t)
            self.inactive()
            self.assertEqual(read(self.file), OLD)
            self.assertEqual(os.listdir(self.dir), [NAME])
        self.s.select(NAME)

        def reject_last(a, i):
            if i == 2:
                raise ValueError('测试拒绝')
            return a

        self.s.validate = reject_last
        with self.assertRaisesRegex(ValueError, '第2帧.*测试拒绝'):
            self.put(NEW)
        self.inactive()
        self.assertEqual(read(self.file), OLD)
        self.assertEqual(os.listdir(self.dir), [NAME])

    def test_bad_selection_and_changed_file_never_replay(self):
        self.put(OLD)
        for name in ('missing.json', '../main.py'):
            self.s.select(NAME)
            with self.assertRaises(ValueError):
                self.s.select(name)
            self.inactive()
        self.s.select(NAME)
        write(self.file, b'{"actions":[{},')
        with self.assertRaises(ValueError):
            list(self.s.frames())
        self.inactive()
        self.put(NEW)
        os.remove(self.file)
        with self.assertRaises((OSError, ValueError)):
            self.s.count()
        self.inactive()

    def test_callback_recheck_and_early_close(self):
        self.put(NEW)
        it = self.s.frames()
        self.assertEqual(next(it), {'id': 2})
        it.close()
        self.assertEqual(self.s.count(), 2)

        def reject(a, i):
            raise ValueError('业务限制')

        for method in (self.s.count, lambda: list(self.s.frames()), lambda: self.s.select(NAME)):
            self.s.validate = identity
            self.s.select(NAME)
            self.s.validate = reject
            with self.assertRaisesRegex(ValueError, '业务限制'):
                method()
            self.inactive()
            self.assertEqual(read(self.file), NEW)

    def test_relative_directory_without_changing_working_directory(self):
        cwd = os.getcwd()
        try:
            os.chdir(self.old)
            write('原始.json', OLD)
            self.s = store.Store('新动作', identity, '.')
            self.assertEqual(self.s.select('原始.json'), 1)
            self.assertEqual(self.put(NEW), 2)
            self.assertEqual(set(self.s.list()), {NAME, '原始.json'})
            self.assertEqual(os.getcwd(), self.old)
            self.assertEqual(read('新动作/' + NAME), NEW)
        finally:
            os.chdir(cwd)

    def test_drafts_orphans_and_restart(self):
        self.assertEqual(self.put(NEW, ''), 2)
        self.assertEqual(self.s.list(), [])
        self.assertEqual(self.s.count(), 2)
        draft = self.s.active
        with self.assertRaises(ValueError):
            self.s.path('')
        with self.assertRaises(ValueError):
            self.put(b'[]', '')
        self.inactive()
        self.assertEqual(read(draft), NEW)
        t = self.s.begin(NAME, len(OLD))
        self.s.chunk(t, 0, OLD[:5])
        self.s = store.Store(self.dir, identity)
        self.assertEqual(os.listdir(self.dir), [])
        with self.assertRaises(ValueError):
            self.s.finish(t)

    def test_legacy_is_read_only_and_local_wins(self):
        legacy = self.old + '/' + NAME
        write(legacy, OLD)
        write(self.old + '/config.json', b'{"wifi":true}')
        write(self.dir + '/settings.json', b'{"actions":false}')
        os.mkdir(self.dir + '/folder.json')
        self.assertEqual(self.s.list(), [NAME])
        self.assertEqual(self.s.path(NAME), legacy)
        self.assertEqual(self.s.select(NAME), 1)
        for name in ('config.json', 'settings.json', 'folder.json'):
            with self.assertRaises(ValueError):
                self.s.path(name)
        with self.assertRaises(ValueError):
            self.s.delete(NAME)
        with self.assertRaises(ValueError):
            self.s.rename(NAME, '改名.json')
        self.assertEqual(self.put(NEW), 2)
        self.assertEqual(self.s.list(), [NAME])
        self.assertEqual(self.s.path(NAME), self.file)
        self.assertEqual(read(legacy), OLD)
        self.s.delete(NAME)
        self.inactive()
        self.assertEqual(self.s.select(NAME), 1)

    def test_names_rename_delete_and_collision(self):
        self.put(OLD)
        for name in (None, 3, '路径/动作.json', '../main.py', '..\\x.json', 'C:evil.json',
                     '.json', ' .json', 'a..json', 'a\x00.json', 'main.py', 'a.py.json',
                     '动作\n.json', '%2e%2e.json', '.draft', 'con.json', 'LPT1.json', '名' * 40 + '.json'):
            with self.subTest(name=name):
                for func, args in ((self.s.begin, (name, 1)), (self.s.path, (name,)),
                                   (self.s.rename, (NAME, name)), (self.s.delete, (name,))):
                    with self.assertRaises(ValueError):
                        func(*args)
        self.s.rename(NAME, '前翻（慢）.json')
        self.assertEqual(self.s.active, self.s.path('前翻（慢）.json'))
        self.assertEqual(self.s.count(), 1)
        self.put(NEW)
        with self.assertRaises(ValueError):
            self.s.rename(NAME, '前翻（慢）.json')
        self.s.delete('前翻（慢）.json')
        self.assertEqual(self.s.count(), 2)
        self.s.delete(NAME)
        self.assertEqual(self.s.list(), [])
        self.inactive()

    def test_no_replace_install_rollback_and_restart(self):
        with patch.object(store, 'os', NoReplace()):
            self.put(NEW)
            self.put(OLD)
        self.assertEqual(read(self.file), OLD)
        for failures in ((1,), (2,), (2, 3)):
            with patch.object(store, 'os', NoReplace(failures)):
                with self.assertRaises(OSError):
                    self.put(NEW)
            self.inactive()
            if failures != (2, 3):
                self.assertEqual(read(self.file), OLD)
            self.s = store.Store(self.dir, identity)
            self.assertEqual(read(self.file), OLD)
            self.assertEqual(os.listdir(self.dir), [NAME])
        write(self.file + store._BACKUP, NEW)
        write(self.file + '.bak', b'user backup')
        self.s = store.Store(self.dir, identity)
        self.assertEqual(read(self.file), OLD)
        self.assertEqual(read(self.file + '.bak'), b'user backup')
        self.assertFalse(os.path.exists(self.file + store._BACKUP))

    def test_no_replace_cannot_move_a_directory(self):
        os.mkdir(self.file)
        with patch.object(store, 'os', NoReplace()):
            with self.assertRaises(ValueError):
                self.put(OLD)
        self.assertTrue(os.path.isdir(self.file))
        self.assertEqual(os.listdir(self.dir), [NAME])

    def test_failed_replace_and_short_write(self):
        self.put(OLD)
        with patch.object(store.os, 'replace', side_effect=OSError('替换失败')):
            with self.assertRaises(OSError):
                self.put(NEW)
        self.inactive()
        t = self.s.begin(NAME, len(NEW))
        with patch.object(store, 'open', create=True) as op:
            op.return_value.__enter__.return_value.write.return_value = 1
            with self.assertRaises(OSError):
                self.s.chunk(t, 0, NEW)
        with self.assertRaises(ValueError):
            self.s.finish(t)
        self.assertEqual(read(self.file), OLD)
        self.assertEqual(os.listdir(self.dir), [NAME])


if __name__ == '__main__':
    unittest.main()

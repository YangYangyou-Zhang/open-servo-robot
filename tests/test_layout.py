"""Keep both source folders portable and their shared files in sync."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class LayoutTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='desktop & test ')
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def run_tool(self, root, *args, check=True):
        return subprocess.run([sys.executable, '-B', root / 'tools/build.py', *args],
                              cwd=self.work, capture_output=True, check=check, timeout=20)

    def test_shared_copies_match(self):
        self.run_tool(ROOT, '--check')
        for folder in ('desktop', 'mpy'):
            dest = ROOT / 'src' / folder
            for original in (ROOT / 'src/shared').glob('*.py'):
                self.assertEqual((dest / original.name).read_bytes(), original.read_bytes())
            self.assertEqual((dest / 'index.html').read_bytes(), (ROOT / 'src/web/index.html').read_bytes())

    def test_sync_repairs_copies_without_touching_settings(self):
        repo = self.work / 'repo'
        for name in ('src/shared', 'src/web', 'vendor/microdot'):
            shutil.copytree(ROOT / name, repo / name, ignore=shutil.ignore_patterns('__pycache__'))
        for name in ('tools', 'src/desktop', 'src/mpy'):
            (repo / name).mkdir(parents=True)
        for name in ('tools/build.py', 'LICENSE'):
            shutil.copyfile(ROOT / name, repo / name)
        config = repo / 'src/mpy/board_config.py'
        config.write_bytes(b'SIMULATE = True\n')
        page = repo / 'src/desktop/index.html'
        page.write_bytes(b'outdated')
        self.assertNotEqual(self.run_tool(repo, '--check', check=False).returncode, 0)
        self.assertEqual(page.read_bytes(), b'outdated')
        self.run_tool(repo, '--sync')
        self.run_tool(repo, '--check')
        self.assertEqual(config.read_bytes(), b'SIMULATE = True\n')
        self.assertEqual(page.read_bytes(), (repo / 'src/web/index.html').read_bytes())
        self.assertEqual((repo / 'src/mpy/microdot.py').read_bytes(),
                         (repo / 'vendor/microdot/microdot.py').read_bytes())

    def test_desktop_launcher_from_another_directory(self):
        folder = self.work / 'standalone'
        shutil.copytree(ROOT / 'src/desktop', folder, ignore=shutil.ignore_patterns('.venv', '__pycache__', 'actions'))
        if os.name == 'nt':
            command = 'cmd.exe /d /s /c ""' + str(folder / 'start.cmd') + '" --help"'
        else:
            command = ['sh', folder / 'start.sh', '--help']
        env = os.environ.copy()
        env['PATH'] = str(Path(sys.executable).parent) + os.pathsep + env['PATH']
        result = subprocess.run(command, env=env, cwd=self.work, stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=20, check=True)
        self.assertIn(b'--simulate', result.stdout)


if __name__ == '__main__':
    unittest.main()

"""Sync standalone source folders or prepare desktop and MicroPython builds."""
import argparse
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'src'
SHARED = ('LX225BusServo_mi.py', 'action_core.py', 'controller.py', 'store.py', 'sim_uart.py', 'readout.py')
ENTRIES = {
    'desktop': ('desktop.py', 'requirements.txt', 'start.cmd', 'start.sh'),
    'mpy': ('main.py', 'portal.py', 'board_config.py'),
}


def shared_files(platform):
    """Map local filenames to their originals. Never sync a platform's settings."""
    files = {name: SRC / 'shared' / name for name in SHARED}
    files['index.html'] = SRC / 'web/index.html'
    files['LICENSE'] = ROOT / 'LICENSE'
    if platform == 'mpy':
        files['microdot.py'] = ROOT / 'vendor/microdot/microdot.py'
        files['Microdot-LICENSE.txt'] = ROOT / 'vendor/microdot/LICENSE'
    return files


def sync_sources(check=False):
    changed = []
    for platform in ENTRIES:
        for name, original in shared_files(platform).items():
            dest = SRC / platform / name
            if dest.is_file() and dest.read_bytes() == original.read_bytes():
                continue
            changed.append(dest.relative_to(ROOT))
            if not check:
                shutil.copyfile(original, dest)
    if changed and check:
        names = '\n'.join(map(str, changed))
        raise SystemExit(f'Outdated source copies:\n{names}\nReview changes, then run tools/build.py --sync.')
    print(f'Updated {len(changed)} source copies.' if changed else 'Source copies match.')


def build(out, compiler=None):
    for platform, entries in ENTRIES.items():
        target = out / ('py' if platform == 'desktop' else 'mpy')
        target.mkdir(exist_ok=True, parents=True)
        files = shared_files(platform)
        files.update({name: SRC / platform / name for name in entries})
        for name, src in files.items():
            dest = target / name
            if platform == 'mpy' and src.suffix == '.py' and name not in ('board_config.py', 'main.py', 'readout.py'):
                if compiler:
                    dest = dest.with_suffix('.mpy')
                if dest.with_suffix('.py' if compiler else '.mpy').exists():
                    raise SystemExit('Use an empty output directory when changing bytecode format.')
                if compiler:
                    subprocess.run([compiler, '-O2', '-s', name, '-o', str(dest), str(src)], check=True)
                    continue
            if name == 'board_config.py' and dest.exists():
                print('Preserving existing', dest)
                continue
            shutil.copyfile(src, dest)
            if name == 'start.sh':
                dest.chmod(0o755)
        print(platform, target, sum(f.stat().st_size for f in target.iterdir() if f.is_file()), 'bytes')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--sync', action='store_true', help='overwrite only the shared copies in src/desktop and src/mpy')
    mode.add_argument('--check', action='store_true', help='report stale or missing copies without writing files')
    parser.add_argument('--out', type=Path, default=ROOT / 'build')
    parser.add_argument('--mpy-cross', help='path of mpy-cross matching the board firmware')
    args = parser.parse_args()
    if args.sync or args.check:
        sync_sources(check=args.check)
    else:
        build(args.out.resolve(), args.mpy_cross)

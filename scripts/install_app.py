#!/usr/bin/env python3
"""Install a verified app, preserving the previous installation on failure."""
from pathlib import Path
import argparse
from datetime import datetime
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def install_app(source: Path, app_dir: Path) -> Path:
    subprocess.run(['codesign', '--verify', '--deep', '--strict', str(source)], check=True)
    target = app_dir / source.name
    executable = str(target / 'Contents/MacOS/ZK Dictate')
    processes = subprocess.check_output(['ps', '-axo', 'comm='], text=True).splitlines()
    if executable in (line.strip() for line in processes):
        raise RuntimeError('Quit ZK Dictate, then run the installer again.')
    app_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    backup = target.with_name(f'ZK Dictate.{stamp}.backup')
    with tempfile.TemporaryDirectory(prefix='.zkdictate-install-', dir=app_dir) as temporary:
        staged = Path(temporary) / source.name
        shutil.copytree(source, staged, symlinks=True)
        subprocess.run(['codesign', '--verify', '--deep', '--strict', str(staged)], check=True)
        had_previous = target.exists()
        if had_previous:
            target.rename(backup)
        try:
            staged.rename(target)
        except OSError:
            if had_previous:
                backup.rename(target)
            raise
    return target


def check_permissions_survive(source: Path, target: Path) -> None:
    """Refuse a build that macOS would not treat as the installed app.

    macOS ties each permission grant to the signing requirement of the app. An
    ad-hoc build's requirement is its own hash, which no rebuild can satisfy,
    so only certificate-signed installs are checked.
    """
    shown = subprocess.run(['codesign', '-d', '-r-', str(target)], check=True, capture_output=True, text=True)
    prefix = 'designated => '
    for line in shown.stdout.splitlines():
        if line.startswith(prefix):
            matches = subprocess.run(['codesign', '--verify', f'-R={line[len(prefix):]}', str(source)], capture_output=True)
            if matches.returncode:
                raise RuntimeError(
                    'This build is signed differently from the installed app, so macOS would drop its permissions. '
                    'Rebuild with the same certificate (ZKDICTATE_SIGN_IDENTITY), or pass --allow-permission-reset.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--no-open', action='store_true')
    parser.add_argument('--app-dir', type=Path, default=Path.home() / 'Applications')
    parser.add_argument('--bin-dir', type=Path, default=Path.home() / '.local/bin')
    parser.add_argument('--allow-permission-reset', action='store_true')
    args = parser.parse_args()
    source = ROOT / 'build/ZK Dictate.app'
    try:
        installed = args.app_dir / source.name
        if installed.exists() and not args.allow_permission_reset:
            check_permissions_survive(source, installed)
        target = install_app(source, args.app_dir)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f'Installation stopped: {exc}\n')
    args.bin_dir.mkdir(parents=True, exist_ok=True)
    shortcut = args.bin_dir / 'zkdictate'
    if not (shortcut.is_symlink() and shortcut.resolve() == ROOT / 'zkdictate'):
        if shortcut.exists() or shortcut.is_symlink():
            stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
            shortcut.rename(shortcut.with_name(f'zkdictate.{stamp}.backup'))
        shortcut.symlink_to(ROOT / 'zkdictate')
    print(f'Installed {target}')
    print('Allow Microphone and Input Monitoring, then click Start Dictation.')
    print('Keep this source folder in place; the app uses its Python environment.')
    if not args.no_open:
        subprocess.run(['/usr/bin/open', str(target)], check=True)


if __name__ == '__main__':
    main()

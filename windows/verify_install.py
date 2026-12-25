"""Check a clean test installation against the files staged for this build."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def verify_install(app, payload):
    for name in ('PRIVACY.md', 'CODE_SIGNING.md'):
        if (app / name).read_bytes() != (ROOT / name).read_bytes():
            raise ValueError(f'Installed policy differs from source: {name}')
    expected = (payload / 'dependency-inventory.json').read_bytes()
    if (app / 'dependency-inventory.json').read_bytes() != expected:
        raise ValueError('Installed inventory differs from the build')
    inventory = json.loads(expected)
    if inventory['cadence'] != (ROOT / 'VERSION').read_text().strip():
        raise ValueError('Wrong inventory version')
    packages = {item['name'].lower() for item in inventory['python_packages']}
    if not {'pyqt5', 'yt-dlp', 'mutagen'} <= packages:
        raise ValueError('Required Python dependencies missing from inventory')
    # NSIS creates the uninstaller independently of the staged payload.
    files = {p.relative_to(app).as_posix(): p for p in app.rglob('*')
             if p.is_file() and p.suffix.lower() in ('.dll', '.exe', '.pyd')
             and p != app / 'Uninstall.exe'}
    hashes = inventory['native_sha256']
    if not {'runtime/pythonw.exe', 'bin/deno.exe', 'bin/media/ffmpeg.exe'} <= files.keys():
        raise ValueError('Missing bundled tools')
    if files.keys() != hashes.keys():
        raise ValueError(f'Unexpected or missing files: {files.keys() ^ hashes.keys()}')
    for name, path in files.items():
        with path.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != hashes[name]:
                raise ValueError(f'Installed file differs from build: {name}')
    print(f'Checked both policies, {len(packages)} packages and {len(files)} native file hashes')


if __name__ == '__main__':
    verify_install(Path(sys.argv[1]), ROOT / 'build/windows/payload')

"""Build the Windows x64 installer with Python 3.11+, uv and NSIS 3."""
import base64
import hashlib
import json
from importlib.metadata import distributions
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import subprocess
import tarfile
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BUILD = ROOT / 'build' / 'windows'
APP = BUILD / 'payload'
VERSION = (ROOT / 'VERSION').read_text().strip()


def fetch(url, algorithm, digest):
    cache = BUILD / 'cache'
    cache.mkdir(parents=True, exist_ok=True)
    archive = cache / url.rsplit('/', 1)[1]
    if not archive.exists():
        print('Downloading', archive.name, flush=True)
        partial = archive.with_suffix('.part')
        with urllib.request.urlopen(url, timeout=120) as source, partial.open('wb') as out:
            shutil.copyfileobj(source, out)
        partial.replace(archive)
    with archive.open('rb') as stream:
        actual = hashlib.file_digest(stream, algorithm).digest()
    if actual != digest:
        archive.unlink()
        raise ValueError(f'Checksum mismatch for {archive.name}')
    return archive


def install_runtime():
    python = fetch(
        'https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip',
        'sha256', bytes.fromhex('9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38'))
    deno = fetch(
        'https://registry.npmjs.org/@deno/win32-x64/-/win32-x64-2.9.9.tgz',
        'sha512', base64.b64decode('8SHHdnMa5+71OWTIGf2bcGFVqMkhwTLWW9EFVixL7Js6aMr+oAik9tHbk5aV0Sinwrg4+UnOPSBq9zoF47nnqA=='))

    runtime = APP / 'runtime'
    with zipfile.ZipFile(python) as archive:
        archive.extractall(runtime)
    # Embedded Python uses this allowlist instead of user site-packages and PYTHONPATH.
    (runtime / 'python313._pth').write_text('python313.zip\n.\nLib/site-packages\n..\n')
    site = runtime / 'Lib' / 'site-packages'
    subprocess.run([
        'uv', 'pip', 'install', '--target', site, '--link-mode', 'copy',
        '--python-platform', 'x86_64-pc-windows-msvc', '--python-version', '3.13',
        '--only-binary', ':all:', '-r', HERE / 'requirements.txt',
    ], check=True)
    for scripts in ('Scripts', 'bin'):
        if (site / scripts).is_dir():
            shutil.rmtree(site / scripts)
    (site / '.lock').unlink(missing_ok=True)

    media = APP / 'bin' / 'media'
    media.mkdir(parents=True)
    with tarfile.open(deno) as archive, (media.parent / 'deno.exe').open('wb') as out:
        shutil.copyfileobj(archive.extractfile('package/deno.exe'), out)
    ffmpeg, = (site / 'imageio_ffmpeg' / 'binaries').glob('ffmpeg-*.exe')
    ffmpeg.replace(media / 'ffmpeg.exe')

    # Ship the Qt modules used by Cadence and both native and offscreen platforms.
    qt = site / 'PyQt5' / 'Qt5'
    for folder in ('qml', 'translations', 'qsci'):
        if (qt / folder).exists():
            shutil.rmtree(qt / folder)
    for plugin in (qt / 'plugins').iterdir():
        if plugin.is_dir() and plugin.name not in ('platforms', 'imageformats', 'iconengines', 'styles'):
            shutil.rmtree(plugin)
    for platform in (qt / 'plugins' / 'platforms').glob('*.dll'):
        if platform.stem not in ('qoffscreen', 'qwindows'):
            platform.unlink()
    # Python supplies vcruntime. Keep the matching C++ libraries from the Qt wheel.
    for library in (qt / 'bin').glob('*.dll'):
        if library.stem not in ('Qt5Core', 'Qt5Gui', 'Qt5Widgets', 'Qt5Svg',
                                'msvcp140', 'msvcp140_1', 'msvcp140_2', 'concrt140',
                                'libEGL', 'libGLESv2', 'd3dcompiler_47', 'opengl32sw'):
            library.unlink()
    for module in qt.parent.glob('*.pyd'):
        if module.name.split('.')[0] not in ('QtCore', 'QtGui', 'QtWidgets', 'sip'):
            module.unlink()
    for required in (qt / 'bin/msvcp140.dll', qt / 'plugins/platforms/qwindows.dll',
                     qt / 'plugins/platforms/qoffscreen.dll', qt / 'plugins/iconengines/qsvgicon.dll'):
        if not required.is_file():
            raise FileNotFoundError(required)


def build_installer():
    # Capture the actual resolved wheel versions, including indirect dependencies.
    site = APP / 'runtime' / 'Lib' / 'site-packages'
    packages = []
    for dist in distributions(path=[str(site)]):
        meta = dist.metadata
        packages.append({'name': meta['Name'], 'version': dist.version,
                         'license': meta.get('License-Expression') or meta.get('License') or 'REVIEW',
                         'license_files': meta.get_all('License-File') or []})
    if not packages:
        raise RuntimeError('Missing Python dependency metadata')
    inventory = {'cadence': VERSION, 'python_packages': sorted(packages, key=lambda p: p['name']),
                 'native_sha256': {}}
    for path in sorted(APP.rglob('*')):
        if path.suffix.lower() in ('.exe', '.dll', '.pyd') and path.is_file():
            with path.open('rb') as stream:
                inventory['native_sha256'][path.relative_to(APP).as_posix()] = hashlib.file_digest(
                    stream, 'sha256').hexdigest()
    (APP / 'dependency-inventory.json').write_text(json.dumps(inventory, indent=2) + '\n', encoding='utf-8')
    # Keep the review files separate from the installer ZIP submitted for signing.
    review = BUILD / 'review'
    review.mkdir(exist_ok=True)
    shutil.copy2(APP / 'dependency-inventory.json', review)
    (review / 'signpath.xml').write_text(f'''<artifact-configuration xmlns="http://signpath.io/artifact-configuration/v1">
  <zip-file>
    <pe-file path="Cadence-{VERSION}-Setup-x64.exe" product-name="Cadence"
             product-version="{VERSION}.0" file-version="{VERSION}.0">
      <authenticode-sign/>
    </pe-file>
  </zip-file>
</artifact-configuration>
''', encoding='utf-8')
    # Remove only packaged files, even if someone saved downloads inside the app folder.
    with (BUILD / 'remove-files.nsh').open('w', encoding='utf-8-sig') as manifest:
        for path in sorted(APP.rglob('*'), reverse=True):
            name = str(PureWindowsPath(path.relative_to(APP))).replace('$', '$$')
            command = 'RMDir' if path.is_dir() else 'Delete'
            print(f'{command} "$INSTDIR\\{name}"', file=manifest)
    (BUILD / 'version.nsh').write_text(f'!define VERSION "{VERSION}"\n')
    shutil.copy2(HERE / 'setup.nsi', BUILD)
    compiler = shutil.which('makensis')
    if not compiler and os.name == 'nt':
        compiler = Path(os.environ['ProgramFiles(x86)']) / 'NSIS' / 'makensis.exe'
    if not compiler:
        raise SystemExit('Install NSIS 3 and add makensis to PATH.')
    subprocess.run([compiler, '/V2' if os.name == 'nt' else '-V2', 'setup.nsi'],
                   cwd=BUILD, check=True)
    dist = ROOT / 'dist'
    dist.mkdir(exist_ok=True)
    installer = dist / f'Cadence-{VERSION}-Setup-x64.exe'
    (BUILD / installer.name).replace(installer)
    if os.name == 'nt':
        # Read the compiled resources, not just the source version declarations.
        subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
                        "$ErrorActionPreference='Stop'; "
                        "$v=(Get-Item -LiteralPath $env:CADENCE_SETUP).VersionInfo; "
                        "if ($v.ProductName -cne 'Cadence' -or "
                        "$v.ProductVersion -cne $env:CADENCE_EXPECTED -or "
                        "$v.FileVersion -cne $env:CADENCE_EXPECTED) "
                        "{ throw 'Unexpected Cadence installer metadata' }"],
                       env={**os.environ, 'CADENCE_SETUP': str(installer),
                            'CADENCE_EXPECTED': VERSION + '.0'}, check=True)
    with installer.open('rb') as stream:
        checksum = hashlib.file_digest(stream, 'sha256').hexdigest()
    installer.with_suffix('.exe.sha256').write_text(f'{checksum}  {installer.name}\n')
    print(f'Built {installer} ({installer.stat().st_size // 1048576} MiB)')


if __name__ == '__main__':
    if not re.fullmatch(r'\d+\.\d+\.\d+', VERSION):
        raise ValueError('Expected a numeric major.minor.patch version')
    if APP.exists():
        shutil.rmtree(APP)
    APP.mkdir(parents=True)
    for source in ('dwn.py', 'engine.py', 'cadence.svg', 'arrow.svg', 'LICENSE', 'PRIVACY.md', 'CODE_SIGNING.md'):
        shutil.copy2(ROOT / source, APP)
    shutil.copy2(HERE / 'cadence.ico', APP)
    install_runtime()
    build_installer()

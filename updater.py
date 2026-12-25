"""Network, signature and package handling for the Debian updater (no Qt)."""
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parent
INSTALLED_ROOT = Path('/opt/cadence')
PUBLIC_KEY = ROOT / 'update-public-key.pub'
API = 'https://api.github.com/repos/felisanod/cadence-audio/releases/latest'
RELEASES = 'https://github.com/felisanod/cadence-audio/releases/download'
MAX_PACKAGE = 1024 * 1024 * 1024
MAX_SIGNATURE = 16 * 1024
MAX_RESPONSE = 2 * 1024 * 1024
TIMEOUT = 20
PACKAGE = 'cadence-audio'
VERSION_RE = re.compile(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\Z')


class UpdateError(Exception):
    pass


def version_tuple(version):
    if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
        raise UpdateError('Expected a numeric major.minor.patch version.')
    return tuple(map(int, version.split('.')))


def current_version():
    version = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
    version_tuple(version)
    return version


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    package_url: str
    signature_url: str
    size: int
    signature_size: int


class HTTPSRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != 'https':
            raise UpdateError('Refusing a non-HTTPS update redirect.')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_https(url, *, api=False):
    if urlsplit(url).scheme != 'https':
        raise UpdateError('Refusing a non-HTTPS update URL.')
    headers = {'User-Agent': 'Cadence-Desktop-Updater'}
    if api:
        headers.update({'Accept': 'application/vnd.github+json',
                        'X-GitHub-Api-Version': '2022-11-28'})
    return build_opener(HTTPSRedirects()).open(Request(url, headers=headers), timeout=TIMEOUT)


def parse_release(payload, installed):
    # A release is usable only when both exact, platform-specific assets exist.
    if not isinstance(payload, dict):
        raise UpdateError('Unexpected GitHub release response.')
    if payload.get('draft') or payload.get('prerelease'):
        return None
    tag = payload.get('tag_name')
    if not isinstance(tag, str):
        raise UpdateError('Release version is missing.')
    version = tag.removeprefix('v')
    if version_tuple(version) <= version_tuple(installed):
        return None
    assets = payload.get('assets')
    if not isinstance(assets, list):
        raise UpdateError('Release assets are missing.')
    filename = f'{PACKAGE}_{version}_amd64.deb'

    def asset(name, limit):
        matches = [a for a in assets if isinstance(a, dict) and a.get('name') == name]
        if len(matches) != 1:
            raise UpdateError(f'The release does not contain exactly one {name}.')
        item = matches[0]
        expected = f'{RELEASES}/{tag}/{name}'
        size = item.get('size')
        if item.get('browser_download_url') != expected:
            raise UpdateError('Unexpected update asset URL.')
        if type(size) is not int or not 0 < size <= limit:
            raise UpdateError('Update asset size is invalid.')
        return expected, size

    package_url, size = asset(filename, MAX_PACKAGE)
    signature_url, signature_size = asset(filename + '.sig', MAX_SIGNATURE)
    notes = payload.get('body')
    return Release(version, notes[:8000] if isinstance(notes, str) else '',
                   package_url, signature_url, size, signature_size)


def check(installed):
    try:
        with open_https(API, api=True) as response:
            data = response.read(MAX_RESPONSE + 1)
        if len(data) > MAX_RESPONSE:
            raise UpdateError('GitHub release response is too large.')
        return parse_release(json.loads(data), installed)
    except HTTPError as exc:
        if exc.code == 404:
            return None  # No published release yet.
        raise UpdateError(f'GitHub update check failed (HTTP {exc.code}).') from exc


def download_asset(url, path, expected_size, limit, progress=lambda value: None):
    if not 0 < expected_size <= limit:
        raise UpdateError('Update asset size is invalid.')
    received = 0
    with open_https(url) as source, path.open('xb') as target:
        while True:
            block = source.read(256 * 1024)
            if not block:
                break
            received += len(block)
            if received > expected_size:
                raise UpdateError('Update download is larger than expected.')
            target.write(block)
            progress(received * 100 // expected_size)
    if received != expected_size:
        raise UpdateError('Update download is incomplete.')


def verify_signature(package, signature, key):
    if not key.is_file():
        raise UpdateError('No trusted update signing key is installed.')
    result = subprocess.run(
        ['/usr/bin/openssl', 'dgst', '-sha256', '-verify', str(key),
         '-signature', str(signature), str(package)],
        capture_output=True, timeout=120,
    )
    if result.returncode:
        raise UpdateError('Update signature verification failed.')


def deb_field(package, field):
    result = subprocess.run(['/usr/bin/dpkg-deb', '-f', str(package), field],
                            check=True, capture_output=True, text=True, timeout=30)
    return result.stdout.strip()


def validate_package(package, installed, expected=None):
    if deb_field(package, 'Package') != PACKAGE or deb_field(package, 'Architecture') != 'amd64':
        raise UpdateError('This package is not Cadence for Debian amd64.')
    version = deb_field(package, 'Version')
    if (expected is not None and version != expected) or version_tuple(version) <= version_tuple(installed):
        raise UpdateError('Package version does not match a newer Cadence release.')
    return version


def download_and_install(release, installed, progress):
    # The privileged helper verifies a private copy again immediately before apt.
    with TemporaryDirectory(prefix='cadence-update-') as directory:
        package = Path(directory) / 'cadence-update.deb'
        signature = Path(directory) / 'cadence-update.deb.sig'
        download_asset(release.signature_url, signature, release.signature_size, MAX_SIGNATURE)
        download_asset(release.package_url, package, release.size, MAX_PACKAGE,
                       lambda value: progress(value, 'Downloading update'))
        progress(-1, 'Verifying signature and package')
        verify_signature(package, signature, PUBLIC_KEY)
        validate_package(package, installed, release.version)
        progress(-1, 'Waiting for system authorization and installation')
        result = subprocess.run(['/usr/bin/pkexec', str(INSTALLED_ROOT / 'install-update'),
                                 str(package), str(signature), release.version],
                                capture_output=True, text=True, errors='replace')
        if result.returncode == 126:
            raise UpdateError('Installation was cancelled.')
        if result.returncode:
            detail = (result.stderr or result.stdout).strip()[-1500:]
            raise UpdateError('Installation failed. ' + detail)

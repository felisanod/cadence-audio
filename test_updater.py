"""Offline tests for release lookup, signature checks and package validation."""
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError

if sys.platform != 'linux':
    raise unittest.SkipTest('Debian updater only')

import updater


def release_payload(version='1.3.2', prefix='v'):
    tag = prefix + version
    base = f'{updater.RELEASES}/{tag}/cadence-audio_{version}_amd64.deb'
    return {'tag_name': tag, 'body': 'New features',
            'assets': [{'name': f'cadence-audio_{version}_amd64.deb',
                        'browser_download_url': base, 'size': 2048},
                       {'name': f'cadence-audio_{version}_amd64.deb.sig',
                        'browser_download_url': base + '.sig', 'size': 384}]}


class ReleaseTests(unittest.TestCase):
    def test_version_order(self):
        release = updater.parse_release(release_payload('1.10.0'), '1.9.9')
        self.assertEqual(release.version, '1.10.0')
        self.assertIsNone(updater.parse_release(release_payload(), '1.3.2'))
        self.assertIsNone(updater.parse_release(release_payload(), '2.0.0'))
        self.assertEqual(updater.parse_release(release_payload(prefix=''), '1.3.1').version, '1.3.2')

    def test_prerelease_and_draft(self):
        for flag in ('prerelease', 'draft'):
            self.assertIsNone(updater.parse_release(dict(release_payload(), **{flag: True}), '1.0.0'))

    def test_missing_signature(self):
        payload = release_payload()
        payload['assets'].pop()
        with self.assertRaises(updater.UpdateError):
            updater.parse_release(payload, '1.3.1')

    def test_reject_wrong_url_oversize_duplicate_and_invalid_version(self):
        for field, value in [('browser_download_url', 'http://example.org/file.deb'),
                             ('size', updater.MAX_PACKAGE + 1), ('size', True)]:
            payload = release_payload()
            payload['assets'][0][field] = value
            with self.assertRaises(updater.UpdateError):
                updater.parse_release(payload, '1.3.1')
        payload = release_payload()
        payload['assets'].append(payload['assets'][0])
        with self.assertRaises(updater.UpdateError):
            updater.parse_release(payload, '1.3.1')
        with self.assertRaises(updater.UpdateError):
            updater.parse_release(release_payload('1.3.2-beta'), '1.3.1')

    def test_check_uses_api_and_handles_no_release(self):
        with patch.object(updater, 'open_https', return_value=io.BytesIO(json.dumps(release_payload()).encode())) as get:
            self.assertEqual(updater.check('1.3.1').version, '1.3.2')
            get.assert_called_once_with(updater.API, api=True)
        with patch.object(updater, 'open_https', side_effect=HTTPError(updater.API, 404, 'Not Found', {}, None)):
            self.assertIsNone(updater.check('1.3.1'))
        with patch.object(updater, 'open_https', side_effect=HTTPError(updater.API, 403, 'Forbidden', {}, None)):
            with self.assertRaises(updater.UpdateError):
                updater.check('1.3.1')

    def test_https_redirect_rejects_downgrade(self):
        with self.assertRaises(updater.UpdateError):
            updater.HTTPSRedirects().redirect_request(None, None, 302, '', {}, 'http://example.org/')

    def test_download_size_enforced(self):
        with TemporaryDirectory() as temp:
            for content, size, valid in [(b'abc', 3, True), (b'ab', 3, False), (b'abcd', 3, False)]:
                dest = Path(temp) / 'test'
                with patch.object(updater, 'open_https', return_value=io.BytesIO(content)):
                    if valid:
                        updates = []
                        updater.download_asset('https://example.org/a', dest, size, 10, updates.append)
                        self.assertEqual(dest.read_bytes(), content)
                        self.assertEqual(updates[-1], 100)
                    else:
                        with self.assertRaises(updater.UpdateError):
                            updater.download_asset('https://example.org/a', dest, size, 10)
                dest.unlink()

    def test_failed_verification_never_authorizes_install(self):
        release = updater.parse_release(release_payload(), '1.3.1')
        with patch.object(updater, 'download_asset'), \
                patch.object(updater, 'verify_signature', side_effect=updater.UpdateError('invalid signature')), \
                patch.object(updater.subprocess, 'run') as run:
            with self.assertRaises(updater.UpdateError):
                updater.download_and_install(release, '1.3.1', lambda *args: None)
            run.assert_not_called()


class SignatureTests(unittest.TestCase):
    def test_valid_signature_and_tampering(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            key, pub, package, signature = [root / file for file in ('private.pem', 'public.pem', 'test.deb', 'test.sig')]
            subprocess.run(['/usr/bin/openssl', 'genpkey', '-algorithm', 'RSA',
                            '-pkeyopt', 'rsa_keygen_bits:2048', '-out', str(key)],
                           check=True, capture_output=True)
            subprocess.run(['/usr/bin/openssl', 'pkey', '-in', str(key), '-pubout',
                            '-out', str(pub)], check=True, capture_output=True)
            package.write_bytes(b'cadence update')
            subprocess.run(['/usr/bin/openssl', 'dgst', '-sha256', '-sign', str(key),
                            '-out', str(signature), str(package)], check=True)
            updater.verify_signature(package, signature, pub)
            package.write_bytes(b'tampered update')
            with self.assertRaises(updater.UpdateError):
                updater.verify_signature(package, signature, pub)
            with self.assertRaises(updater.UpdateError):
                updater.verify_signature(package, signature, root / 'missing.pub')

    def test_real_deb_metadata(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            debian = root / 'stage' / 'DEBIAN'
            debian.mkdir(parents=True)
            pkg = root / 'test.deb'
            for name, arch, version, valid in [
                    ('cadence-audio', 'amd64', '1.3.2', True),
                    ('cadence-audio', 'arm64', '1.3.2', False),
                    ('other', 'amd64', '1.3.2', False),
                    ('cadence-audio', 'amd64', '1.3.1', False),
                    ('cadence-audio', 'amd64', '1.3.3', False)]:
                (debian / 'control').write_text(
                    f'Package: {name}\nVersion: {version}\nArchitecture: {arch}\n'
                    'Maintainer: Test <test@example.org>\nDescription: test\n')
                subprocess.run(['/usr/bin/dpkg-deb', '--build', str(debian.parent), str(pkg)],
                               check=True, capture_output=True)
                if valid:
                    self.assertEqual(updater.validate_package(pkg, '1.3.1', '1.3.2'), version)
                else:
                    with self.assertRaises(updater.UpdateError):
                        updater.validate_package(pkg, '1.3.1', '1.3.2')


if __name__ == '__main__':
    unittest.main()

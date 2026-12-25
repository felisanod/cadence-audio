# Windows release checklist

[Desktop source](https://github.com/felisanod/cadence-audio/tree/desktop) · [Build workflow](../.github/workflows/debian.yml) · [Code signing policy](../CODE_SIGNING.md) · [Privacy policy](../PRIVACY.md)

## Release status

- [v1.3.1](https://github.com/felisanod/cadence-audio/releases/tag/v1.3.1) is the published unsigned Windows installer. The maintainer reported a SmartScreen or unknown-publisher warning. No specific antivirus detection was reported. The published setup file has SHA-256 `7a7896f4ada533e0f834183280a32d18b324542dffe5ef67957de5930bc5c60e`. Compare the reported file with that digest if it becomes available. Investigate any named detection separately.
- [v1.3.2](https://github.com/felisanod/cadence-audio/releases/tag/v1.3.2) is a published, immutable Debian release. The Windows candidate is for testing only. Do not attach it to that release, move the tag or publish it unsigned.
- After approval, use a new version and a reviewed desktop commit. Plan the Windows installer and the matching Debian package and signature together. See [GitHub's immutable release rules](https://docs.github.com/en/code-security/concepts/supply-chain-security/immutable-releases).

## Before applying

1. Check the roles in the code signing policy. Confirm multi-factor authentication for both contributors on GitHub and for each SignPath account. Record confirmation privately. Never share recovery codes or credentials.
2. Review the [Foundation conditions](https://signpath.org/terms), including project ownership, release history and component licensing. Use actual release and adoption evidence. Resolve outstanding security reports.
3. Inspect the Windows review artifact from a passing run. The inventory records declared Python package licenses and native file hashes. It excludes the NSIS-generated uninstaller. Inspect Python, Qt, PyQt, FFmpeg and codecs, Deno, yt-dlp and plugins, Mutagen, NSIS and Microsoft runtime files for license terms, notices, source availability and any system-library exceptions. An inventory alone cannot establish eligibility.
4. The repository license covers Cadence's own code. [PyQt](https://www.riverbankcomputing.com/software/pyqt/) is available under GPL and commercial terms. Confirm distribution obligations and ask the Foundation about eligibility under its dual-licensing rules before applying.
5. Verify the homepage and download page links to both policies. Review installation and removal on Windows. The owner can then [apply for SignPath](https://signpath.org/apply).

## After approval

Use the [GitHub integration](https://docs.signpath.io/trusted-build-systems/github) with the approved organization, project and signing policy. Restrict signing to reviewed release refs and require manual approval by the listed Windows approver. Cadence does not submit signing requests automatically.

- Use both artifacts from the same passing **desktop push**. Check the source commit, workflow, run number and artifact ID. Never use a pull request build for signing.
- Open `cadence-windows-review-<run>`. It contains `dependency-inventory.json` and a generated `signpath.xml` template. Validate the [artifact configuration](https://docs.signpath.io/artifact-configuration/reference) in SignPath. Check that the exact installer filename, product name and four-part product and file versions match the build. Only the outer installer may be signed.
- Use the artifact ID for `cadence-windows-x64-<run>` in the approved signing request. The checksum inside this ZIP describes the unsigned file. Discard it after signing.

## Verify before publishing

From the repository root, put the returned installer under `dist`. Run PowerShell with the expected certificate subject from the approved publisher record. Verify the publisher independently of the file being checked.

```powershell
$version = (Get-Content VERSION -Raw).Trim()
$file = Get-Item ".\dist\Cadence-$version-Setup-x64.exe" -ErrorAction Stop
$expected = Read-Host 'Approved publisher certificate subject'
$sig = Get-AuthenticodeSignature -FilePath $file.FullName
if (!$expected -or $sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -cne $expected) {
    throw 'Verify the signature and publisher before release'
}
if ($file.VersionInfo.ProductName -cne 'Cadence' -or
    $file.VersionInfo.ProductVersion -cne "$version.0" -or
    $file.VersionInfo.FileVersion -cne "$version.0") {
    throw 'Unexpected product name or version'
}
$hash = (Get-FileHash $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $($file.Name)" | Set-Content -Encoding ascii "$($file.FullName).sha256"
```

Test installation, launch, privacy text, shortcuts, and removal of the signed installer on Windows. Confirm saved media and preferences survive. In a draft GitHub release, attach the verified installer, its new checksum, the matching [signed Debian files](../README.md#debian-in-app-updates) and release notes. Check the download list before publishing. Include the app's purpose, signing status, [Code signing policy](https://github.com/felisanod/cadence-audio/blob/desktop/CODE_SIGNING.md) and [Privacy policy](https://github.com/felisanod/cadence-audio/blob/desktop/PRIVACY.md).

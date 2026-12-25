# Windows release checklist

**Application scope:** [Cadence desktop](https://github.com/felisanod/cadence-audio/tree/desktop), [Windows installer example](https://github.com/felisanod/cadence-audio/releases/tag/v1.3.1), [build workflow](../.github/workflows/debian.yml), [Code signing policy](../CODE_SIGNING.md), [privacy policy](../PRIVACY.md).

## Before applying

- Confirm the proposed roster, enable MFA for all GitHub and SignPath users, and review the [Foundation conditions](https://signpath.org/terms). Record genuine release history and adoption evidence. Do not claim approval in advance.
- Review the report that Windows flagged v1.3.1. Obtain the exact alert, file hash and detection name, investigate the affected file and document the result before requesting trust.
- Inspect dependency-inventory.json in the Windows installation directory. This records resolved wheel metadata and hashes of packaged native files. It does not certify license compliance. Review all bundled code, including Python, PyQt5, Qt, FFmpeg and its codecs, Deno, yt-dlp and plugins, Mutagen, NSIS and Microsoft runtime files. Check upstream source, notices, applicable source distribution obligations and any system library exemptions.
- The repository LICENSE covers the project's own code. [PyQt](https://riverbankcomputing.com/software/pyqt) offers GPL and commercial licensing. Confirm distribution terms for the combined application and ask the Foundation about eligibility under its dual-licensing rules before applying. Do not assume the top-level license covers the bundle.
- Add the release text below to the Windows download page, including the existing v1.3.1 release with its actual unsigned status. Confirm the public homepage links work.
- [Apply](https://signpath.org/apply) using the repository owner's account. Do not submit Debian keys or personal credentials.

## After approval

Link the repository and trusted GitHub Actions workflow in SignPath. Limit the signing policy to reviewed release refs and require manual approval. Configure the exact setup file in the workflow artifact ZIP using the [artifact configuration reference](https://docs.signpath.io/artifact-configuration/reference). Example for version 1.3.2, subject to validation in SignPath:

```xml
<artifact-configuration xmlns="http://signpath.io/artifact-configuration/v1">
  <zip-file>
    <pe-file path="Cadence-1.3.2-Setup-x64.exe" product-name="Cadence" product-version="1.3.2.0" file-version="1.3.2.0">
      <authenticode-sign/>
    </pe-file>
  </zip-file>
</artifact-configuration>
```

Update the filename and both version restrictions together per build. Never select bundled third-party binaries for signing. The workflow's original checksum covers the unsigned file. After signing, verify the returned file and generate a fresh checksum before publishing:

```powershell
$file = Get-Item .\Cadence-1.3.2-Setup-x64.exe
$sig = Get-AuthenticodeSignature -FilePath $file.FullName
if ($sig.Status -ne 'Valid') { throw 'Invalid signature' }
$sig.SignerCertificate.Subject
# Confirm the expected publisher against the approved certificate before continuing.
$hash = (Get-FileHash $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $($file.Name)" | Set-Content -Encoding ascii "$($file.FullName).sha256"
```

## Windows release text

Cadence saves supported media links as MP3 audio or MP4 video. Setup adds per-user shortcuts and an uninstall entry. Chrome cookie access is optional. Remove Cadence through Settings > Apps.

[Code signing policy](https://github.com/felisanod/cadence-audio/blob/desktop/CODE_SIGNING.md) · [Privacy policy](https://github.com/felisanod/cadence-audio/blob/desktop/PRIVACY.md)

Windows signing status: unsigned. Replace this line only after verifying the signed installer and publisher.

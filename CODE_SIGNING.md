# Code signing policy

The [Windows v1.3.1 installer](https://github.com/felisanod/cadence-audio/releases/tag/v1.3.1) is unsigned. The Windows v1.3.2 candidate is for testing only. Cadence has no SignPath approval or signed Windows release yet. Debian package signatures are independent of Windows code signing.

Read the [Privacy policy](PRIVACY.md) for information about downloads, optional browser access, local settings and update checks.

## Team responsibilities

| Role | Maintainer | Responsibility |
| --- | --- | --- |
| Windows author and committer | [@felisanod](https://github.com/felisanod) | Maintain the desktop app, installer and build workflow. |
| Windows reviewer | [@felisanod](https://github.com/felisanod) | Review contributions, including dependencies and build changes, before including them in a Windows release. |
| Windows signing approver | [@felisanod](https://github.com/felisanod) | Check the source, build and artifact, then manually approve or reject each signing request. |
| Android contributor | [@TONNIE-devlpr](https://github.com/TONNIE-devlpr) | Work on Android. This role has no Windows signing authority. |

All team members must use multi-factor authentication on GitHub and SignPath. Confirm this before enrollment. Update this roster before granting signing authority.

## Windows release controls

1. Review the exact source revision, workflow, installer, dependency inventory and licenses. Investigate any reported security alerts.
2. Use a passing GitHub-hosted build of the reviewed desktop commit. Verify the commit, workflow, run and artifact ID in SignPath.
3. Limit signing to the Cadence installer with the expected product name and versions. Exclude bundled third-party executables and libraries from signing requests.
4. Require manual approval for each request. Verify the returned file's Authenticode signature and approved publisher. Test installation, launch and removal on Windows. Generate checksums from the final signed installer.
5. Publish through [GitHub Releases](https://github.com/felisanod/cadence-audio/releases) with an accurate signing status, description, and links to this policy and the privacy policy.

## Future SignPath attribution

The following credit applies only to releases actually signed through the program.

Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by [SignPath Foundation](https://signpath.org/)

Report suspicious releases through [GitHub Issues](https://github.com/felisanod/cadence-audio/issues). Include the version, file hash and alert text. Remove private paths and never post account credentials or cookies. The maintainer will pause affected releases and investigate reports.

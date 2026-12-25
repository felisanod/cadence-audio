# Code signing policy

Cadence distributes Windows installers through [GitHub Releases](https://github.com/felisanod/cadence-audio/releases). The Windows installer in v1.3.1 is unsigned. No SignPath approval or signature is claimed. The following attribution applies only to future releases actually signed through the program:

Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by [SignPath Foundation](https://signpath.org/)

See the [Privacy policy](PRIVACY.md) for network requests, optional browser access and stored preferences.

## Responsibilities

The proposed single-maintainer arrangement needs owner confirmation before enrollment.

| Role | Proposed member | Responsibility |
| --- | --- | --- |
| Author and committer | [@felisanod](https://github.com/felisanod) | Maintain the source, build scripts and release branch. |
| Reviewer | [@felisanod](https://github.com/felisanod) | Review every outside contribution before merging, including changes to dependencies and CI. |
| Signing approver | [@felisanod](https://github.com/felisanod) | Manually review each request and approve or reject it in SignPath. |

All team members must use MFA on GitHub and SignPath. Update this roster before granting additional signing access.

## Windows release controls

1. Review the exact desktop commit, build workflow, installer changes, dependency inventory and licenses. Resolve malware reports and unexpected network behavior before requesting a signature.
2. Use a passing GitHub Actions build from the reviewed source. Verify the commit, workflow, run and artifact ID in SignPath. Never submit a local replacement or unreviewed pull request artifact.
3. Request Authenticode signing only for the Cadence setup executable. Restrict the product name to Cadence and the version to the reviewed build in SignPath. Never separately sign bundled upstream executables or libraries under Cadence's identity.
4. Require manual approval for each signing request. Check that the downloaded result has a valid Authenticode signature and the expected publisher. Test installation, launch and removal on Windows. Generate the published SHA-256 checksum from the **signed** file.
5. Describe the app, link this policy and the privacy policy, and identify the actual signing status in each release. A Debian .sig file is not a Windows signature.

Report suspicious releases to [the maintainer](https://github.com/felisanod/cadence-audio/issues) with the version and file hash. Never include cookies, account credentials or private links. Pause affected releases and cooperate with SignPath investigations.

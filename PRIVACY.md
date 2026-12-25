# Cadence privacy policy

This describes the desktop app. The Windows installer is a per-user installation. It adds files under LocalAppData, shortcuts and an uninstall entry. Removing the app through Windows Settings retains saved media and preferences.

## When you download media

Cadence passes the link you enter to [yt-dlp](https://github.com/yt-dlp/yt-dlp). It requests media, metadata, redirects and artwork from the selected service and associated hosts. These requests can disclose your IP address, the requested URL, request headers and timing to those services. A download can contact several hosts. Only enter links you are authorized to use.

**Use Chrome cookies** is optional and initially off. When selected, yt-dlp reads the local Chrome cookie store and may send matching cookies to requested sites. Sites can associate the request with your signed-in account. Leave it off for public links. The choice resets on restart or when switching services. Disabling it does not revoke an existing browser session.

Cadence saves quality, mode and folder preferences locally. It writes downloaded files and may embed artwork, lyrics and track metadata. Temporary processing uses local files. Python, PyQt, FFmpeg and Deno support the local application and media processing. Cadence does not operate an analytics or media relay server.

## Update requests

The Windows build currently has no Cadence update check. On Debian, updater-enabled builds contact GitHub at startup, daily while running and on manual checks. GitHub receives normal connection information including the IP address and updater user agent. Postponement preferences are saved locally. Package downloads require user approval. GitHub also hosts release downloads.

## External service policies

[YouTube and Google](https://policies.google.com/privacy) · [TikTok](https://www.tiktok.com/legal/privacy-policy) · [Instagram and Facebook](https://www.facebook.com/privacy/policy/) · [X](https://x.com/en/privacy) · [SoundCloud](https://soundcloud.com/pages/privacy) · [GitHub](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement)

For questions, [open an issue](https://github.com/felisanod/cadence-audio/issues) without including sensitive data.

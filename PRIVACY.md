Cadence privacy policy
======================

Previews and downloads
----------------------

Pasting a link checks its format locally. When you choose Preview or start a download, Cadence contacts the selected service. The service and its media, redirect and artwork providers can receive your IP address, request headers, the requested URLs and the time of the request. Preview fetches details and artwork without saving a media file. Cadence does not run a media relay or analytics service.

"Use Chrome cookies" is optional and off by default. Leave it off for public links. If you enable it, yt-dlp reads the local Chrome cookie store and can send matching cookies to the requested sites. Those sites may associate requests with your signed-in account. Cadence clears the choice when you switch services or restart the app. Turning it off does not sign you out of Chrome.

Files on your computer
----------------------

Cadence stores your folder, quality and format preferences locally. It uses temporary files to process media with FFmpeg and may embed artwork, lyrics and track metadata in downloaded files. Deno runs JavaScript used for supported downloads.

Windows Setup installs Cadence under LocalAppData for your account and adds Start menu and desktop shortcuts. Removing Cadence in Settings > Apps keeps your downloads and preferences.

Updates
-------

The Windows version does not check for Cadence updates. Debian builds with the updater check GitHub at startup, daily while running and when you request a check. GitHub receives connection information including your IP address and the updater's user agent. Cadence stores postponement preferences locally and asks before downloading a package.

Service privacy policies
------------------------

YouTube and Google https://policies.google.com/privacy

TikTok https://www.tiktok.com/legal/privacy-policy/

Instagram and Facebook https://www.facebook.com/privacy/policy/

X https://x.com/en/privacy

Pinterest https://policy.pinterest.com/en/privacy-policy

SoundCloud https://soundcloud.com/pages/privacy

GitHub https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement

Questions
---------

Open an issue at https://github.com/felisanod/cadence-audio/issues without sharing private links, cookies or account details.

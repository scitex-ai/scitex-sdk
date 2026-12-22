Font Awesome Free 6.5.0 (LICENSE: icons CC BY 4.0, fonts OFL 1.1, code MIT).
Fetched 2026-12-23 from https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.0/
and compared with https://cdn.jsdelivr.net/npm/@fortawesome/fontawesome-free@6.5.0/.

- webfonts/*.woff2: unchanged
- css/all.min.css: the release file (sha256 c880eb3d25c765d399840aa204fec22b3230310991089f14781f09a35ed80b8a)
  without its TrueType sources; every browser we support reads WOFF2

Shipped in the package because a browser runs no script of a page while a
stylesheet is on its way: with cdnjs not answering, an app's page stayed dead,
and an app opened without internet had no icons.

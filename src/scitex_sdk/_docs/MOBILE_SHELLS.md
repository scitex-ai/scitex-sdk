# iPhone and Android apps from a web app

`scitex-sdk mobile create` writes two small native projects that show your
app's own web address. The pages stay as they are; the frame around them is a
real app: icon, offline screen, back gesture, file upload and download.

```bash
scitex-sdk mobile create ./phone \
    --name "My App" --url https://apps.example.org/my-app/ \
    --app-id org.example.myapp --icon icon.png --accent-color '#1a2a40'
```

- `phone/ios/App.xcodeproj` opens in Xcode 16 or later (iOS 17 and later).
- `phone/android` opens in Android Studio (Android 11 and later).

A folder that already holds something is refused. `--dry-run` checks the input
and writes nothing. `--json` prints what was written.

## Values from the manifest

With `--app-dir src/my_app` the command reads `_django/manifest.json`. The name
is the `label`; the colour is `accent_color` when it is a colour such as
`#1a2a40`. The rest goes into an optional `mobile` block. A flag wins over it.

```json
"mobile": {
  "url": "https://apps.example.org/my-app/",
  "app_id": "org.example.myapp",
  "accent_color": "#1a2a40",
  "permissions": {"camera": "To scan the label of a sample."}
}
```

- **`app_id`** can never change after the first upload to a store. Small
  letters, digits and dots only, because each store refuses another character.
- **`permissions`**: `camera`, `microphone`, `location`. A page may ask for
  these only when they are listed; the text is what the user reads. All other
  requests are denied.
- **The icon** is a PNG of 1024x1024 pixels without transparency, from `--icon`
  or `_mobile/icon.png`.

## Changing the shell for one app

Put files into `_mobile` next to `_django`. Each one is copied over the shared
project under the same path: a new name adds a file, a known name replaces it.

```
src/my_app/
  _django/
  _mobile/
    icon.png
    ios/App/OfflineView.swift            # replaces the shared offline screen
    android/app/src/main/res/...         # adds or replaces resources
```

Files are copied as they are, so a replaced `App.xcconfig`, `Info.plist` or
`build.gradle.kts` must contain its own app id and settings. The security rules
below hold for the shared shell; an override can break them.

Keep the generated folder out of version control and create it again after an
SDK update. The store version is in `ios/App.xcconfig` and
`android/app/build.gradle.kts`.

## What the shell does

| Situation | iPhone | Android |
|---|---|---|
| Link to the app's own https host | stays inside | stays inside |
| Any other link, `mailto:`, `tel:` | system browser or app | the same |
| Back | swipe from the edge | back button or gesture |
| No connection | own screen with a retry button | the same |
| File upload | photos, camera, files | files and photos |
| File download | the user picks the place | the Downloads folder |
| Link to a file on another host | system browser | the same |
| File that the page made itself (`blob:`) | downloaded | **not saved**; a message says so |
| Light and dark | bars take the page's background | the same |
| Sign-in | the site's cookies are kept | the same |

A web app with a service worker can answer without a connection. Then its own
page is shown instead of the offline screen, so its text should fit that case.

Only the exact host is inside. `www.example.org` is another host than
`example.org`.

The system's light or dark setting is never forced on the page, and the page's
choice is never forced on system dialogs.

## Security

- https only, no cleartext exception on either system.
- No JavaScript bridge: a page cannot call native code.
- Pages cannot read files of the phone. A file is given only by the file dialog.
- Web inspection exists in debug builds only.
- Android copies the sign-in neither to a backup nor to a new phone.
- On Android a download sends each host only its own cookies, also after a
  redirect.
- iOS lets the user take a photo for a file field, and closes an app that has
  no camera text at that moment. The iOS project therefore always has a camera
  and a microphone text. Pages still cannot open the camera themselves.
- iOS never answers a page that asks for the location of an app without a
  location text. The shell therefore puts a small script into the page that
  refuses at once. It is the only script the shell adds.

## Open points

- **Sign-in with Google.** Google refuses embedded web views, and the shell
  opens it in the system browser. The browser does not share cookies with the
  app, so the app stays signed out. The same holds for every sign-in on another
  site. To close this, the app must open `ASWebAuthenticationSession` (iOS) or a
  Custom Tab (Android), and the server must give back a short-lived, single-use
  code that the shell exchanges for a session. The server part does not exist
  yet. Until then, use a sign-in that stays on the app's own host.
- **Push notifications.** The place is marked `PUSH:` in `AppDelegate.swift` and
  `MainActivity.kt`. They need store accounts and a server part.
- **Sharing.** The place is marked `SHARE:` in `WebViewController.swift` and
  `MainActivity.kt`.
- **Google Play.** The project targets Android 14 (API 34). Google Play asks for
  a newer target for new apps: raise `compileSdk`, `targetSdk` and the Android
  plugin before an upload.
- **Signing.** The projects have no signing identity. Choose your team in Xcode
  and your key in Android Studio.
- **Store review.** Apple can refuse an app that is only a web page (guideline
  4.2). Push, sharing or another native part helps.

## Passkeys inside the app

A page in the shell can use passkeys only when the app and the domain name each
other: on iOS the Associated Domains entitlement (`webcredentials:<host>`) and
`/.well-known/apple-app-site-association` on the host; on Android
`/.well-known/assetlinks.json` and WebAuthn switched on in the WebView. Both
need the app's signing identity, so they come with the store accounts. Until
then people sign in inside the app with name and password.

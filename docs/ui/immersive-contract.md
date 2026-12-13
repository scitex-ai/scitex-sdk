# Immersive contract

Rule: an app that needs the whole screen asks for it. It never hides the
host's chrome itself. The app sets one attribute on `<html>`, and every
layer of chrome hides itself while the attribute is there:

```html
<html data-stx-immersive="scroll">   <!-- any non-empty value; the app clears it to end -->
```

| Who | Does what |
| --- | --- |
| The app (e.g. Live Paper) | Sets `data-stx-immersive` and later removes it. Its value lists why, space-separated: `full` while its full-screen view is open, `scroll` while a phone reader scrolls the content down. The app never reads or styles host elements. |
| The SDK | `app/app-header.css` hides the app header (`[data-stx-app-header]`, `.stx-app-header`). |
| The host (e.g. the hub) | Hides its own chrome: the global header, the dock and the agent launcher (the hub's `host-immersive.css`). |

**Bringing the chrome back:** the app removes the attribute. Live Paper does
this when the reader scrolls up, reaches the top, taps the top edge of the
screen, or leaves full screen.

**Layout:** hiding the chrome frees height. An app that fits itself to the
viewport measures again when the attribute changes, for example with a
`MutationObserver` on `document.documentElement` filtered to
`data-stx-immersive`.

**Scope:** desktop apps should not set it for scrolling; it is for phones and
for an explicit full-screen view. Nothing else in the page may set or read it.

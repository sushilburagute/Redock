# Brand

| File | Use it for |
| --- | --- |
| `icon.svg` | The app icon, above 32 pixels |
| `icon-small.svg` | The icon at 32 pixels and under, and the favicon |
| `logo-light.svg`, `logo-dark.svg` | The icon and name, on light and on dark backgrounds |
| `avatar.png` | A profile picture, such as a GitHub organization's |
| `social-preview.png` | The card shown when someone shares the repo's link |

The colors are coral `#F25A38` to `#D43F1E`, cream `#F7F4EC` to `#E6E0D3`, and charcoal `#2B2E33` to `#111214`.
The name is set in Inter and saved as outlines, so it needs no font.

After changing an SVG, run `node brand/build.mjs`. It redraws the pictures here, the Windows and Mac icons,
the favicon and the installer's pictures. Don't edit those by hand. The logos hold their own copy of the icon.

GitHub only takes the social preview by hand: **Settings > General > Social preview**.

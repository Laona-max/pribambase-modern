# Changelog

Pribambase Modern is a modified version of Pribambase 2.6.1 by lampysprites. Modifications by Laona-max.

## 2.9.0 — 2026-11-26 (beta)

- English and Traditional Chinese interface on both sides. Blender follows its interface language (Traditional Chinese shows Chinese, other languages show English) and its Translate options (interface, tooltips, reports, new data). The Aseprite extension has a Language setting in Edit > Pribambase Settings…: Automatic (follows Aseprite's language), 繁體中文 or English.
- All interface text is now written in English in the source; the Chinese text is kept in one table per side (`pribambase/i18n.py`, `client/I18n.lua`) and is the same as in 2.8.4.
- Names of objects, images and other data shown in panels are no longer translated by Blender (for example an image named "Image").
- New planes and materials made by Apply Texture to Object are named like Blender's own new data: with the New Data translation option on in Traditional Chinese they end in 平面 / 材質 as before, otherwise in Plane / Material. The description of a new animation frame property follows the tooltip language. Existing data is never renamed or changed.
- Author information: `bl_info` lists lampysprites as original author and Laona-max for this version; the Aseprite extension lists Laona-max as contributor and publisher, lampysprites as author.
- New public README in English and Traditional Chinese, this changelog, and the GPL license text at the top of the source tree.
- Outdated notes in the Chinese guides were corrected.
- The READMEs and guides explain the two questions Aseprite asks the first time (Run Script, and Security for the WebSocket connection), which answers Pribambase needs, and what each checkbox does. The extension has always worked this way; only the documentation is new.
- Sync behaviour, the identifiers stored in .blend files and the protocol (27) are unchanged.

Tested on macOS: 32 automated tests in Blender 5.3.0 (background mode), 11 automated checks in Aseprite 1.3.18.6 (batch mode), and a check by hand in the Blender 5.3.0 and Aseprite 1.3.18.6 windows: panels and tooltips in both languages, connecting, a new canvas, pixel sync (tested with a fill), the UV reference and its wait during a selection, and the language setting. Opening .aseprite files, animation and layer sync, and Purge were not checked by hand.

## 2.8.4 — 2026-11-26

- Sync panel shows the connection state in one line and no longer shows the version.
- Apply Texture to Object: removed fixed notes from the panel; they are in the button tooltips.

## 2.8.3 — 2026-11-25

- Removed the Pixel Grid button, operator and keymap entry. It duplicated the grid of the Pixel Workflow add-on and set the scene unit system to None.

## 2.8.2 — 2026-11-24

- Purge: no longer stops halfway with the default options or with Animations unchecked; selecting a spritesheet without its main sprite no longer deletes unrelated actions; selecting a spritesheet now removes it; layer images are removed once each, only from their own node group.
- Remove Animation tolerates a partly deleted setup.
- UV reference line thickness now works on macOS (Metal ignored the line width); lines stay solid pixels.
- The build skips macOS `._` metadata files; the version is set in one place in `build.py`; the source archive includes the tests.

## 2.8.1 — 2026-11-16

- UV reference updates are queued and applied later. While Aseprite has a selection (for example during a rotation) the reference layer waits until you deselect; when another command has the document locked, the update is retried instead of reporting an error.

## Earlier local versions (before 2.8.1)

- Runs on Blender 5.2 and newer, with the Python packages it needs bundled for Apple silicon and Python 3.13.
- The add-on and the extension check each other's protocol version (27), so they do not work with the original Pribambase.
- Apply Texture to Object (2.8.0): connect an existing image, an image file or a new Aseprite canvas to the active object's material, optionally on a new plane. The original Add Sprite plane tools and New Pixel Material were disabled.
- Sync data is queued and applied in small steps on Blender's main thread.
- Traditional Chinese interface (until 2.9.0 the only language).

# Pribambase Modern

[繁體中文說明](README.zh-TW.md)

Paint pixel art textures in Aseprite and see them on your models in Blender as you draw. Pribambase Modern is a modified version of [Pribambase](https://lampysprites.itch.io/pribambase) 2.6.1 by lampysprites, updated for Blender 5. It is **not** an official release of Pribambase; please report problems with this version here, not to the original author.

**Version 2.9.0 — beta.**

## Before you install

- **Apple silicon Macs only.** The Blender add-on bundles compiled Python packages for macOS on Apple silicon (arm64) and for the Python 3.13 that ships inside Blender. It cannot be installed on Windows, Linux, Intel Macs or a Blender with a different Python version.
- **Testing so far (macOS only):** automated offline tests in Blender 5.3.0 (background mode) and automated checks in Aseprite 1.3.18.6 (batch mode). Version 2.9.0 was also checked by hand in the Blender 5.3.0 and Aseprite 1.3.18.6 windows: panels and tooltips in English and Chinese, connecting, a new canvas, pixel sync (tested with a fill), the UV reference and its wait during a selection, and the language setting. Opening .aseprite files, animation and layer sync, and Purge have not been checked by hand with this version. Save your work before trying it, and keep backups.

## Requirements

- Apple silicon Mac
- Blender 5.2 or newer (tested with 5.3.0)
- Aseprite 1.3.18.6 or newer (scripting API 41), built with WebSocket support (the official builds are)

## Install

Download both files from the release page and install both: the two halves only work together when they are the same version.

**Blender add-on** — `Pribambase_Modern_2.9.0_Blender_macOS_arm64.zip`

1. In Blender, open Edit > Preferences > Add-ons.
2. Open the menu at the top right of the Add-ons page and choose **Install from Disk…**, then pick the zip file. Do not unpack it.
3. Enable **Pribambase Modern**.

**Aseprite extension** — `Pribambase_Modern_2.9.0_Aseprite.aseprite-extension`

1. Double-click the file, or in Aseprite use Edit > Preferences > Extensions > Add Extension.
2. Confirm, then restart Aseprite.

To update from an earlier version, remove the old add-on and extension first, then install both new files and restart Blender and Aseprite.

## Connect Blender and Aseprite

1. In Blender's 3D Viewport, press N and open the **Pribambase** tab. In the **Sync** panel, click **Connect**.
2. In Aseprite, choose **File > Pribambase Sync** (it is listed with the export commands). A small sync window opens.
3. Both sides now show that they are connected. Both use port 34613 by default; if you change it, change it on both sides (Blender: add-on preferences; Aseprite: Edit > Pribambase Settings…).

### Aseprite's script questions

Aseprite asks before an extension runs a script and before a script opens a network connection. With a fresh Aseprite setup you will see two questions the first time:

1. **Run Script** — "Do you want to run the following script?", with the path of `Sync.lua` or `Settings.lua` in the extension folder. It appears each time you open **Pribambase Sync** or **Pribambase Settings…**, because the extension opens these windows by running those scripts. Choose **Run**.
   - **Don't show this alert again** turns this question off for every script in Aseprite, not only for Pribambase. You can turn it back on in Edit > Preferences > Alerts > *Show alert when we try to run a script*.
   - The same question may also appear with no script path after **Add to Blendfile** on a document that has never been saved. Pribambase only uses it to refresh the tab name, and no script is run. You can choose **Run**.
2. **Security** — "The following script: …/extensions/pribambase/Sync.lua wants to open a WebSocket connection to this URL: http://localhost:34613". It appears when the sync window connects. Choose **Allow to Open Connections**; **Stop Script** stops the sync window without connecting. The address is the Server and Port from Pribambase Settings; by default that is Blender on this computer (localhost, port 34613).
   - **Don't show this specific alert again for this script** is enough for Pribambase: Aseprite remembers that this script may open connections and stops asking. Aseprite stores this for the script and the kind of access, not for the address, so it also covers a different server or port set later.
   - **Give full trust to this script** is not needed. It lets the script read and write files, run commands, open connections and load libraries without asking (the button changes to **Give Script Full Access**). Aseprite identifies the script by its file path, so the trust also applies to whatever file is at that path later, including future versions of the extension.

## Basic workflow

1. In Blender, select a mesh object and choose its material slot.
2. In **Pribambase > Edit**, under **Apply Texture to Object**, pick a source:
   - **Use Existing Blender Image…** — an image already in the .blend file
   - **Choose Image File…** — an image file or an .ase/.aseprite file
   - **New Aseprite Canvas…** — a new canvas in Aseprite (needs the connection)
3. The image is connected to the material's Base Color and Alpha. Your UVs are not changed. **Add Plane** puts the image on a new plane instead; **New Material** uses a fresh basic material.
4. Paint in Aseprite. The pixels update in Blender.

To keep painting a texture that is already on a model, select the model and click the texture's name under **Material Textures → Aseprite**.

**UV reference:** check **Show UV** in Aseprite's sync window to get the model's UV layout as a reference layer. While you have a selection in Aseprite (for example while rotating a selection), the reference layer waits and updates after you deselect. This is on purpose, so the update never interferes with a transform.

**Animation:** check **Animation** in Aseprite's sync window (or enable it from the Image Editor's Sprite menu), then in Blender select the object and use **Pribambase > Animation > Animate** to play the spritesheet with a UV animation.

**Saving:** Blender and Aseprite save separately. Save the .blend file in Blender and the .aseprite file in Aseprite; being connected or synced does not save either of them.

## Language

The interface is available in English and Traditional Chinese.

- **Blender** follows Edit > Preferences > Interface > Language: Traditional Chinese shows Chinese, every other language shows English. The Translate options there (Interface, Tooltips, Reports, New Data) are respected.
- New planes and materials made by Apply Texture to Object are named like Blender's own new data: with Translate > New Data on in Traditional Chinese they end in 平面 / 材質, otherwise in Plane / Material. Data that already exists is never renamed.
- **Aseprite**: Edit > Pribambase Settings… > Language. **Automatic** follows Aseprite's own interface language (Traditional Chinese shows Chinese, other languages show English); you can also pick 繁體中文 or English. Dialogs change right away; menu names change after Aseprite restarts.

Detailed guides in Traditional Chinese: [使用說明.txt](使用說明.txt) (quick start) and [功能說明.txt](功能說明.txt) (every feature).

## Known limitations

- Apple silicon Macs and Blender's Python 3.13 only (see above).
- **Apply Texture to Object** works on the active object and its current material slot with a single image. Spritesheets, separate-layer images, UDIM tiles and movies use the older sprite workflows instead. Animation sync and layer sync cannot be combined.
- With an .aseprite file, a placeholder image may be connected first; the real pixels arrive once Aseprite sends them.
- Layers with HSL/HSV blend modes can look different from Aseprite when layers are synced separately.
- The Armory engine integration has not been tested with this version.
- **Purge** (in the Image Editor's Sprite Info panel) deletes data. Save a backup first.

## Building from source

The source for the Blender add-on is in `pribambase/`, the Aseprite extension in `client/`. `python3 build.py` checks the locked wheels in `build-wheels/` against `dependency-lock.json`, unpacks them to `pribambase/vendor/`, and writes both installers and a source archive to `../outputs/Pribambase_Modern_<version>/`. It writes next to the source folder, so build from a copy.

Tests, each in an isolated profile so your own settings are untouched:

```sh
BLENDER_USER_RESOURCES=<empty temp folder> blender -b --factory-startup --python-exit-code 1 --python tests/blender_offline.py
ASEPRITE_USER_FOLDER=<empty temp folder>/ aseprite -b --script-param client=client --script tests/aseprite_i18n.lua
```

The Blender tests need `build.py` to have run once (for `pribambase/vendor/`).

## Changes from Pribambase 2.6.1

This version was modified by Laona-max in November 2026. The main changes are:

- Runs on Blender 5.2 and newer, with native packages for Apple silicon and Python 3.13 bundled.
- Both halves check that they speak the same protocol version, so this version does not work with the original Pribambase add-on or extension.
- **Apply Texture to Object**: connect an existing image, an image file or a new Aseprite canvas to a material, optionally on a new plane. The original plane and pixel-material tools are disabled.
- UV reference updates wait while Aseprite has a selection or the document is busy.
- Sync is queued and applied in small steps; fixes to Purge and UV line thickness on macOS.
- The pixel grid tool was removed.
- English and Traditional Chinese interface on both sides.

See [CHANGELOG.md](CHANGELOG.md) for details.

## License and credits

- Original Pribambase by lampysprites: <https://lampysprites.itch.io/pribambase>. The original copyright notices are kept in the source files.
- Pribambase Modern is distributed under the GNU General Public License version 3; see [LICENSE](LICENSE). The Blender add-on and the Aseprite extension each include a copy as `COPYING`.
- Modifications by Laona-max.

The Blender add-on bundles these Python packages (their license files are included in the add-on under `pribambase/vendor/`):

| Package | Version | License |
| --- | --- | --- |
| aiohttp | 3.14.5 | Apache-2.0 AND MIT (includes llhttp, MIT) |
| aiohappyeyeballs | 2.7.1 | PSF-2.0 |
| aiosignal | 1.4.0 | Apache-2.0 |
| attrs | 26.1.0 | MIT |
| frozenlist | 1.8.0 | Apache-2.0 |
| idna | 3.20 | BSD-3-Clause |
| multidict | 7.2.1 | Apache-2.0 |
| propcache | 0.5.4 | Apache-2.0 |
| yarl | 1.25.1 | Apache-2.0 |

## Reporting problems

Open an issue at <https://github.com/Laona-max/pribambase-modern/issues>. Include your Blender and Aseprite versions, what you did, and any error shown in the Sync panel (click **Details**) or in Aseprite's sync window.

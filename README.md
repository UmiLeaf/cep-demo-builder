![C:Ep Demo iOS Builder](docs/banner.png)

[![Build Status](https://github.com/UmiLeaf/cep-demo-builder/actions/workflows/build-ipa.yml/badge.svg)](https://github.com/UmiLeaf/cep-demo-builder/actions/workflows/build-ipa.yml)
![Version 1.20 (Build 40)](https://img.shields.io/badge/version-1.20_(build_40)-1C1F24?style=flat-square&labelColor=FF690B)
![AppID 4576510 Demo](https://img.shields.io/badge/Steam_Demo-AppID_4576510-1C1F24?style=flat-square)
[![License: MIT (Builder Code)](https://img.shields.io/badge/license-MIT_(Builder_Code)-1C1F24?style=flat-square)](LICENSE)

[Русский](#сборка-на-русском) | [English](#how-to-build)

Cloud GitHub Actions builder that compiles the free **Casualties: Unknown Demo** (Steam AppID `4576510`, 5 of 11 layers) into an unsigned iOS ARM64 Metal IL2CPP `.ipa` (`C:Ep Demo`, version `1.20`, build `40`) **without requiring a Steam login**.
Full **C:Ep v1.20** touch UI, controls, HUD layout editor, and **Russian (`ru-RU`) localization** are built into the demo patch pack.

If you own the full 11-layer game on Steam (`AppID 4576490`), use [UmiLeaf/cep-ios-builder](https://github.com/UmiLeaf/cep-ios-builder) instead.
This repository distributes zero raw game assets, zero Steam binaries, zero decompiled C# source files, and zero prebuilt `.ipa` files.

---

## Highlights (v1.20 Demo + RU Localization)

- **No Steam Login Required**: Upload a `.zip` of your free Steam **Casualties: Unknown Demo** folder (`gofile.io`, `pixeldrain.com`, `dropbox.com`, `drive.google.com`, or any direct HTTPS URL) and trigger the GitHub Actions workflow. An optional `steam_qr` mode is also available for `AppID 4576510`.
- **Full v1.20 Controls & HUD Rework**: Transparent circular touch rings with subtle 1px pixel shadows, dynamic left/right hand-swap icons (`body.handSlot`), Black / White / Orange (`#FF690B`) palette, 68x68 9-slice top bar tiles, **Safe Area (`mobile_safe_area`)** notch/Home-Indicator slider, and updated HUD Layout Editor.
- **Full Russian Localization (`ru-RU`)**: Carries over the complete v1.20 Russian translation adapted cleanly to the Demo schema alongside English (`EN`) and Simplified Chinese (`zh-CN`), with automatic OS language detection and instant in-game switching.
- **Side-by-Side Installation**: Uses separate bundle identifier `app.casual.unkown.demo` (`C:Ep Demo`), so it installs alongside full `C:Ep` (`app.casual.unkown`) without replacing saves or apps.

<table>
  <tr>
    <td align="center">
      <img src="docs/hud_v120_sheet.png" alt="C:Ep v1.20 Pixel HUD Rework Sheet" />
      <br />
      <sub>v1.20 touch HUD sprite atlas, transparent rings, dynamic hand-swap, and 9-slice top tiles (Black / White / #FF690B).</sub>
    </td>
  </tr>
</table>

---

## iOS Gameplay Preview

<table>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/ios_pod_flashlight.jpg" alt="C:Ep iOS Pod Flashlight Lighting" />
      <br />
      <sub>Pod exploration with Metal 2D directional lighting and touch HUD (v1.19, iPhone).</sub>
    </td>
    <td width="50%">
      <img src="docs/screenshots/ios_corridor_controls.jpg" alt="C:Ep iOS Virtual Joystick & Touch Controls" />
      <br />
      <sub>Facility sprint with virtual movement stick and adapted mobile layout (v1.19, iPhone).</sub>
    </td>
  </tr>
</table>

---

## Build Architecture

```mermaid
flowchart LR
    A["Demo ZIP URL (GoFile / Pixeldrain / Dropbox / GDrive / HTTPS)<br/>or Optional Steam QR (AppID 4576510)"] --> B["download_demo_zip.py<br/>Zip-Slip Guard + Root Detection"]
    B --> C["verify_demo_integrity.py<br/>Rejects Full Game 4576490 + PBKDF2 / HMAC Unlock"]
    U["Unity 2022.3.62f3 iOS Support<br/>(Cached macOS ARM64 Toolchain)"] --> C
    C --> D["prepare_ios_assets.py<br/>Metal Shaders + RGBA32 + v1.20 RU Locale"]
    C --> E["deploy_arm64/il2cpp<br/>ARM64 C++ Codegen & Metadata"]
    D --> F["clang++ (iphoneos SDK)<br/>IL2CPP + Trampoline + Mach-O Patch"]
    E --> F
    F --> G["Unsigned CEp Demo AOT 1.20.ipa<br/>(Bundle ID: app.casual.unkown.demo)"]
```

## Demo Integrity Gate & Scope

Because the free Steam Demo (`AppID 4576510`) contains no Steam DRM (`steam_api64.dll` is not shipped in the demo), `verify_demo_integrity.py` enforces strict Demo-only scope before unlocking `patches/managed_ios_pack.enc`:

| Check | Purpose | Rejected Inputs |
| :--- | :--- | :--- |
| Full-Game Rejection | Blocks `steam_api64.dll`, `com.rlabrecque.steamworks.net.dll`, `steam_appid.txt=4576490`, and unexpected plugins. | Paid Full Game (`AppID 4576490`) folders. |
| Crack / Loader Scan | Checks for emulator INI/DLL files, mod loaders, and emulator markers inside executables. | Goldberg, OnlineFix, CODEX, TENOKE, RUNE, CreamAPI, BepInEx, MelonLoader. |
| Crypto Key Binding | Derives `PBKDF2-HMAC-SHA256` (200,000 iters) + `HMAC-SHA256` + `BLAKE2b` keys from the 4 official Demo binaries (`CasualtiesUnknown.exe`, `UnityPlayer.dll`, Demo `Assembly-CSharp.dll`, Demo `globalgamemanagers`). | Modified files, outdated builds, or non-demo assemblies. |
| 118-DLL SHA-256 Check | Verifies every reassembled Managed assembly before IL2CPP compilation and bundles only the 5-layer Demo `Assembly-CSharp.dll`. | Corrupt or mismatched assemblies. |

---

## Сборка на русском

Этот билдер собирает бесплатную демку **Casualties: Unknown Demo** (5 из 11 слоев, Steam AppID `4576510`) на базе **C:Ep v1.20** и сразу включает полный **русский перевод (`ru-RU`)** из v1.20.
Логин в Steam на GitHub Actions **не нужен**.

### Шаг 1. Подготовь ZIP с бесплатной демкой из Steam
1. Скачай бесплатную **Casualties: Unknown Demo** в Steam на ПК ([страница в Steam](https://store.steampowered.com/app/4576510)).
2. Открой папку установленной демки (обычно `Steam/steamapps/common/Casualties Unknown Demo`) и заархивируй ее в `.zip`.
3. Залей полученный `.zip` на любой удобный файлообменник без регистрации или с прямой ссылкой:
   - **GoFile** (`https://gofile.io/d/...`)
   - **Pixeldrain** (`https://pixeldrain.com/u/...`)
   - **Dropbox** (`https://www.dropbox.com/...`)
   - **Google Drive** (доступ "Все, у кого есть ссылка")
   - Любая прямая `https://` ссылка на `.zip`

### Шаг 2. Форк и запуск сборки
1. Нажми **Fork** в правом верхнем углу этой страницы.
2. Перейди во вкладку **Actions** в своем форке и разреши запуск воркфлоу, если GitHub попросит.
3. Открой **Build C:Ep Demo (Casualties Unknown Demo iOS AOT)** и нажми **Run workflow**.
4. Оставь `source_mode = zip_url`, вставь ссылку на архив в поле `demo_zip_url` и запусти сборку (при желании доступен запасной режим `steam_qr` для `AppID 4576510`).

### Шаг 3. Скачивание и установка на iPhone / iPad
1. Дождись завершения сборки на `macos-15` (обычно 12-20 минут).
2. В разделе **Artifacts** скачай **`CEp-Demo-AOT-1.20-iOS-Unsigned`**.
3. Достань `CEp Demo AOT 1.20.ipa` из архива и подпиши/установи его через **AltStore**, **SideStore**, **Sideloadly**, **Feather**, **ESign** или **TrollStore**.
4. Приложение ставится с отдельным Bundle ID (`app.casual.unkown.demo` / **C:Ep Demo**) и не мешает полной версии **C:Ep**.

---

## How to Build

### Step 1: Zip Your Steam Demo Folder
1. Install the free **Casualties: Unknown Demo** via Steam on Windows/Linux/macOS ([Steam Store](https://store.steampowered.com/app/4576510)).
2. Compress the installed game folder (`Casualties Unknown Demo`) into a `.zip` archive.
3. Upload the `.zip` to **GoFile**, **Pixeldrain**, **Dropbox**, **Google Drive** (public link), or any direct `https://` host.

### Step 2: Fork & Run Workflow
1. Click **Fork** in the upper-right corner.
2. Open the **Actions** tab on your fork and enable workflows if prompted.
3. Select **Build C:Ep Demo (Casualties Unknown Demo iOS AOT)** and click **Run workflow**.
4. Keep `source_mode = zip_url`, paste your link into `demo_zip_url`, and start the job (optional `steam_qr` mode for `AppID 4576510` is also included).

### Step 3: Download & Sideload
1. Wait for the `macos-15` runner to finish (~12-20 minutes).
2. Download the **`CEp-Demo-AOT-1.20-iOS-Unsigned`** artifact from the run summary.
3. Extract `CEp Demo AOT 1.20.ipa` and install/sign via **SideStore**, **AltStore**, **Sideloadly**, **Feather**, **ESign**, or **TrollStore**.

---

## Repository Layout

| Path | Role |
| :--- | :--- |
| `.github/workflows/build-ipa.yml` | Cloud `macos-15` workflow (`zip_url` default without Steam login + optional `steam_qr`), Unity iOS toolchain cache, verification, build, artifact upload, and cleanup. |
| `scripts/download_demo_zip.py` | Safe HTTPS / GoFile / Pixeldrain / Dropbox / Google Drive ZIP downloader with Zip-Slip protection and game-root auto-detection. |
| `scripts/verify_demo_integrity.py` | Demo integrity gate: blocks Full Game (`4576490`) files and crack/mod artifacts, unlocks the Demo pack, and verifies all 118 DLLs by SHA-256. |
| `scripts/prepare_ios_assets.py` | Converts Demo `CasualtiesUnknown_Data` shaders to Metal, compresses textures to RGBA32, installs `patches/ru-RU.json`, and applies mobile locale overrides. |
| `scripts/patch_macho_and_headers.py` | ARM64 Mach-O patcher for `SerializedFile::ReadMetadata<false/true>`. |
| `scripts/build_ios_macos.sh` | Apple Silicon `il2cpp` codegen + `xcrun --sdk iphoneos clang++` compilation, linking, ad-hoc signing, and IPA packaging. |
| `scripts/generate_encrypted_pack.py` | Maintainer packager producing `patches/managed_ios_pack.enc` bound to official Demo binaries (`AppID 4576510`). |
| `patches/` | Encrypted Demo mobile assembly pack (`managed_ios_pack.enc`), Demo-aligned v1.20 Russian translation (`ru-RU.json`), iOS Metal donor shader bundle (`shaders_ios.bundle`), and mobile locale overrides. |
| `native/` | iOS `Info.plist` (`C:Ep Demo` / `app.casual.unkown.demo`), `UnityFramework` headers, and adapted Unity Trampoline sources. |
| `assets/AppIcons/` | iPhone and iPad app icon PNG set. |
| `docs/` | Steam banner art, v1.20 HUD sheet, and iOS screenshots. |

## Credits & Legal

- **Game IP & Assets**: *Casualties: Unknown*, *Casualties: Unknown Demo*, promotional artwork in `docs/banner.png`, screenshots in `docs/screenshots/`, and game-derived icons in `assets/AppIcons/` remain the property of **Orsoniks**. Try the free demo (`AppID 4576510`) or buy the full game (`AppID 4576490`) on [Steam](https://store.steampowered.com/app/4576490).
- **Russian Localization**: `patches/ru-RU.json` builds on the work of the original Russian localization contributors for *Casualties: Unknown*, adapted to the Demo schema alongside Demo-specific keys and v1.20 mobile UI adjustments.
- **Unity Toolchain & Shaders**: `native/UnityFramework/`, Unity-derived trampoline overrides (`UnityAppController.mm`, `UnityViewControllerBase+iOS.mm`, `Filesystem.mm`), `patches/shaders_ios.bundle`, and runtime binaries fetched during builds belong to **Unity Technologies** and are governed by Unity's license terms.
- **Builder Scripts & Workflows (MIT)**: Original build scripts, GitHub Actions workflow, plist configuration, `docs/hud_v120_sheet.png`, and custom native compatibility shims (`iOSHapticsBridge.mm`, `UnityShims.cpp`, `Win32ToPosix_Compat.cpp`, bootstrap/crash logging in `MainApp/main.mm`) are licensed under the **MIT License** strictly as scoped in [LICENSE](LICENSE).
- **No Redistribution of Built IPAs**: Generated `CEp Demo AOT 1.20.ipa` artifacts combine user-supplied game assets and Unity runtime code; they are **NOT** covered by MIT, are solely for personal non-commercial testing on your own device, and must not be redistributed or published.
- **Non-Affiliation & Rightsholder Requests**: Independent community tool, not affiliated with or endorsed by Orsoniks, Valve Corporation, Unity Technologies, or Apple Inc. For rightsholder notices or takedown requests, see Section 6 of [LICENSE](LICENSE) or open a GitHub issue.

# Street Racing Syndicate — REA Reverse Engineering & Mods (`srs-rea`)

Incremental reverse-engineering documentation and reproducible binary patches for **Street Racing Syndicate (Steam PC)**, produced using **REA (Reverse Engineer Anything)** and **Ghidra 12.2**.

> **No copyrighted game files are included.** This repository stores only technical documentation, byte-level patch specifications (`patch.json`), and a verification/patching script (`tools/apply_patch.py`) that operates on your local Steam installation with automatic backups.

## Target Binary

| Property | Value |
| :--- | :--- |
| Game | Street Racing Syndicate (Steam PC) |
| Executable | `Bin\SRS.EXE` (default: `C:\Program Files (x86)\Steam\steamapps\common\Street Racing Syndicate\Bin\SRS.EXE`) |
| Architecture / Compiler | 32-bit x86 PE (`0x014C`), MSVC 7.1 (`MFC71` / `MSVCR71` / `Direct3D 9`), unpacked on disk |
| PE TimeDateStamp | `0x415C2ECB` (`2004-09-30T16:05:31Z`) |
| Embedded Build String | `Sep 21 2004 16:38:05` (`MP2FrontendState::Enter`) |
| File Size | `3,719,168` bytes |
| Original SHA-256 | `353a771378eb9b0e5e1f039e18a27b191621d41bd807f9ac85813b6f250c14d5` |

## Documentation & Mod Index

| ID | Title | Summary | Status |
| :--- | :--- | :--- | :--- |
| [00](docs/00-target-overview.md) | Target Overview | REA reconnaissance, PE section map, asset layout, and discovered boot/frontend symbols | Reference |
| [01](docs/01-intro-bypass.md) | Intro & Legal Screen Bypass | Skips `LEGALSCREEN1`/`LEGALSCREEN2`, unskippable `NAMCOSPLASH`, `Sting`, and `021.dat` trailer straight to **Press Start to Play** | Verified in-game |
| [02](docs/02-d3d9-mod-menu.md) | Direct3D 9 Overlay Mod Menu | `d3d9.dll` COM proxy HUD menu with Player Cash/Respect, HUD Toggle, Mouse-Look Free-Roam Camera, Vehicle Free-Flight, and Input Isolation | Built & Verified |
| [03](docs/03-nfsmw-black-edition-frontend.md) | NFSMW (2005) Black Edition Frontend | 16:9 D3D9 NFSMW Black Edition main menu replacement, `SRSV` DXT1 loops, `waveOut` UI audio, real `.SRS` profile I/O, and state suppression map | WIP (Backed Up) |

## Quick Start (`tools/apply_patch.py`)

Requires Python 3 (standard library only — zero third-party dependencies).

Check whether your local `SRS.EXE` is original, patched, or unrecognized:

```powershell
python tools/apply_patch.py status
```

Apply the intro bypass (validates `original_sha256` and every hunk, creates `SRS.EXE.bak` if missing, and verifies `patched_sha256`):

```powershell
python tools/apply_patch.py apply
```

Preview changes without modifying disk (`--dry-run`):

```powershell
python tools/apply_patch.py apply --dry-run
```

Revert back to the original executable from `SRS.EXE.bak`:

```powershell
python tools/apply_patch.py restore
```

If your Steam library is installed in a non-default location, pass `--target "D:\SteamLibrary\steamapps\common\Street Racing Syndicate\Bin\SRS.EXE"`.

## Repository Layout

```text
srs-rea/
├── README.md
├── .gitignore
├── docs/
│   ├── 00-target-overview.md
│   ├── 01-intro-bypass.md
│   ├── 02-d3d9-mod-menu.md
│   └── 03-nfsmw-black-edition-frontend.md
├── patches/
│   └── 01-intro-bypass/
│       └── patch.json
└── tools/
    └── apply_patch.py
```

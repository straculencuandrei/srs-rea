# 03 — NFSMW (2005) Black Edition Main Menu Frontend (WIP / Backed Up)

**Goal:** Replace the native 4:3 main menu of **Street Racing Syndicate (Steam PC)** with a 16:9 **Need for Speed: Most Wanted (2005) Black Edition** recreation rendered inside the `d3d9.dll` COM proxy overlay, complete with looping animated DXT1 background video, polyphonic `waveOut` UI SFX and theme audio, real `.SRS` career profile reading/creation, and seamless launch into Street Mode (Career) and Quick Race (Arcade).

**Status:** WIP — Built, verified offline via unit/smoke/PE checks, and live-booted against `SRS.EXE` (initializing frontend hooks, audio, video textures, and loading `AppleSOft.srs`). Backed up to `C:\Users\buzunar\Documents\SRS-ModMenu-NFSMW-backup\` for later debugging; active `SRS-ModMenu` and `Bin\d3d9.dll` (`297,984` bytes) are reverted to the pre-NFSMW state from [02](02-d3d9-mod-menu.md).

---

## 1. Phase 1 — Media Preparation & Virtual `1920x1080` Layout

Extracted and processed via `scripts/prepare_nfsmw_media.py` (archived in the backup directory) from `1920x1080 @ 60.000 fps` (`226.92s`) NFSMW Black Edition menu capture footage:

### 1.1 Burned-In HUD Cleanup (`clean_hud_overlay_rgb`)
- Early `cv2.inpaint` (`INPAINT_TELEA`) passes over the burned-in Russian NFSMW HUD regions produced visible polygonal specular cones across the garage floor reflections.
- Replaced inpainting with **smoothstep Gaussian-feathered sepia-carbon vignettes** over the upper-right logo zone (`x in [0.41..0.96], y <= 0.27`, 98% attenuation) and lower UI shelf (`y >= 0.52`, 99% attenuation), leaving the hero BMW M3 GTR + rising garage floor smoke clean and unobstructed behind the English 16:9 UI.

### 1.2 Packaged Runtime Assets (`nfsmw_assets\`)

| Asset File | Format | Size (bytes) | Role |
| :--- | :--- | ---: | :--- |
| `bg_press_start.srsv` | Custom `SRSV` v1 (`DXT1`, `640x360`, 60f @ 15fps) | `6,912,028` | Seamless crossfaded Press Start loop |
| `bg_main_menu.srsv` | Custom `SRSV` v1 (`DXT1`, `640x360`, 60f @ 15fps) | `6,912,028` | Seamless crossfaded Main Menu loop |
| `bg_hero.tga` | Uncompressed 32-bit BGRA (`1920x1080`) | `8,294,418` | Static fallback if `D3DFMT_DXT1` is unavailable |
| `grunge_overlay.tga` | Uncompressed 32-bit BGRA (`512x512`) | `1,048,594` | Tiled industrial carbon/scratch overlay |
| `black_edition_badge.tga` | Uncompressed 32-bit BGRA | `460,818` | Top-right Black Edition header emblem |
| `menu_theme.wav` | 48 kHz, 16-bit stereo PCM (`60.0s`) | `11,520,044` | Looping menu music bed |
| `move.wav` | 48 kHz, 16-bit stereo PCM (`0.058s`) | `11,180` | Cursor hover / movement tick |
| `select.wav` | 48 kHz, 16-bit stereo PCM (`0.24s`) | `46,124` | Confirm / selection chime |
| `back.wav` | 48 kHz, 16-bit stereo PCM (`0.18s`) | `34,604` | Cancel / back cue |
| `enter_world.wav` | 48 kHz, 16-bit stereo PCM (`0.78s`) | `149,804` | Enter-world transition swoosh |

**`SRSV` Container Layout:** Little-endian 28-byte header `<4sIIIIII` (`magic = "SRSV"`, `version = 1`, `width`, `height`, `frameCount`, `fps`, `format = 1` for `D3DFMT_DXT1`) followed by raw `((width/4)*(height/4)*8)`-byte DXT1 frame payloads.

### 1.3 Virtual `1920x1080` Screen Geometry
All UI coordinates in `NfsmwStateMachine` are defined in `1920x1080` virtual pixels and shared directly between D3D9 vertex generation and viewport-scaled mouse hit-testing:

| Screen Element | Virtual Rect `(x, y, w, h)` | Notes |
| :--- | :--- | :--- |
| Press Start Prompt Bar | `(560, 822, 800, 86)` | Slanted amber-bordered banner (`skew = 24px`) |
| Profile Row `v` (`0..5`) | `(175, 345 + v * 72, 820, 60)` | Lists real `<Documents>\Street Racing Syndicate\*.SRS` saves |
| `+ CREATE NEW ALIAS` Button | `(175, 362 + vis * 72, 820, 64)` | Opens inline creation modal |
| Create Alias Modal Panel / Input | `(560, 350, 800, 360)` / `(615, 472, 690, 68)` | Up to 15 chars; **Create** `(615, 610, 325, 60)`, **Cancel** `(980, 610, 325, 60)` |
| Main Menu Tab `i` (`0..4`) | `(540 + i * 258, 764, 242, 118)` | Slanted bar: `CAREER`, `QUICK RACE`, `OPTIONS`, `PROFILES`, `QUIT` |
| Options Row `r` (`0..7`) | `(260, 316 + r * 68, 1400, 56)` | Widescreen Hor+, Master/Music/SFX sliders, Mouse Sens, Invert Y, Native SRS Options, Apply & Back |
| Volume Slider Hit-Box (`r = 1..3`) | `(980, 330 + r * 68, 480, 28)` | Direct click & drag (`0%..100%` in 5% steps) |

---

## 2. Phase 2 — Reverse-Engineered `SRS.EXE` Frontend & Profile Architecture

Verified via **REA** + **Ghidra 12.2** against patched `SRS.EXE` (`ImageBase = 0x00400000`):

### 2.1 Global State Machine & Vtable Suppression Hooks

| Symbol / Global | Address / Offset | Role |
| :--- | :--- | :--- |
| `g_currentLeafState` | `0x007E8708` | Active `State*` (`+0x04` `char name[32]`, `+0x28` `State* parent`, `+0x38` `int32_t stage`) |
| `GSMenuManagerState*` | `0x007D2820` | Non-null while inside frontend / pause menus (callback `0x007E8718`) |
| `MP2Game::raceCars[0]` | `0x007708F4` | Non-null during active in-world driving |
| `g_gameClockSec` | `0x007E9804` | `float` game clock |
| `GSMenuManagerState::DrawMain` | `0x00734EB4` → `0x004F7270` | Suppressed **only** when leaf state is `PressStart*`, `ProfileOptions*`, or `MainMenuState` / `PCAutoSaveState` (preserves Garage, Dealership, Arcade Setup, Native Options, Pause, and Race HUDs) |
| `PressStartStateV2::DrawMain` | `0x00748B34` → `0x005B5ED0` | Short-circuited while NFSMW UI active |
| `PressStartStateV2::Main` | `0x00748B48` → `0x005B5FF0` | Keeps `+0xEB0` (`float` attract deadline) at `g_gameClockSec + 9999.0f`; sets `+0xEC5 = 1` (`uint8_t`) to advance |
| `ProfileOptionsState::DrawMain` | `0x0074965C` → `0x005BB5C0` | Short-circuited while NFSMW UI active |
| `ProfileOptionsState::Main` | `0x00749670` → `0x005BBAE0` | Returns `0` when NFSMW UI active to advance cleanly to `MainMenuState` |
| `MainMenuState::DrawMain` | `0x00749C9C` → `0x005BE1C0` | Short-circuited while NFSMW UI active |
| `MainMenuState::Main` | `0x00749CB0` → `0x005BF610` | Executes queued profile load/create, audio save, and button triggers safely on SRS's main thread |
| `MP2PCLoadGameState::DrawMain` | `0x00711B54` → `0x00402490` | Suppressed while in NFSMW menu screen |

**`MainMenuState` Button Fields (`ecx` inside `MainMenuState::Main`):**
- `+0xE40` (`uint8_t`): action trigger (`1` dispatches native handler `0x005BF470`)
- `+0xE44` (`int32_t`): selected button ID
- `+0xE4C`: Career / Street Mode (`0x005BEC20`)
- `+0xE50`: Quick Race / Arcade (`0x005BE4C0`)
- `+0xE54`: Multiplayer, `+0xE58`: Online, `+0xE5C`: Native Options (`0x005BF8B0`)

### 2.2 Profile Disk Enumeration, Load, Create & Save

| Symbol / Routine | Address | Convention & Purpose |
| :--- | :--- | :--- |
| `PathManager::GetDir` | `0x004038E0` | `__thiscall` (`RET 4`), singleton `0x00788A00`, init flag `0x00788A04 & 1`; index `1` returns `<Documents>\Street Racing Syndicate\` |
| `ProfileManager` | `0x00793018` | Loaded profile head `0x007D0C60`, count `0x007D0C68` (`< 4` max slots), active `0x0078F250` |
| `ProfileManager::RemoveProfile` | `0x004E9250` | `__thiscall` (`RET 4`) — clears existing profile slots before loading/creating |
| `ProfileManager::CreateProfile` | `0x004E8290` | `__thiscall` (`RET 0xC`: `name, giveStarterCar, flag`) — called with `(mgr, name, 0, 0xF3)` |
| `State::Change` | `0x005E5EC0` | `__cdecl(mainMenuState, 10, 0)` spawns `PCAutoSaveState` (`0x00401660`) to write `<name>.SRS` |
| GFS Profile Read / Validate / Load | `0x005E9AD0`, `0x005E9A30`, `0x005EA0E0`, `0x004EA530`, `0x005E9C20` | `__cdecl` — allocates 80,000-byte GFS buffer (`0.425f`), validates header/checksum, deserializes profile, frees buffer |
| Profile State Sync Fields | `0x0078F21D`, `0x0078F21E`, `+0xE0B0`, `+0xE0B4` | Marks active profile valid (`0x0078F21E = 1`, `0x0078F21D = 1`), slot index `+0xE0B4 = 0`, dirty byte `+0xE0B0 = 0` (load) or `1` (create) |

### 2.3 Audio & `SRS.cfg` Persistence

| Setting / Function | Address / Offset | Convention & Notes |
| :--- | :--- | :--- |
| Music Volume | `0x00770F68` (`int32_t`, `0..16300`) | Applied via `__cdecl 0x0049C010(vol)` (ducked to `0` while NFSMW menu music plays, restored before entering world) |
| SFX Volume | `0x00770F70` (`int32_t`, `0..16300`) | Applied via `__cdecl 0x005ECB40(vol)` (`0x007E9744`) |
| Voice / Engine Volume | `0x00770F6C` (`int32_t`, `0..16300`) | Applied via `__cdecl 0x0049A9F0(vol)` (`SoundManager + 0xD4`) |
| `SoundManager::SaveCfg` | `0x0049D180` | `__thiscall` (`RET 0`) on `*0x00788A48` after updating `+0x04` (music), `+0x08` (sfx), `+0x0C` (voice) |

---

## 3. Phase 3 — Plugin Components & Verification Snapshot

- **Modules Built (in backup):**
  - `src/frontend/nfsmw_state.{h,cpp}`: Pure C++17 screen/input state machine (`PressStart` → `ProfileSelect`/`CreateProfileModal` → `MainMenu` → `Options` → `TransitionToGame` → `Inactive`).
  - `src/frontend/nfsmw_audio.{h,cpp}`: Dynamic `LoadLibraryW("winmm.dll")` 48 kHz stereo `waveOut` software mixer (`move`, `select`, `back`, `enter_world`, looping `menu_theme`).
  - `src/frontend/nfsmw_assets.{h,cpp}`: `D3DPOOL_MANAGED` TGA loader, `CheckDeviceFormat(D3DFMT_DXT1)` streaming `SRSV` video texture updater, and 3-tier `ANTIALIASED_QUALITY` condensed font atlases (`Display` 52px, `Heading` 28px, `Body` 19px).
  - `src/frontend/nfsmw_renderer.{h,cpp}`: Full-screen 16:9 slanted NFSMW D3D9 renderer with `IDirect3DStateBlock9` preservation, amber sweep animations, corner reticles, custom pointer cursor, and diagonal transition shutter wipe.
- **Offline Build & Test Results (from backed-up `d3d9.dll`, `397,824` bytes):**
  - `menu_tests.exe`: passed all `MenuController` and `NfsmwStateMachine` tests.
  - `d3d9_smoke_test.exe` (both default and `SRS_NFSMW_PREVIEW=1` with live `.srsv`/`.tga`/`.wav` loading): passed (`Present + Reset + Release`).
  - `asi_smoke_test.exe`: passed (`IAT hook + Present + Reset + Release`).
  - REA PE audit on NFSMW `d3d9.dll`: all 17 ordinals (`20..21`, `24..38`) exported; imports strictly `USER32.dll`, `GDI32.dll`, `KERNEL32.dll` (zero `d3d9.dll`, `winmm.dll`, or `shell32.dll` static imports).
- **Live Boot Evidence (`live_srs_overlay.log` captured from `SRS.EXE` at `15:05:38`):**

```text
[15:05:38.867] Widescreen: Native resolution override 1152x864 -> 1920x1080 (aspect 1.778, Hor+ enabled).
[15:05:39.030] IDirect3D9::CreateDevice(Adapter=0, DevType=1, Focus=00110B22, Flags=0x40, 1920x1080, Windowed=0) -> hr=0x00000000
[15:05:39.032] srs::game::Initialize: attached to SRS.EXE (base=0x00400000, camHook=1, hudHook=1, inputHook=1, projHook=1, feHooks=1).
[15:05:39.151] NfsmwAudio: initialized 48kHz stereo waveOut mixer (themeFrames=2880000).
[15:05:39.197] NfsmwAssets: loaded hero=1 grunge=1 badge=1 pressVid=1 menuVid=1.
[15:05:54.381] NFSMW LoadProfile('AppleSOft') -> OK (73253 bytes).
```

### Next Debugging Checklist (When Restoring from Backup)
1. Instrument `Hook_MainMenuState_Main`, `ReadGameScreenStateRaw()`, and `TriggerMainMenuButtonRaw` with leaf state name + stage logging around `PressStart` → `ProfileSelect` → `MainMenu` → `Career`/`QuickRace` so the post-`LoadProfile` transition and fullscreen mouse/keyboard behavior after `15:05:54` are visible in `srs_overlay.log`.
2. Verify in `SRS.EXE` whether `ProfileOptionsState::Main` returning `0` vs letting `ProfileOptionsState` finish cleanly affects downstream `MainMenuState` button IDs (`+0xE4C`/`+0xE50`/`+0xE5C`) or profile flags.
3. Verify fullscreen exclusive (`Windowed=0`) cursor coordinate clamping (`WM_MOUSEMOVE` / `WM_INPUT` raw deltas) when navigating the Main Menu and Career entry transition.

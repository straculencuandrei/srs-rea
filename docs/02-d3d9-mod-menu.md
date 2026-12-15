# 02 — Direct3D 9 Overlay Mod Menu (Player, Camera, World, Controls)

**Goal:** Build a lightweight, open-source C++17 (x86) Direct3D 9 proxy overlay (`d3d9.dll`) for **Street Racing Syndicate (Steam PC)** that renders a keyboard-navigated in-game HUD menu without patching `SRS.EXE` on disk, and wires real-time quality-of-life, machinima camera, and vehicle free-flight controls.

**Status:** Built, verified via unit + D3D9 proxy smoke tests and REA PE inspection, and installed to `Bin\d3d9.dll` (source maintained in `SRS-ModMenu`).

---

## 1. Proxy Architecture & Process Safety

1. **Loader mechanism (`d3d9.dll` COM proxy):**
   - `SRS.EXE` statically imports `d3d9.dll!Direct3DCreate9`. Dropping a custom 32-bit `d3d9.dll` into `Bin\` loads it automatically via Windows DLL search order.
   - Exports all 17 unmangled `d3d9.dll` functions at exact `SysWOW64\d3d9.dll` ordinals (`20..21`, `24..38`) with zero `d3d9.lib` self-import cycles and `/MT` static CRT (imports strictly `USER32.dll`, `GDI32.dll`, `KERNEL32.dll`).
   - Supports optional chaining to `d3d9_chain.dll` before falling back to `%SystemRoot%\SysWOW64\d3d9.dll`.
2. **In-game rendering (`IDirect3DDevice9::Present`):**
   - Renders a custom `512x256` `D3DPOOL_MANAGED` GDI `Segoe UI` font/rect atlas in a single `DrawPrimitiveUP` pass, preserving and restoring `IDirect3DStateBlock9` (`D3DSBT_ALL`), RenderTarget 0, DepthStencil, and Viewport.
3. **Runtime signature guard (`SRS.EXE` verification):**
   - Before dereferencing any game global, patching vtable pointers, or subclassing the window, the proxy checks `OptionalHeader.SizeOfImage >= 0x003F0000` and verifies four vtable entries (`0x0073976C == 0x0052BE10`, `0x00741994 == 0x0056EC30`, `0x00758500 == 0x00679520`, `0x0075234C == 0x00620890`). Non-game hosts (such as the D3D9 smoke test) stay cleanly in overlay-only mode.

---

## 2. Reverse-Engineered `SRS.EXE` Structures & Hooks (REA + Ghidra 12.2)

All virtual addresses below assume `ImageBase = 0x00400000` (`DYNAMICBASE` disabled; resolved at runtime via `GetModuleHandleW(nullptr) + (VA - 0x00400000)`).

### 2.1 Career Profile, Cash & Respect (Player)

| Symbol / Global | Address / Offset | Type / Role |
| :--- | :--- | :--- |
| Active `Profile*` | `0x0078F250` | Pointer to active career profile (fallback linked-list head `0x007D0C60`, next at `+0x00`) |
| Profile validity check | `profile + 0xC508` | Self-pointer (`*(uintptr_t*)(profile + 0xC508) == (uintptr_t)profile`) |
| Profile name | `profile + 0xCC0D` | `char[32]` |
| Current Cash | `profile + 0xCC34` | `int32_t` (polled live by HUD `0x0052DC10`) |
| Peak Cash | `profile + 0xCC38` | `int32_t` (updated to `max(peak, cash)` mirroring `0x00502CF0`) |
| Current Respect | `profile + 0xCC3C` | `int32_t` (polled live by HUD `0x0052DC10`) |
| `InitialRespect` | `0x007D0AC4` | `int32_t` — `0x00502C60` (`RecalcRespect`) recomputes `profile + 0xCC3C` from `0x007D0AC4 + race_respect + bonus`, so Respect additions update **both** `profile + 0xCC3C` and `0x007D0AC4` |
| Active Nitrous | `(*0x007708F4) + 0x338` | `nos + 0xB0` (`float current`), `nos + 0xB4` (`float max`) |

### 2.2 HUD Visibility & Free-Roam Camera (Camera)

| Symbol / Global | Address / Offset | Notes |
| :--- | :--- | :--- |
| Global HUD flag | `0x007D5CA0` | `int32_t` checked in master render loop `0x004EC980` before `0x0052DC10` / `0x0052E8F0` |
| Race HUD draw vtable slot | `0x00741994` → `0x0056EC30` | Secondary race/cruise overlay (`__thiscall`); hooked to short-circuit when **Hide Game HUD** is ON |
| Player 1 `MP2GameCamera` | `0x00791A68` | Static instance (`+0x0C` active byte, `+0x10` Left, `+0x20` Up, `+0x30` Forward, `+0x40` Pos) |
| `MP2GameCamera::Update` | `0x0073976C` → `0x0052BE10` | Vtable slot hooked (`__thiscall` via `__fastcall`) |
| `SetPosition` / `SetOrientation` | `0x004EEF40` / `0x004EEF60` | `SetOrientation` expects 12 floats (`3x4` padded rows: `[0..2]`, `[4..6]`, `[8..10]`) |
| `FinalizeCamera` | `0x0060CBE0` | Updates camera velocity, frustum, and view matrices |

**Coordinate Basis (`FUN_0060BFA0`):** SRS / RenderWare stores `matLeft = normalize(cross(worldUp, fwd))` in row 0 (`+0x10`). Keeping row 0 as `matLeft` preserves unmirrored rendering, while true screen-right strafing uses `screenRight = -matLeft`, and turning right decreases `yaw` (`yaw -= dx * radPerCount`).

### 2.3 Player Vehicle Free-Flight / Noclip (World)

| Symbol / Global | Address / Offset | Notes |
| :--- | :--- | :--- |
| `MP2Game::raceCars[0]` | `0x007708F4` | Active player `MP2RaceCar*` |
| Transform & velocities | `+0x10..+0x48`, `+0x1F8` | `Right`/`Left`, `Up`, `Forward`, `Position`, linear velocity |
| Physics lock & state | `+0x1E8`, `+0x1E9` | `+0x1E8` suspended byte; setting `+0x1E9 = 1` prevents auto-wake via `ResumePhysics` |
| `VehicleMover` vtable | `0x007584D8` | `+0x20` `Activate` (`0x0067AD20`), `+0x28` `SetPosition` (`0x00679520`), `+0x2C` `SetOrientation` (`0x00679F60`), `+0x4C` `SuspendPhysics` (`0x0067B090`), `+0x50` `ResumePhysics` (`0x0067B170`), `+0x60` `SetLinearVelocity` (`0x00679DB0`), `+0x64` `SetAngularVelocity` (`0x00679EA0`) |

Suspending Karma `MdtBody` physics via `vt[0x4C]` (`MdtBodyDisable` `0x0064B500` on chassis + wheels) with `+0x1E9 = 1` eliminates gravity and collision bounce during flight; disabling flight clears `+0x1E9`, calls `vt[0x50]` + `vt[0x20]`, and zeroes velocities so the car lands cleanly.

### 2.4 Input Isolation & DirectInput8 Mouse-Look (Controls)

| Symbol / Global | Address / Offset | Notes |
| :--- | :--- | :--- |
| Game pause byte | `0x007E981C` | `uint8_t` (`0` = unpaused active gameplay) |
| Player 1 `InputController*` | `0x007E8758` | 74 action slots (`stride 0x40`: primary GUID `+0x394`, code `+0x3A4`, val `+0x3AC`; secondary `+0x3B4`/`+0x3C4`/`+0x3CC`), mouse summary `+0x1630..+0x16B0`, `+0x1750` |
| `InputController::Update` | `0x0075234C` → `0x00620890` | Vtable slot hooked to read DirectInput mouse deltas and suppress driving inputs during free-cam/flight/menu |
| `DirectInputAdapter*` | `0x00788A28` | `adapter + 0x90` (`DIK_*[256]`), `adapter + 0x190` (`lX`), `adapter + 0x194` (`lY`), `adapter + 0x198` (`lZ`) |
| `GUID_SysKeyboard` / `GUID_SysMouse` | `0x0075455C` / `0x0075456C` | 16-byte DirectInput device GUIDs matched against action slots |

A `WM_INPUT` (`RID_INPUT`, `RIM_TYPEMOUSE`) window subclass on `focusHwnd` serves as a fallback if DirectInput mouse deltas are zero, without double-counting.

---

## 3. Menu Structure & Controls

### Menu Navigation

| Key | Action |
| :--- | :--- |
| `Home` | Show / hide overlay |
| `Up Arrow` / `Down Arrow` | Move selection cursor up / down |
| `Right Arrow` | Open submenu, toggle option, or run action |
| `Left Arrow` | Return to previous menu level |

### Menu Categories

- **Player** — Live Profile Name / Cash / Respect strip; `Add +$50,000 Cash`, `Add +$500,000 Cash`, `Add +5,000 Respect`, `Add +50,000 Respect`, `Set Cash to $50,000`, `Refill Nitrous`.
- **Camera** — Live Camera `(X, Y, Z)` strip; `Hide Game HUD`, `Free-Roam Camera`, `Mouse Sensitivity`, `Invert Mouse Y`, `Reset Camera to Vehicle`.
- **World** — Live Vehicle `(X, Y, Z)` strip; `Vehicle Free-Flight`, `Mouse Sensitivity`, `Level Vehicle`, `Bring Vehicle to Camera`.
- **Controls** — In-game controls reference banner; `Mouse Sensitivity` (`0.25x`–`3.00x`), `Invert Mouse Y`, `Reset Control Settings`.

### Free-Roam Camera & Vehicle Free-Flight Controls

| Input | Action |
| :--- | :--- |
| `Mouse Move` | Yaw & Pitch look (`Numpad 4/6/8/5` fallback) |
| `W` / `S` | Translate forward / backward along full 3D camera look vector (pitch-following) |
| `A` / `D` | Strafe left / right |
| `Space` / `E` | Ascend straight up (`+Y`) |
| `Left Ctrl` / `Q` | Descend straight down (`-Y`) |
| `Shift` / `Alt` | Fast (`3x`) / Slow precision (`0.25x`) |

---

## 4. Verification

- **Unit & Proxy Smoke Tests (`SRS-ModMenu`):**
  - `menu_tests.exe` passed (navigation, wrap-around, 4 root categories, live callbacks, `stateGetter`/`valueGetter`/`infoProvider`).
  - `d3d9_smoke_test.exe` passed (`Present` + `Reset` + `Release == 0`, verifying non-SRS signature guard).
- **REA PE Verification (`build\d3d9.dll`, `268,800` bytes):**
  - `inspect_native_exports`: all 17 `d3d9.dll` exports at ordinals `20..21`, `24..38` intact.
  - `inspect_pe_imports`: strictly `USER32.dll`, `GDI32.dll`, `KERNEL32.dll`.

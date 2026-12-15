# Target Overview — Street Racing Syndicate (Steam PC)

This document summarizes the initial **REA** reconnaissance and **Ghidra 12.2** analysis of the Steam PC release of **Street Racing Syndicate**.

## 1. REA Reconnaissance Summary

Initial inspection was performed through REA MCP tools against `C:\Program Files (x86)\Steam\steamapps\common\Street Racing Syndicate`:

1. `inspect_desktop_application` — cataloged 75 directory entries across `Bin/`, `Data/`, `Doc/`, and `videos/`, and identified `Bin\SRS.EXE` as a native 32-bit x86 PE (`machine=332` / `0x014C`).
2. `inspect_pe_imports` — confirmed MSVC 7.1 runtime (`MFC71` / `MSVCR71` / `Direct3D 9`) and verified that `Bin\SRS.EXE` is **unpacked on disk** with zero imports from `Bin\protect.dll` (the legacy StarForce/copy-protection DLL shipped alongside it).
3. `open_binary` (`provider_id="ghidra"`) — opened `Bin\SRS.EXE` in Ghidra 12.2 for string search, cross-references (`xrefs`), pseudocode decompilation (`procedure_pseudo_code`), assembly inspection (`procedure_assembly`), byte reads (`read_bytes`), and VA-to-file-offset translation (`address_to_file_offset`).

## 2. Executable Fingerprint & PE Section Map

| Field | Value |
| :--- | :--- |
| Path | `Bin\SRS.EXE` |
| Size | `3,719,168` bytes |
| Original SHA-256 | `353a771378eb9b0e5e1f039e18a27b191621d41bd807f9ac85813b6f250c14d5` |
| PE Signature Offset | `0x00000150` |
| Machine | `0x014C` (x86 32-bit) |
| ImageBase | `0x00400000` |
| EntryPoint RVA | `0x0024099A` (VA `0x0064099A`) |
| PE TimeDateStamp | `0x415C2ECB` (`2004-09-30T16:05:31Z`) |
| Build String (`MP2FrontendState::Enter`) | `Sep 21 2004 16:38:05` |

### PE Sections

| Section | Virtual Address (RVA) | Virtual Size | Raw Offset | Raw Size | File Offset Rule |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `.text` | `0x00001000` | `0x30F054` | `0x00001000` | `0x310000` | `VA - 0x00400000` |
| `.rdata` | `0x00311000` | `0x053ABA` | `0x00311000` | `0x054000` | `VA - 0x00400000` |
| `.data` | `0x00365000` | `0x0E2F4C` | `0x00365000` | `0x024000` | `VA - 0x00400000` |
| `.rsrc` | `0x00448000` | `0x002D60` | `0x00389000` | `0x003000` | `VA - 0x004BF000` |

Because `.text`, `.rdata`, and `.data` all have `RVA == RawOffset`, any virtual address in `.text` maps directly to a file offset via `file_offset = VA - 0x00400000`.

## 3. Game Directory & Asset Layout

- **`Bin/`** — `SRS.EXE` (`3,719,168` bytes), `MFC71.dll` (`1,060,864` bytes), `msvcp71.dll` (`499,712` bytes), `msvcr71.dll` (`348,160` bytes), `mspdb70.dll` (`233,472` bytes), `protect.dll` (`12,295,084` bytes, unused by `SRS.EXE`), `protect.msg`, `gamespy.ico`.
- **`Data/`** — `archive.ar` (`1,190,119,424` bytes) holds packed game archives/textures/UI assets, indexed by `CDFILES.DAT` (`350,053` bytes).
- **`videos/`** — `000.dat` through `056.dat` (57 files), encoded as MPEG-1 program streams. In particular, `videos\021.dat` (`26,970,116` bytes) is the cinematic `intro` movie.

## 4. Discovered Boot & Frontend Symbol Map

Addresses below are virtual addresses (image base `0x00400000`) observed in Ghidra 12.2 during the intro-bypass investigation:

| Address (VA) | Name / Role | Notes |
| :--- | :--- | :--- |
| `0x00559F20` | `MP2InitState::MP2InitState` (ctor) | Initializes boot state object |
| `0x00559FE0` | `MP2InitState::CalcLegalScreens` | Cycles `IMG_LEGAL` → `IMG_CARLEGAL` → `IMG_DISCLAIMER` (`LEGALSCREEN1`/`LEGALSCREEN2`) until `this+0x834 == 6` |
| `0x0055A270` | `MP2InitState::Enter` | Queues `LEGALSCREEN1` (`this+0x838`) and sets `this+0x834 = 1` |
| `0x0055A300` | `MP2InitState::Main` | Runs engine/asset init stages `0..13` (`0x0..0xD`), creates `MP2FrontendState` at stage `0x0E` |
| `0x005B6560` | `MP2FrontendState::MP2FrontendState` (ctor) | Frontend state constructor |
| `0x005B65E0` | `MP2FrontendState::Enter` | Formats `"Build: %s %s"`, sets stage `this+0x82C = 1`, clears `DAT_007E72A0` |
| `0x005B6640` | `MP2FrontendState::Main` | Dispatches stages `1` (`IntroState`), `2` → `6` (wait `DAT_007E72A0`), `3` (`PressStartStateV2`) |
| `0x005D95E0` | `IntroState::IntroState` (ctor) | Sets up intro state (`NAMCOSPLASH` + `Sting` + `EIntro`) |
| `0x005D96B0` | `IntroState::EnterOnce` | Queues `NAMCOSPLASH` and `SFX_INTROSOUNDS` |
| `0x005D9740` | `IntroState::Enter` | Resolves `IMG_LEGAL`, `IMG_LEGAL2`, `pacManTune`, `pacManDies` |
| `0x005D9990` | `IntroState::Main` | Drives splash timing and queued videos (`Sting`, `EIntro` / `021.dat`) |
| `0x004F57C0` | Frontend scene initializer | Instantiated in `MP2FrontendState::Main` stage `3` |
| `0x005B5B80` | `PressStartStateV2::PressStartStateV2` (ctor) | **Press Start to Play** menu state |
| `0x007E72A0` | Global `DAT_007E72A0` | Completion flag (`NAMCOSCREENDONE`) read by `MP2FrontendState::Main` stage `6` |
| `0x0078EF20` | Global `DAT_0078EF20` | Engine subsystem polled in `MP2InitState::Main` stage `3` |

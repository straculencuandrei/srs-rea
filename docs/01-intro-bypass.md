# 01 — Intro & Legal Screen Bypass

**Goal:** Boot directly into the **Press Start to Play** screen (`PressStartStateV2`) upon launching `SRS.EXE`, completely bypassing:

1. The unskippable licensed/legal screens (`LEGALSCREEN1` / `LEGALSCREEN2`: `IMG_LEGAL`, `IMG_CARLEGAL`, `IMG_DISCLAIMER`).
2. The unskippable **NAMCO** splash (`NAMCOSPLASH` + `pacManTune`).
3. The `Sting` and `EIntro` (`videos\021.dat`) cinematic intro sequence.

**Status:** Applied and verified in-game via Steam launch.

---

## 1. Investigation Workflow (REA + Ghidra 12.2)

1. **Application & import triage:**
   - `inspect_desktop_application` located `Bin\SRS.EXE`, `Data\archive.ar`, `Data\CDFILES.DAT`, and `videos\000.dat`–`056.dat` (with `021.dat` identified as `intro`).
   - `inspect_pe_imports` confirmed `SRS.EXE` is unpacked on disk and does not import `protect.dll`.
2. **String-to-xref discovery in Ghidra (`open_binary`):**
   - `search_strings` for `Legal`, `Namco`, `Splash`, `Intro`, `PressStart`, and `MP2InitState` surfaced `"LEGALSCREEN1"`, `"LEGALSCREEN2"`, `"IMG_LEGAL"`, `"NAMCOSPLASH"`, `"Sting"`, `"PressStartStateV2"`, and `"MP2InitState"`.
   - `xrefs` and `resolve_containing_procedure` pinned those references to three state classes: `MP2InitState`, `MP2FrontendState`, and `IntroState`.
3. **Decompilation & disassembly:**
   - `procedure_pseudo_code` on `0x00559FE0`, `0x0055A270`, `0x0055A300`, `0x005B65E0`, `0x005B6640`, `0x005D96B0`, `0x005D9740`, `0x005D9990`, and `0x005B5B80` mapped the full state transitions.
   - `procedure_assembly`, `read_bytes`, and `address_to_file_offset` verified exact x86 encodings and `.text` file offsets (`file_offset = VA - 0x00400000`).

---

## 2. Boot-to-Menu State Machine

```mermaid
flowchart TD
    InitEnter["MP2InitState::Enter (0x0055A270)<br/>Originally queues LEGALSCREEN1 & sets mode=1"] --> InitMain
    InitMain["MP2InitState::Main (0x0055A300)<br/>Runs stages 0..13 in parallel with CalcLegalScreens"] -->|"Stage 3 (0x0055A337)"| LegalWait{"Original: waits on<br/>LEGALSCREEN1 + DAT_0078EF20"}
    LegalWait -->|"Stages 4..13 finish engine/physics/UI load"| InitDone["Stage 0x0E: creates MP2FrontendState"]
    InitDone --> FeEnter["MP2FrontendState::Enter (0x005B65E0)<br/>Original sets stage = 1 | Patched sets stage = 3"]
    FeEnter -->|"Original stage = 1"| Intro["IntroState (0x005D95E0)<br/>NAMCOSPLASH -> Sting -> EIntro (021.dat)"]
    Intro -->|"Stage 2 -> 6 waits for DAT_007E72A0"| Stage3
    FeEnter -->|"Patched stage = 3"| Stage3["MP2FrontendState::Main stage 3<br/>Inits frontend scene (0x004F57C0) + PressStartStateV2 (0x005B5B80)"]
```

### Why `MP2InitState::Main` Stages `0..13` Must Stay Intact

`MP2InitState::CalcLegalScreens` (`0x00559FE0`) runs in parallel with `MP2InitState::Main` (`0x0055A300`). While the legal screens are shown, `MP2InitState::Main` stages `0..13` load essential game resources (`StaticGraphics`, `GlobalPhysics`, `GLOBALPAUSE.ARC`, `ParticleDefs.arc`, `GenIngame.arc`, `IMG_MOUSEPOINTER`, `globalsounds`, etc.).

Skipping `MP2InitState` wholesale would break initialization. Instead:

1. In **`MP2InitState::Enter`** (`0x0055A270`), we NOP out loading `LEGALSCREEN1` and initialize `this+0x834 = 6` (instead of `1`), which causes `CalcLegalScreens` to release any splash handles and immediately return `1` ("done") without ever loading `LEGALSCREEN2` (`IMG_CARLEGAL` / `IMG_DISCLAIMER`).
2. In **`MP2InitState::Main` stage 3** (`0x0055A337`), the original code polls `this+0x838` (`LEGALSCREEN1`) readiness before polling `DAT_0078EF20`. Because `this+0x838` is now `NULL`, we insert a short jump `eb 19` (`jmp 0x0055A352`) directly to the `DAT_0078EF20` check, preserving all engine initialization in stages `3..14`.
3. In **`MP2FrontendState::Enter`** (`0x005B65E0`), we change the initial stage write at `0x005B6606` (`mov dword ptr [esi + 0x82c], 1`) from `1` to `3`. Stage `1` would instantiate `IntroState` (`NAMCOSPLASH` + `Sting` + `021.dat`); stage `3` directly initializes the frontend scene (`FUN_004F57C0`) and `PressStartStateV2` (`0x005B5B80`).

---

## 3. Patch Specification (6 Hunks, 33 Bytes)

Machine-readable specification: [`patches/01-intro-bypass/patch.json`](../patches/01-intro-bypass/patch.json).

| # | Function | File Offset | Virtual Address | Len | Original Hex | Patched Hex | Purpose |
| :-: | :--- | :--- | :--- | :-: | :--- | :--- | :--- |
| 1 | `MP2InitState::Enter` | `0x15A27B` | `0x0055A27B` | 7 | `6a026874d17300` | `90909090909090` | NOP out `push 2; push 0x73d174 ("LEGALSCREEN1")` |
| 2 | `MP2InitState::Enter` | `0x15A29A` | `0x0055A29A` | 16 | `e8319309006aff50e89940090083c410` | `90909090909090909090909090909090` | NOP out `FUN_005f35d0`, `push -1; push eax`, `FUN_005ee340`, `add esp, 0x10` |
| 3 | `MP2InitState::Enter` | `0x15A2B6` | `0x0055A2B6` | 6 | `898638080000` | `909090909090` | NOP out `mov [esi+0x838], eax` (keeps `this+0x838 = 0`) |
| 4 | `MP2InitState::Enter` | `0x15A2C2` | `0x0055A2C2` | 1 | `01` | `06` | Change `mov dword ptr [esi+0x834], 1` immediate to `6` (`CalcLegalScreens` done) |
| 5 | `MP2InitState::Main` (case 3) | `0x15A337` | `0x0055A337` | 2 | `8b8f` | `eb19` | Replace `mov ecx, [edi+0x838]` start with `jmp 0x0055A352` to skip `LEGALSCREEN1` wait |
| 6 | `MP2FrontendState::Enter` | `0x1B660C` | `0x005B660C` | 1 | `01` | `03` | Change `mov dword ptr [esi+0x82c], 1` immediate to `3` (`PressStartStateV2`) |

---

## 4. Before / After Disassembly

### `MP2InitState::Enter` (`0x0055A270`–`0x0055A2C8`)

Original:

```x86asm
0055A27B  6a 02                push 2
0055A27D  68 74 d1 73 00       push 0x73d174          ; "LEGALSCREEN1"
0055A282  89 9e 38 08 00 00    mov dword ptr [esi + 0x838], ebx
0055A288  89 9e 40 08 00 00    mov dword ptr [esi + 0x840], ebx
0055A28E  89 9e 44 08 00 00    mov dword ptr [esi + 0x844], ebx
0055A294  88 9e 2c 08 00 00    mov byte ptr [esi + 0x82c], bl
0055A29A  e8 31 93 09 00       call 0x5f35d0
0055A29F  6a ff                push -1
0055A2A1  50                   push eax
0055A2A2  e8 99 40 09 00       call 0x5ee340
0055A2A7  83 c4 10             add esp, 0x10
0055A2AA  89 9e 3c 08 00 00    mov dword ptr [esi + 0x83c], ebx
0055A2B0  88 9e 48 08 00 00    mov byte ptr [esi + 0x848], bl
0055A2B6  89 86 38 08 00 00    mov dword ptr [esi + 0x838], eax
0055A2BC  c7 86 34 08 00 00 01 00 00 00  mov dword ptr [esi + 0x834], 1
```

Patched:

```x86asm
0055A27B  90 x 7               nop                    ; skip push args
0055A282  89 9e 38 08 00 00    mov dword ptr [esi + 0x838], ebx
0055A288  89 9e 40 08 00 00    mov dword ptr [esi + 0x840], ebx
0055A28E  89 9e 44 08 00 00    mov dword ptr [esi + 0x844], ebx
0055A294  88 9e 2c 08 00 00    mov byte ptr [esi + 0x82c], bl
0055A29A  90 x 16              nop                    ; skip LEGALSCREEN1 load
0055A2AA  89 9e 3c 08 00 00    mov dword ptr [esi + 0x83c], ebx
0055A2B0  88 9e 48 08 00 00    mov byte ptr [esi + 0x848], bl
0055A2B6  90 x 6               nop                    ; keep this+0x838 == 0
0055A2BC  c7 86 34 08 00 00 06 00 00 00  mov dword ptr [esi + 0x834], 6
```

### `MP2InitState::Main` stage 3 (`0x0055A337`–`0x0055A35D`)

Original:

```x86asm
0055A337  8b 8f 38 08 00 00    mov ecx, dword ptr [edi + 0x838]
0055A33D  85 c9                test ecx, ecx
0055A33F  0f 84 25 03 00 00    je 0x55a66a
0055A345  8b 01                mov eax, dword ptr [ecx]
0055A347  ff 50 04             call dword ptr [eax + 4]
0055A34A  84 c0                test al, al
0055A34C  0f 84 18 03 00 00    je 0x55a66a
0055A352  8b 0d 20 ef 78 00    mov ecx, dword ptr [0x78ef20]
0055A358  8b 11                mov edx, dword ptr [ecx]
0055A35A  ff 52 08             call dword ptr [edx + 8]
```

Patched:

```x86asm
0055A337  eb 19                jmp 0x0055A352         ; bypass LEGALSCREEN1 readiness poll
; (0x0055A339..0x0055A351 skipped)
0055A352  8b 0d 20 ef 78 00    mov ecx, dword ptr [0x78ef20]
0055A358  8b 11                mov edx, dword ptr [ecx]
0055A35A  ff 52 08             call dword ptr [edx + 8]
```

### `MP2FrontendState::Enter` (`0x005B6602`–`0x005B6615`)

Original:

```x86asm
005B6602  6a 01                push 1
005B6604  8b ce                mov ecx, esi
005B6606  c7 86 2c 08 00 00 01 00 00 00  mov dword ptr [esi + 0x82c], 1
005B6610  e8 2b d6 02 00       call 0x5e3c40
```

Patched:

```x86asm
005B6602  6a 01                push 1
005B6604  8b ce                mov ecx, esi
005B6606  c7 86 2c 08 00 00 03 00 00 00  mov dword ptr [esi + 0x82c], 3
005B6610  e8 2b d6 02 00       call 0x5e3c40
```

---

## 5. Verification

- **Disassembly check:** Verified all patched instruction boundaries and relative jump target (`0x0055A337` + `2` + `0x19` = `0x0055A352`) with Capstone x86-32.
- **Checksums (`SRS.EXE`, `3,719,168` bytes):**
  - Original SHA-256: `353a771378eb9b0e5e1f039e18a27b191621d41bd807f9ac85813b6f250c14d5`
  - Patched SHA-256: `5bb20d5b4efc9b4d9f4b41c0c228512119de3b8d58f823851b1cca886ce9c6d0`
- **In-game runtime check:** Launched via Steam; confirmed the game skips legal screens, the NAMCO splash, `Sting`, and the `021.dat` trailer and boots straight to the **Press Start to Play** menu.
- **Reproducibility check:** Verified `tools/apply_patch.py` on a copy of `SRS.EXE.bak` (`original` -> `apply` -> `patched` SHA-256 match -> `restore` -> `original` SHA-256 match).

# Native Cuphead 3DS: upstream references

This is a reference map, not a claim that Cuphead runs. Open-source checkouts
were collected separately from the game data. No third-party code, console
firmware, Unity player binaries, ROMs, or Cuphead assets were added here.

| Verified upstream and snapshot | Files worth using | Decision |
| --- | --- | --- |
| [Cuphead on PortMaster](https://github.com/wild1walker/portmaster-cuphead/blob/main/PR_DESCRIPTION.md), [portmaster-unity @ 2c02e5b](https://github.com/wild1walker/portmaster-unity/tree/2c02e5b16d94983d487a4ebecb9241661e8ec7c2) (MIT, some vendored dependencies have separate licenses) | `setup-rs/crates/unityfs/src/{bundle,serialized,typetree}.rs`, `setup-rs/crates/convert/src/steps/{textures,audio}.rs` | Compare their handling of Unity 2017 bundle and serialized formats against the local Windows install. Reuse parsing/conversion techniques on the builder side. Do not import their Android ELF loader, ARMv7/AArch64 Unity player, GLES shims, or assume that their Mac input bundle is identical to Windows or that their texture output fits PICA200. |
| [Banjo: Recompiled for 3DS @ 6a67fc3](https://github.com/oneup03/BanjoRecomp3D/tree/6a67fc34597b6f965b6a2a8699b834c7977ac74a/platform/3ds) (GPLv3) | `platform/3ds/{CMakeLists.txt,Makefile,README.md}`, `platform/3ds/tests/{boot,opening,newgame,level}.txt` | Proven architecture: compile original logic for the target, link a separate platform layer, keep player-owned game data on the SD card, test successive milestones on physical 3DS. The MIPS translator and N64 engine are not .NET/Unity dependencies. Treat Old and New 3DS as separate memory/performance targets. |
| [rt64-3ds @ 7cfc856](https://github.com/oneup03/rt64-3ds/tree/7cfc8562ca5df0ed5b44c7cbbbef313cb4fdf3f0) (MIT; third-party submodules have their own licenses) | `src/platform/{input_hid,audio_ndsp,autotest}.cpp`, `src/renderer/rt64_3ds_texture.cpp` | Reference for HID, NDSP buffering, hardware traces and texture memory. Reuse only portable pieces after extracting N64-specific, optional DSP dependency, and renderer assumptions. Use libctru/Citro for this port. |
| [IL2C @ 96209ed](https://github.com/kekyo/IL2C/tree/96209edf60a4b11a8b4adc229b51786898571625) (Apache 2.0) | `IL2C.Core`, `IL2C.Runtime/src/Core/{il2c_allocator,il2c_gc,il2c_exception}.c`, `docs/supported-opcodes.md` | Useful reference compiler/runtime for CIL, but not a drop-in Unity runtime. At this snapshot, a Linux GCC build of the entire C runtime hits a case-mismatched include in the no-threading file. Compiling its checked-in pre-generated calculator against the buildable Linux runtime files also hits API mismatch (execution-frame unlink signature). Keep it as a reference until a matching regenerated fixture builds on ARMv6K. |
| [TMN3DS](https://github.com/LiamTrader43/TMN3DS) | `tools/builder_cli.py`, `tools/cia/build_cia.sh`, `tools/player_test/run_all.sh` | The fork already has the SD/CIA packaging pattern and trace-comparison test style. TMN3DS reimplements its own engine; do not use that engine in place of Cuphead's original gameplay. |

## Implementation order driven by the original CIL

1. Get constructor/field layouts working against a fresh audit. For startup
   behavior, track exact same-assembly calls instead of counting all assemblies
   and methods at once. Keep unresolved virtual, cross-assembly and Unity
   calls visible:

   ```sh
   python tools/cuphead_builder/cuphead_boot_edges.py build/audit/CUPHEAD-MANAGED-METHODS.jsonl \
     --method 0x06003d9f --method 0x06003da0 --method 0x06003da1 \
     --output build/player-boot-edges.json
   ```

   Tokens above are from the audited build and must be checked for other
   versions. The result is a static direct-call envelope, not execution or
   proof of sufficiency: delegates, virtual dispatch, external calls, actual
   condition paths and Unity scheduling can add or exclude calls.

2. Measure player initialization and one original update against a controlled
   Unity-service boundary. Compare traces against the original for controls,
   state transitions, transforms and contacts. Do not guess or no-op a service
   to make the test pass. Use a separate, fully tagged 3DS platform layer for
   scheduling, rendering, audio and memory.

3. Keep install data local. Work through reproducible asset conversion and
   hardware memory measurements before enabling release packaging. A preview
   or a successful ARM host test never qualifies as the full port.

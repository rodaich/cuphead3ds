# Cuphead asset diagnosis and build pipeline

The Cuphead workflow is being adapted from the repository's proven TMN3DS data-builder structure, but its extractor and packers must be Cuphead/Unity-specific. The TMN3DS `build_romfs.py` flow is **export → pack → levels**; its `TMNTExtract` and `pack_*.py` outputs are proprietary TMNT data schemas and cannot be fed Cuphead Unity assets unchanged.

## 1. Run the full installation diagnostic first

Windows (Python 3.11 recommended):

    py -m pip install UnityPy Pillow
    py tools\builder_cli.py cuphead diagnose "C:\Program Files (x86)\Steam\steamapps\common\Cuphead" --output output\CupheadDiagnostic

Or select **DIAGNOSTICAR JOGO** in the Windows converter GUI. This is a read-only scan; it does not change the installed game.

The output folder contains:

- `CUPHEAD-MASTER-DIAGNOSTIC.json` — file totals, file extensions, hashes, Unity versions, AssetBundle load results, object counts by type, and per-bundle summaries.
- `object-inventory.jsonl` — one record for every serialized Unity object (type, path ID, name, parse result and selected metadata).
- `file-inventory.csv` — every file under the full Cuphead installation folder (including `Cuphead.exe`, `MonoBleedingEdge` and `Cuphead_Data`), with size, signature, extension and SHA-256.
- `CUPHEAD-DIAGNOSTIC-PACKAGE.zip` — all three reports in one uploadable archive.

Send `CUPHEAD-DIAGNOSTIC-PACKAGE.zip` when sharing the diagnostic; the output folder also retains the uncompressed source reports. If hashing is too slow, `--no-hash` skips file hashes; `--deep` adds selected serialized fields to every object record and can make the report larger.

## 2. Cuphead-specific export and packing

After inspecting the diagnostic, implement the extractor against the real object graph and dependencies found in the report. The planned stages mirror the existing TMN3DS builder:

1. **Export:** sprites and atlas metadata, textures, animation clips/controllers, scenes and prefab hierarchy, fonts/text, audio clips, materials/shaders and required ScriptableObject data.
2. **Pack:** convert the exported data into a documented Cuphead runtime format (texture pages/T3X, animation tables, scene/object tables, audio and text banks). Do not reuse TMNT packer schemas without an explicit adapter.
3. **Runtime data:** stage the packed files in the exact layout consumed by the Cuphead native runtime.
4. **Native build:** compile a Cuphead-specific runtime with devkitARM/libctru/Citro2D/Citro3D. The current `cuphead_preview` target is only a renderer/input prototype, not the Cuphead game runtime.
5. **CIA packaging:** use the CIA packaging stage only after the Cuphead runtime ELF/SMDH exists; the current `tools/cia/build_cia.sh` is branded and configured for TMN3DS and must receive a Cuphead-specific title/product ID/banner configuration.

## Current verified input facts

The earlier inventory supplied for this installation found 420 AssetBundle files, 87,659 Sprite objects, 236 SpriteAtlas objects, 1,108 Texture2D objects and 132 AudioClip objects. This confirms that UnityPy can discover the bundles and serialized object types. It does not yet describe the full scene/prefab/animation/script references needed to build Cuphead's runtime data contract.

Do not treat a successful inventory, PNG export, T3X conversion, preview 3DSX or CIA packaging as proof of playable Cuphead gameplay. The diagnostic report is the input needed to build and validate each Cuphead-specific stage.

## 3. Full runtime-readiness audit (menu, map, levels, enemies, bosses)

Run the expanded audit after the basic diagnostic. It scans the AssetBundles,
records serialized object references, connects MonoBehaviour records to
MonoScript class metadata where the bundle exposes it, inventories the managed
DLLs, and creates an evidence-based checklist for every major game system.

Windows:

    py -m pip install UnityPy Pillow dnfile dncil
    py tools\builder_cli.py cuphead full-audit "C:\Program Files (x86)\Steam\steamapps\common\Cuphead" --output output\CupheadFullAudit

The generated CUPHEAD-FULL-RUNTIME-AUDIT.zip contains:

- CUPHEAD-FULL-RUNTIME-AUDIT.json — complete object and bundle inventory, serialized references, script links, managed assembly/type metadata, installation file inventory, parse errors and system evidence.
- CUPHEAD-IMPLEMENTATION-ROADMAP.md — separate findings and required engineering tasks for menu/frontend, world map, player, levels/scenes, enemies, bosses, animation/VFX, audio, managed gameplay logic, save/progression and native runtime.
- CUPHEAD-OBJECT-INDEX.csv — searchable object index.
- CUPHEAD-AUDIT-SUMMARY.json — compact counts and readiness statuses.

The audit scans both AssetBundles and serialized Unity files (resources.assets, sharedassets*.assets, globalgamemanagers and level*). It deliberately labels name-based matches as candidates. It does not infer that an asset is a functioning enemy or that a class implements a particular behavior solely from its name. It also does not decompile the game's C# method bodies or translate Unity gameplay into native 3DS code. Those are implementation tasks after the evidence package is reviewed.

Upload CUPHEAD-FULL-RUNTIME-AUDIT.zip back into the conversation. It is designed to provide the next implementation pass with the exact object IDs, serialized references, class names, method/field metadata where available, source DLL hashes, and per-system missing-work checklist.


### Deep reconstruction data added by the current audit

The full audit now discovers Unity serialized containers across `Cuphead_Data`, not only AssetBundles. It includes `levelN`, `sharedassetsN.assets`, `resources.assets`, `globalgamemanagers`, `*.assets`, `*.asset`, scene/prefab containers and every readable object type. Raw `.resource` files are inventoried and hashed where configured, but are not misrepresented as serialized object databases.

The report includes a scene/component reference graph for GameObjects, Transform/RectTransform, MonoBehaviour and PrefabInstance records, including cross-file PPtr identifiers. Managed assemblies are scanned recursively; `dnfile` extracts type/field/method metadata and `dncil` decodes available CIL method bodies. The ZIP now includes `CUPHEAD-MANAGED-METHODS.jsonl` with per-method signatures, IL instructions, string operands and exception-handler ranges. This is IL disassembly, not reconstructed C# source; native runtime behavior still has to be implemented and tested.

The summary distinguishes the number of AssetBundles from the total number of Unity serialized containers and reports scene-graph counts, .NET classes/methods, and methods with decoded IL. If the new report still shows zero GameObjects, check the per-container load errors and confirm the selected folder is the complete Cuphead installation, not only the AssetBundles subfolder.

## 4. Build the managed-code and Unity dependency map

After extracting the full-audit ZIP, run:

```powershell
py tools\builder_cli.py cuphead dependencies "C:\path\to\CupheadFullRuntimeAudit" --output output\CupheadDependencyMap
```

The dependency mapper reads the decoded CIL method records, managed type/field index, scene graph and object index. It emits:

- `CUPHEAD-DEPENDENCY-MAP.json` — method call edges, priority classes, class fields, per-system inventories and MonoScript name matches.
- `CUPHEAD-IMPLEMENTATION-TASKS.md` — ordered implementation plan for player, map, levels, enemies, bosses, save/progression and runtime integration.

The Windows GUI also has a **GERAR MAPA DE DEPENDÊNCIAS** action. Select the extracted audit folder when prompted. This stage does not compile the original CIL into ARM code; it creates a traceable implementation map from the available evidence.

## 5. Resolve serialized Unity script bindings

After extracting the full-audit archive, run:

```powershell
py tools\builder_cli.py cuphead unity-bindings "C:\path\to\CupheadFullRuntimeAudit" --output output\CupheadUnityBindings
```

This stage streams `CUPHEAD-UNITY-TYPETREES.jsonl`, resolves MonoScript path IDs, joins scene-graph MonoBehaviour references to GameObjects, and enriches bound classes with managed fields and method names. It emits:

- `CUPHEAD-UNITY-SCRIPT-BINDINGS.json` — resolved script instances, GameObject names, class metadata, and unresolved component IDs.
- `CUPHEAD-UNITY-SCRIPT-BINDINGS.csv` — filterable script-instance table.
- `CUPHEAD-UNITY-UNRESOLVED-COMPONENTS.json` — components for which the scene graph did not expose a resolvable script path ID.

Unresolved components are retained as unresolved evidence; the tool does not guess their C# class. This is a static serialization analysis, not a Unity runtime or a native 3DS build.


The original boot session coordinates the authenticated scene-0 forest,
original Awake/Start flow, and the pending original request for scene 1.
It does not present a title frame until the matching loader ticket publishes
the authored title forest and finishes its real lifecycle. The caller must
supply original resources, engine frame services, and a real drawing
backend. The ARM11 session test uses a controlled loader and does not
constitute Azahar gameplay or a distributable build.

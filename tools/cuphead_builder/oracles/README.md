# Private Unity integer RNG observation

The authenticated game call forwards to a native Unity internal call; the
bundled Mono embedding probe cannot execute it alone. This isolated reference
fixture requests the same public integer overload in a real Windows Unity
player. It records exact signed words, not an assumed implementation.

1. In a clean, locally licensed Unity **2017.4.9f1** Editor, create a blank
   project, copy only `CupheadUnityRandomObservation.cs` into its `Assets`,
   include one empty scene, and make a non-development Windows standalone
   build using the same architecture and Mono backend as the local game.
   Do not load, edit or copy game assets into the fixture project.
2. Run the standalone fixture with
   `-batchmode -nographics -logFile PRIVATE_LOG -cuphead-rng-observation PRIVATE_NEW_JSON`.
   Use new local-only paths. Successful capture is signaled by
   `cuphead_rng_fixture_complete`; the output itself is the private JSON,
   not a log or distributable artifact. See the
   [Unity 2017.4 command-line manual](https://docs.unity3d.com/2017.4/Documentation/Manual/CommandLineArguments.html).
3. Record SHA-256 of both Windows players' corresponding native engine images
   (for installations with `UnityPlayer.dll`, compare those DLLs, not the
   fixture launcher against the proprietary game launcher), and the architecture.
   Only a byte-identical separable native engine image and matching architecture
   qualify as same-image native-reference evidence. Version-only, different
   image, or no independently comparable native image means reference-only.
   Do not transfer DLLs or JSON to the repository or attach them to public CI.

The fixture does **not** sample Cuphead's startup state, capture unrelated draws,
infer a PRNG algorithm, or run on ARM11. Finite sample parity is not a proof of
global state equivalence; a real provider must preserve other draws, shared
state and ordering. No capture or algorithm is produced by ordinary tests.

### Packed Sprite UV observation

`CupheadUnitySpriteUvObservation.cs` is an optional read-only helper for an
authorized Windows Unity 2017 player runner. It has no installation hooks and
has not been run against Cuphead. The caller must independently authenticate the
**loaded original engine image** and resolve the exact live renderer, sprite,
packed texture and shared-material slot to the private source receipts before
calling it. An exact name, atlas rectangle, texture size, engine version or
runtime object ID alone is insufficient for that identity. Keep the observation
private; it contains original mesh/UV data.

The Python verifier accepts only observations that match the independently
authenticated binding, original vertex binary32 bits and exact triangle order.
It does not infer UVs from the atlas transform or raw Sprite UV0. The result
still needs verified Unity-sampler to decoded-scanline orientation, material
shader and sampler state before use by page geometry or any PICA draw path.

### Original orthographic camera observation

`CupheadUnityOrthographicObservation.cs` records the exact original view,
CPU projection, renderer local-to-world matrix and viewport at one observed
frame. A read-only Windows player runner must supply independently authenticated
camera/renderer identities and the original loaded engine hash. The collector
does not attach itself to a game or output files; retain its serialized record
privately. Only a mono, orthographic screen camera is supported. The Windows
workflow compiles the observer against the original APIs; compilation is not
an observation.

[Unity 2017.4 documents the negative camera-space Z axis](https://docs.unity3d.com/es/2017.4/ScriptReference/Camera-worldToCameraMatrix.html)
and distinguishes [its CPU projection convention from platform GPU projections](https://docs.unity3d.com/es/2017.4/ScriptReference/GL.GetGPUProjectionMatrix.html).
The verified observation keeps those matrices in Unity's CPU convention.
Do not pass them to the PICA renderer as GPU clip matrices without independent
depth, viewport orientation and calibration evidence.

### Paired title camera and sprite observation

For a private title mesh catalog, the observer must provide a same-frame
`CupheadUnityTitleDrawObservation` for the exact loaded level1 Camera and
SpriteRenderer. The builder derives the camera and pair labels from the
digested level1 structure, decoded component slots and exact
renderer/sprite/material/texture binding. It rejects a stand-alone UV record,
a different camera slot, stale frame metadata, and cross-scene substitution.

After independently authenticating the live objects and sampler basis, the
private runner may pass the paired record and its verified metadata as a
`TitleMeshObservation` to `prepare_collected(..., title_mesh_observations=...)`.
This writes the converted mesh into the same private output as the validated
texture pages. The CPU camera matrices are checked but not shipped as live
PICA matrices, and this does not establish visibility, Unity draw order or a
working runner. Do not commit or upload the observations or generated C.

### Original scene membership order

`CupheadUnitySceneQueryObservation.cs` accepts only the array returned by
the exact original query and independently scoped live objects from the
same loaded Root Pack scene and frame. It records same-scene root order,
component active flags, raw HideFlags, and the returned component slots.
It does not launch the game, resolve names to source identities or infer
membership from serialized IDs. Only the verified matching current active
set may use the resulting order; a different set or conflicting capture
must not be substituted. The output is private and the observer has not
been run in the original game.

### Original boot audio pre-Awake lists

`CupheadUnityBootAudioObservation.cs` reads the actual Mono list capacities,
versions, and aliases at the entry of the original audio manager's Awake.
It must run synchronously in an isolated authorized copy of the original
Windows player, before the first instruction of that exact Awake body;
ordinary bundled Mono, a later frame, or a synthetic prefab is not evidence.
The Windows Mono workflow only compiles this helper against the original APIs.
The observer does not install itself. Keep capture rows private.

The branch-only Windows startup observation workflow stages a disposable
copy from the configured private installation. It verifies the original
managed edition before inserting the two read-only calls, requires active
inbound and outbound block rules, and starts the original player without
passing repository or installation credentials. Neither the modified copy
nor the capture is uploaded. The separate authorized archive is staged
privately only for bounded, verified UnityFS siblings matching the original
loader's five filename prefixes. The stage does not overwrite differing
installation members. A failure can fall back to the single FX member for
narrow observations, which is not evidence of a complete boot. Nothing here
changes storefront authorization or counts as validation on 3DS. A successful
capture still requires independently verified prefab/slot identity before
use by the builder.

Implementation references: [Mono.Cecil ILProcessor](https://github.com/jbevain/cecil/blob/master/Mono.Cecil.Cil/ILProcessor.cs)
and [Unity 2017.4 player arguments](https://docs.unity3d.com/2017.4/Documentation/Manual/CommandLineArguments.html).

The verifier joins list order and observed key code units/flags against the
authored prefab; it does not authenticate the collector, prove managed
reference scope, or install a runtime provider. The separate
`SelectedNoiseSource` check returns a position within the engine-returned
AudioSource array. Resolve each exact live object to its authored scoped
component independently before using that result; array order alone is not
a serialized-slot proof. The private join instead demands a unique match
for every candidate using observed authored flags, binary32 volume/pitch/
distance, priority and clip nullity. If these signatures collide or the
engine's getters disagree, it refuses to select a native slot.

The regular graphical trial also tries a read-only scene-0 camera window
beginning at the original Start hook. It records the unique display Camera's
state before culling and after rendering, and waits for the next frame before
publishing. A competing camera in the sampled frame or a witnessed opening
effect invalidates the trial. The aggregate result never proves a GPU clear
or excludes injected commands; use it to locate a separate native trace
window, not to authorize the 3DS pre-effect presenter. The raw observation
remains private.

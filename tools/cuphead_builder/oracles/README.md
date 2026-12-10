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

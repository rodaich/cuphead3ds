# Generic typed graph lifecycle and GPU integration

This milestone is an asset-free compatibility runtime test, not a commercial
game executable or a complete Unity implementation. It builds on the generic
native graph allocator and CIL-to-C ARM11 translator.

## Runtime contract

- A caller supplies an immutable typed prototype graph and a matching lifecycle
  plan (parent indices, active-self flag, enabled flag, and callback table).
- Capacity and hierarchy are checked before cloning. The arena fixes internal
  references before the clone's callbacks execute. A failed allocation does not
  publish partial nodes or consume the arena.
- The lifecycle world owns no dynamic storage. Caller-supplied records track
  effective hierarchy activity, one-shot Awake/Start, enable/disable transitions
  and bounded synchronous reentrant instantiation.
- Awake runs for active objects even when their component is disabled. OnEnable
  requires effective activity and an enabled component. Start runs once, before
  the first tick of an enabled object. FixedUpdate uses caller-supplied tick
  counts (maximum eight per frame); Update runs once per step. New objects
  instantiated during a frame begin ticking on the next frame.
- Parent deactivation propagates down the hierarchy. Re-enabling does not rerun
  Awake or Start. Arena rebinding invalidates old world records. Callback side
  effects are not transactional; no arbitrary engine behaviors are fabricated.
- Parent-first order is this runtime's deterministic scheduling contract, not a
  claim that Unity guarantees cross-object callback order.

## Validation

Run:
```sh
cd tools/cuphead_builder
python -m unittest -v test_native_prototype_fixture test_native_lifecycle_graph_fixture
python build_synthetic_3ds.py synthetic-output
```

The test translates authored CIL methods that mutate a typed payload and checks
internal references in every callback, lifecycle order and reentrancy, invalid
plans, generation invalidation and rollback on exhaustion. The ARM test executes
under QEMU with an ARM1176 CPU. A standalone `synthetic-lifecycle-smoke.3dsx`
links the real arena, scheduler, generated callback functions and Citro2D/Citro3D.
It renders two colored rectangles, one driven by the compiled callbacks, without
external assets. A toggles activity, the D-pad moves the rectangle, START exits.
CI tests on Azahar require the SD success marker after at least twelve submitted
frames and changed payload state, plus screen pixels of both expected colors.

## Next generic engine work

- Connect a serialized-data provider to typed graph and lifecycle plans.
- Resolve callback tables against validated compiler metadata instead of the
  hardcoded synthetic fixture.
- Add a bounded object destruction queue, timing accumulator and input mapping.
- Add generic physics, texture atlas rendering, animation and audio state
  adapters with authored regression fixtures.

No compatibility with an existing commercial game scene, its assets or its
complete logic is established by this test.

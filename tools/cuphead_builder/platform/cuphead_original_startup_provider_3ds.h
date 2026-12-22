#ifndef CUPHEAD_ORIGINAL_STARTUP_PROVIDER_3DS_H
#define CUPHEAD_ORIGINAL_STARTUP_PROVIDER_3DS_H
#include "cuphead_original_device_boot.h"
#include "cuphead_original_startup_3ds.h"
#include "cuphead_startup_platform_owner_3ds.h"

/* Shared lifetime for the platform half of a real provider. The private
 * attach callback still implements the original asset/lifecycle/renderer
 * services; it may not open a scene or replace the arena. Detach returns 1
 * only once every borrower is released, including partial attachment.
 * Return 0 while a GPU/file borrower still owns resources. A retry sees
 * the same service table and arena; already released borrowers stay released. */
typedef struct {
    void *context;
    int (*attach)(void *,CupOriginalDeviceBoot *,CupOriginalDeviceBootServices *,uint32_t);
    int (*detach)(void *,CupOriginalDeviceBoot *,CupOriginalDeviceBootServices *,uint32_t);
} CupStartupProviderMountOps3ds;

typedef struct CupStartupProviderMount3ds {
    const struct CupStartupProviderMount3ds *owner;
    CupStartupPlatformOwner3ds platform;
    CupOriginalDeviceBoot *boot;
    CupOriginalDeviceBootServices *services;
    CupStartupProviderMountOps3ds ops;
    uint32_t state;
} CupStartupProviderMount3ds;

/* Fresh zeroed persistent mount, boot and service table; all three must be
 * distinct and exclusively owned by the caller. Even after a failed open,
 * call close with the same boot/table, as the startup adapter already does.
 * A refused close retains the SDK/arena; retry only after settling the
 * remaining borrowers. Private providers still supply prepare/release and
 * propagate the drain result from release. */
int cup_startup_provider_mount_3ds_open(CupStartupProviderMount3ds *,CupOriginalDeviceBoot *,
    CupOriginalDeviceBootServices *,uint32_t,size_t,const CupStartupProviderMountOps3ds *);
int cup_startup_provider_mount_3ds_close(CupStartupProviderMount3ds *,CupOriginalDeviceBoot *,
    CupOriginalDeviceBootServices *);

/* Mandatory private SDK provider. Mount the original data, acquire SDK
 * services via the SDK owner and bind a fresh arena; use the same original
 * Shader/Material owner for camera prepare, managed Start, startup renderer
 * lifecycle and opening.resources. Use cup_original_opening_startup_mount_3ds
 * to mount the original Screen-FX reader before wiring the effect camera.
 * Leave opening.resources empty until the effect-chain bind publishes the
 * same Grain owner used by the split original clone. The camera lifecycle
 * bridge requires observed original Awake/OnEnable order and a separate
 * pre-update dispatch for grain Start. Supply the witnessed Start order via the opening pipeline start_order
 * callback. Mount publishes schedule_opening and dispatches those original
 * events before the coroutine; never schedule a Start from rendering. Startup mount owns draw_before_effect
 * on the same surfaces as the effect pass. Supply observe_before_effect
 * only for a complete witnessed clear-only pass, or render_before_effect
 * for a complete live original camera submission. The direct route also
 * requires settle_before_effect to retire its borrowers before scanout.
 * Neither path falls back
 * to the other. Account for geometry, GUI,
 * flares and injected commands; absence from the authored forest is not
 * evidence of absence from the actual camera pass.
 * SDK completion does not attest the original renderer state. BlurGamma's
 * original Start and render pass remain separate from the grain bridge.
 * Bind the frame-owned effect target adapter to the mounted camera registry
 * via cup_opening_effect_targets_3ds_bind_live; then install its ops
 * through cup_original_opening_effects_3ds_bind.
 * Supply the original observed effect order and scoped Blur/Grain plain
 * attestation. The native Grain material route runs the original managed
 * sequence on the mounted CPU; capture can use the scoped Grain view reader
 * for the exact source/destination (including the intermediate). Keep
 * an independent intermediate RenderTexture and RGBA buffer alive until
 * after the camera consumers stop. Bind a separate CPU buffer to the Blur
 * temporary pool via cup_opening_blur_pool_bind, then close the pool before
 * freeing its buffer. Do not use the Blur internal temporary as the retained
 * inter-effect target. The original target descriptor must attest ARGB32 for
 * the actual step source (including the intermediate), not infer it from
 * the byte layout. Publish the same-frame original RT format, wraps, and
 * filter via describe_target for each real sampled wrapper. The provider
 * uses the SDK RenderTexture bank (cuphead_opening_rt_state_3ds.h) for both
 * describe_target and set_target_filter. The native adapter runs
 * it at the original set_filterMode site, reads it back independently and
 * validates the shader's actual resolved sampler. Read the pooled per-pass views to supply exact IA/target
 * and source sampling state. Bind the exact same Blur material owner as
 * the camera lifecycle. PlayerData.inGame and get_Data must come from the
 * same original PlayerData runtime used by title boot, not copied flags.
 * During each title frame the provider must schedule original lifecycle
 * work and dispatch cup_original_device_boot_update_title at the witnessed
 * StartScreen.Update position, before audio/render. Bind the real original
 * Play/LoadScene methods; the native path supplies exact Behaviour.enabled.
 * Once title is active, mount its measured page session with
 * cup_title_display_3ds_mount and supply the
 * complete witnessed batch to cup_title_offscreen_3ds_present. Keep
 * exclusive display ownership and use the calibrated quarter-turn viewport.
 * A refused draw or drain must not be presented as a successful frame.
 * For the opening coroutine clock, mount cup_device_opening_clock_3ds_mount
 * with the live effective Unity settings, and unmount after frame drain.
 * It supplies actual hardware elapsed seconds,
 * not the 60 Hz frame-rate hint or a default time scale.
 * Mount title music using cup_device_title_music_3ds_mount. Its lazy
 * attach hook receives the exact device-published authored names. Bind the
 * generated CupheadCore resource with cup_device_core_prefab_bind. Its
 * engine service restores non-database state; the mount restores authored
 * database references before clone admission and dispatches original closed
 * loader Awake at the authenticated activation sites. It neither invents an
 * activation plan nor supplies other original callbacks. Look up
 * its Instance with cup_aot_boot_asset_loader_current, then bind the cache,
 * operation dictionary and SD queue with those same names. Supply the live DLC policy, shared
 * load-counter storage and real Coroutine identities. The mount performs
 * synchronous first MoveNext and pumps only its own handles before their
 * parent await; leave other loaders and await edges with the real engine.
 * Unmount after frame drain, before releasing queue/storage.
 * Fill the real services
 * table. Release the asset and render-target borrowers before the SDK owner.
 * Do not publish a scene or run Awake: the entry adapter owns exactly one
 * cup_original_device_boot_open call. Retain the resources until release.
 * First stop effect consumers, then call cup_original_opening_startup_unmount_3ds
 * to drain pending opening readback and detach registry/file borrowers.
 * Only then close the opening page bank and surfaces. No rejected image
 * may be presented.
 * Release runs after any prepare attempt, including partial failure. Before
 * successful device boot, detach owns all partial audio cleanup. After
 * successful device boot, the adapter retires the admitted audio owner
 * before invoking release, so detach must tolerate retired audio. Return
 * 1 only when everything is released; return 0 while a borrower is pending.
 * Retry with the same cells, without advancing gameplay. No weak fallback. */
int cup_original_startup_provider_prepare(CupOriginalDeviceBoot *,CupOriginalDeviceBootServices *);
int cup_original_startup_provider_release(CupOriginalDeviceBoot *,CupOriginalDeviceBootServices *);
#endif

#ifndef CUPHEAD_BOOT_RENDERER_SETUP_H
#define CUPHEAD_BOOT_RENDERER_SETUP_H
#include <stdint.h>

#define CUP_BOOT_RENDERER UINT32_C(0x02000af9)
#define CUP_BOOT_RENDERER_CAMERA UINT32_C(0x02000afb)

typedef struct {
    uint32_t renderer_bytes,camera_prefab_offset,renderer_camera_offset;
} CupBootRendererSetupLayout;
extern const CupBootRendererSetupLayout cup_original_opening_renderer_setup_layout;

typedef struct {
    void *context;
    /* Exact typed Instantiate<CupheadRendererCamera> must clone the private
       authored camera forest and dispatch its required Unity lifecycle. */
    int (*instantiate)(void *,unsigned char *,unsigned char **);
    /* Call the authenticated AbstractMonoBehaviour getter (virt=0 base, 1 virtual). */
    int (*transform)(void *,unsigned char *,uint32_t,unsigned char **);
    int (*set_parent_one)(void *,unsigned char *,unsigned char *);
    int (*reset_local_transforms)(void *,unsigned char *);
} CupBootRendererSetupServices;

/* Original Setup slice after verified Awake. No fake camera, automatic
   activation, or transform replacement. Private setup layout comes from
   the original linked builder proof. */
int cup_boot_renderer_setup_original(const CupBootRendererSetupLayout *,
                                     const CupBootRendererSetupServices *,unsigned char *);
typedef struct {
    uint32_t generation;
    unsigned char *instance,*camera;
} CupBootRendererAwakeState;

typedef struct {
    void *context;
    /* Exact nonvirtual AbstractMonoBehaviour.Awake. */
    int (*base_awake)(void *,unsigned char *);
    /* Original Destroy(GameObject), scheduled by the Unity lifecycle provider. */
    int (*schedule_destroy)(void *,unsigned char *);
    const CupBootRendererSetupServices *setup;
} CupBootRendererAwakeServices;

/* Instance publication precedes Setup and survives its failure. Duplicates
   schedule owner destruction and never call Setup. Generation-local state. */
int cup_boot_renderer_awake_original(CupBootRendererAwakeState *,
    const CupBootRendererSetupLayout *,const CupBootRendererAwakeServices *,unsigned char *);
/* Resolve the exact instantiated camera only after original Setup completed.
   Never return the prefab asset, a pre-Setup field, or a retired camera. */
int cup_boot_renderer_live_camera(const CupBootRendererAwakeState *,
    const CupBootRendererSetupLayout *,unsigned char **out);

typedef struct {
    uint32_t prefix_bytes,transform_offset,cached_offset;
} CupBootRendererCacheLayout;
extern const CupBootRendererCacheLayout cup_original_opening_renderer_cache_layout;
int cup_boot_renderer_base_awake(void *context,unsigned char *receiver);
int cup_boot_renderer_transform_cached(const CupBootRendererCacheLayout *,
    unsigned char *receiver,uint32_t virtual_call,unsigned char **out);
#endif

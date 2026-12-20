#ifndef CUPHEAD_OPENING_CAMERA_INSTANCE_H
#define CUPHEAD_OPENING_CAMERA_INSTANCE_H
#include "cuphead_opening_camera_forest.h"
#include "cuphead_boot_renderer_setup.h"

typedef struct {
    void *context;
    unsigned char *prefab_asset;
    const CupOpeningCameraForestPlan *plan;
    const uint8_t *excluded;
    uint32_t exclusion_count;
    unsigned char **owners,**components;
    uint32_t owner_count,component_count;
    /* Private generated clone constructor and real shader asset provider. */
    int (*prepare)(uint32_t,unsigned char **,uint32_t,unsigned char **,uint32_t,
                   CupOpeningCameraComponents *,CupOpeningShaderResolve,void *);
    CupOpeningShaderResolve shader;
    void *shader_context; /* NULL uses the legacy activation context. */
    /* Dispatch exact original Awake/OnEnable for eligible components using
     * the completed clone and current original engine lifecycle state. */
    int (*activate)(void *,uint32_t,const CupOpeningCameraComponents *,
                    unsigned char *const *,uint32_t,unsigned char *const *,uint32_t);
} CupOpeningCameraInstanceServices;

typedef struct CupOpeningCameraInstance {
    const struct CupOpeningCameraInstance *owner;
    const CupOpeningCameraInstanceServices *services;
    CupOpeningCameraComponents ready;
    uint32_t generation,epoch;
    uint8_t attempted,busy,failed;
} CupOpeningCameraInstance;

int cup_opening_camera_instance_bind(CupOpeningCameraInstance *,const CupOpeningCameraInstanceServices *);
/* Emitted with the private camera forest and original grain source. Pins
 * the generated clone constructor; the caller cannot select another plan.
 * The storage and exact tables must remain exclusive through scene 0.
 * On refusal neither the instance nor its previous service storage is used. */
int cup_original_opening_camera_bind_instance(CupOpeningCameraInstance *,CupOpeningCameraInstanceServices *,
    unsigned char *prefab,const uint8_t *excluded,uint32_t exclusion_count,
    unsigned char **owners,uint32_t owner_count,unsigned char **components,uint32_t component_count,
    CupOpeningShaderResolve shader,
    int (*activate)(void *,uint32_t,const CupOpeningCameraComponents *,
                    unsigned char *const *,uint32_t,unsigned char *const *,uint32_t),
    void *context);

typedef int (*CupOpeningCameraActivate)(void *,uint32_t,const CupOpeningCameraComponents *,
                    unsigned char *const *,uint32_t,unsigned char *const *,uint32_t);
int cup_original_opening_camera_bind_instance_split(CupOpeningCameraInstance *,CupOpeningCameraInstanceServices *,
    unsigned char *,const uint8_t *,uint32_t,unsigned char **,uint32_t,unsigned char **,uint32_t,
    CupOpeningShaderResolve,void *,CupOpeningCameraActivate,void *);

/* Private serialized camera prefab resolver. It must return an asset-only
 * wrapper authenticated by the precise source file and signed path-ID bits.
 * Links the registered Cuphead.renderer and renderer.cameraPrefab fields. */
typedef int (*CupOpeningCameraAssetResolve)(void *,const char *,uint32_t,uint32_t,unsigned char **);
int cup_original_opening_bind_camera_asset(uint32_t generation,unsigned char *const *owners,
    uint32_t owner_count,unsigned char *const *components,uint32_t component_count,
    CupOpeningCameraAssetResolve,void *,unsigned char **);
/* Private linked setup-layout entry. Calls original Awake, checked cached
 * Transform and original camera reset; parenting and deferred destruction
 * still use the live Unity lifecycle owner's services. */
int cup_original_opening_renderer_awake(CupOpeningCameraInstance *,CupBootRendererAwakeState *,
    unsigned char *receiver,void *context,
    int (*parent)(void *,unsigned char *,unsigned char *),
    int (*destroy)(void *,unsigned char *));
/* CupBootRendererSetupServices.instantiate implementation. Neither a failed
 * constructor nor failed Awake can be retried in the same staged runtime. */
int cup_opening_camera_instantiate(void *,unsigned char *,unsigned char **);
/* Only usable after original CupheadRenderer.Setup returns the same camera.
 * Rendering still needs live camera state, render targets and composition. */
int cup_opening_camera_instance_read(const CupOpeningCameraInstance *,const CupBootRendererAwakeState *,
    const CupBootRendererSetupLayout *,CupOpeningCameraComponents *);
/* Serialized defaults bound to the live original clone. Not proof the
 * runtime has not changed Camera.rect, clearFlags, or targetTexture. */
int cup_opening_camera_instance_authored_render(const CupOpeningCameraInstance *,
    const CupBootRendererAwakeState *,const CupBootRendererSetupLayout *,
    const unsigned char *camera,const CupOpeningCameraRenderAuthored **);
#endif

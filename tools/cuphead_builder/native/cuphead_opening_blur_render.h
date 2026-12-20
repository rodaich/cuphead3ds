#ifndef CUPHEAD_OPENING_BLUR_RENDER_H
#define CUPHEAD_OPENING_BLUR_RENDER_H
#include <stdint.h>

/* Private generated descriptor: exact original property and SettingsData layout. */
typedef struct {
    const uint16_t *property;
    uint32_t length, overscan_offset;
} CupOpeningBlurRenderBinding;
extern const CupOpeningBlurRenderBinding cup_original_opening_blur_render_binding;

/* Targets are opaque Unity handles. The owner authenticates scope, frame and
 * target identities and stages all writes until the separate frame commit.
 * A nonzero lease returned from acquire must always be dropped exactly once,
 * even after failure, bad output or a transition to a different frame. Drop
 * must dispatch ReleaseTemporary for successful draws and abort otherwise.
 * A failed drop must still retire the lease. No callback here may present. */
typedef struct {
    void *context;
    int (*current)(void *,uint32_t);
    int (*resources)(void *,unsigned char *,uint32_t *);
    int (*plain)(void *,unsigned char *,unsigned char *);
    int (*width)(void *,unsigned char *,uint32_t *);
    int (*height)(void *,unsigned char *,uint32_t *);
    int (*format)(void *,unsigned char *,uint32_t *);
    int (*set_filter)(void *,unsigned char *,uint32_t);
    int (*settings)(void *,unsigned char **);
    int (*filter)(void *,unsigned char *,uint32_t *);
    int (*brightness)(void *,unsigned char *,uint32_t *);
    int (*pow)(void *,uint32_t,uint32_t,uint32_t *);
    int (*vector)(void *,unsigned char *,const unsigned char *,const uint32_t[4]);
    int (*acquire)(void *,uint32_t,uint32_t,uint32_t,uint32_t,unsigned char **,uint32_t *);
    int (*blit)(void *,unsigned char *,unsigned char *,unsigned char *,uint32_t);
    int (*drop)(void *,uint32_t,int);
    /* Zero-initialize once for this live owner; never reset during callbacks. */
    unsigned busy;
} CupOpeningBlurRender;

int cup_opening_blur_render_original(CupOpeningBlurRender *,uint32_t,
                                    unsigned char *,unsigned char *,unsigned char *);
#endif

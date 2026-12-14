#ifndef CUPHEAD_OPENING_SUBMIT_GPU_H
#define CUPHEAD_OPENING_SUBMIT_GPU_H
#include "cuphead_opening_material.h"
#include "cuphead_opening_vertex_gpu.h"

typedef struct {
    CupOpeningVertexGpu *gpu;
    shaderProgram_s *restore;
    void *context;
    /* Certify the active render target pair and this specific draw within it. */
    int (*active)(void *,uint32_t generation,uint32_t epoch,uint32_t frame,
                  unsigned char *source,unsigned char *destination);
    /* Only authenticated Unity built-ins from this draw. No arbitrary default. */
    int (*builtin)(void *,uint32_t pass,const char *buffer,const char *variable,
                   uint32_t byte_offset,uint32_t *value);
    /* Called while the selected SDK shader is bound. Owner prepares the pixel
     * path and actual buffers and does not switch programs or end the frame. */
    int (*geometry)(void *,uint32_t pass,unsigned char *source,unsigned char *destination,
                    unsigned char *material);
    uint32_t frame;
} CupOpeningSubmitGpu;

/* Callable at the synchronous original material blit; wrap in a small owner
 * adapter if other Unity backend methods use a different context. */
int cup_opening_submit_gpu(void *,uint32_t generation,uint32_t epoch,
    unsigned char *source,unsigned char *destination,unsigned char *material,
    uint32_t pass,const CupOpeningMaterial *numeric);
#endif

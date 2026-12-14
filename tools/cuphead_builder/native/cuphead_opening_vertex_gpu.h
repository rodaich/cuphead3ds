#ifndef CUPHEAD_OPENING_VERTEX_GPU_H
#define CUPHEAD_OPENING_VERTEX_GPU_H
#include <3ds/types.h>
#include <3ds/result.h>
#include <3ds/gpu/gpu.h>
#include <3ds/gpu/shaderProgram.h>
#include <3ds/services/gspgpu.h>
#include <3ds/gfx.h>
#include <citro3d.h>
#include "cuphead_opening_vertex_pack.h"

typedef struct {
    u32 *storage[CUP_OPENING_VERTEX_PASSES];
    DVLB_s *binary[CUP_OPENING_VERTEX_PASSES];
    shaderProgram_s program[CUP_OPENING_VERTEX_PASSES];
    uint8_t initialized, ready, busy;
} CupOpeningVertexGpu;

/* All render operations are synchronous on the thread owning Citro3D.
 * The render owner provides an authoritative active-frame check; epoch alone
 * is not sufficient. The body sets the pass's real textures/TEVs/attributes
 * and issues geometry; it must never switch shader or end/destroy the frame. */
typedef int (*CupOpeningVertexFrame)(void *, uint32_t epoch, uint32_t frame);
typedef int (*CupOpeningVertexGeometry)(void *, uint32_t pass);
typedef int (*CupOpeningVertexIdle)(void *);

/* State starts zeroed; loads only the generated linked programs, not SD data. */
int cup_opening_vertex_gpu_open(CupOpeningVertexGpu *gpu);
/* Restore must be a separate live program known to the render owner; its non-
 * program graphics state and uniform restoration remain the caller's duty. */
int cup_opening_vertex_gpu_submit(CupOpeningVertexGpu *gpu, uint32_t pass,
    uint32_t expected_epoch, uint32_t frame, CupOpeningVertexEpoch epoch,
    CupOpeningVertexRead read, CupOpeningVertexFrame active,
    CupOpeningVertexGeometry geometry, shaderProgram_s *restore, void *ctx);
/* Call before C3D_Fini after ending all frames and restoring a separate shader.
 * Idle certifies those owner conditions; FrameSync waits for submitted work. */
int cup_opening_vertex_gpu_close(CupOpeningVertexGpu *gpu, CupOpeningVertexIdle idle, void *ctx);
#endif

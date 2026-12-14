#include "cuphead_opening_vertex_gpu.h"
#include <stdlib.h>
#include <string.h>

static void release(CupOpeningVertexGpu *gpu) {
    for (unsigned i = 0; i < CUP_OPENING_VERTEX_PASSES; i++) {
        if (gpu->initialized & (1u << i))
            shaderProgramFree(&gpu->program[i]);
        if (gpu->binary[i])
            DVLB_Free(gpu->binary[i]);
        free(gpu->storage[i]);
    }
    memset(gpu, 0, sizeof(*gpu));
}

int cup_opening_vertex_gpu_open(CupOpeningVertexGpu *gpu) {
    if (!gpu || gpu->initialized || gpu->ready || gpu->busy)
        return 0;
    CupOpeningVertexGpu draft = {0};
    for (unsigned i = 0; i < CUP_OPENING_VERTEX_PASSES; i++) {
        const CupOpeningVertexSpec *spec = cup_opening_vertex_spec(i);
        if (!spec)
            goto fail;
        size_t bytes = (size_t)spec->num_words * sizeof(u32);
        draft.storage[i] = malloc(bytes);
        if (!draft.storage[i])
            goto fail;
        memcpy(draft.storage[i], spec->words, bytes);
        draft.binary[i] = DVLB_ParseFile(draft.storage[i], (u32)bytes);
        if (!draft.binary[i] || draft.binary[i]->numDVLE != 1 ||
            draft.binary[i]->DVLE[0].type != VERTEX_SHDR)
            goto fail;
        if (R_FAILED(shaderProgramInit(&draft.program[i])))
            goto fail;
        draft.initialized |= 1u << i;
        if (R_FAILED(shaderProgramSetVsh(&draft.program[i], &draft.binary[i]->DVLE[0])))
            goto fail;
    }
    draft.ready = 1;
    *gpu = draft; /* No address of a draft program was bound to Citro3D. */
    return 1;
fail:
    release(&draft);
    return 0;
}

int cup_opening_vertex_gpu_submit(CupOpeningVertexGpu *gpu, uint32_t pass,
    uint32_t expected_epoch, uint32_t frame, CupOpeningVertexEpoch epoch,
    CupOpeningVertexRead read, CupOpeningVertexFrame active,
    CupOpeningVertexGeometry geometry, shaderProgram_s *restore, void *ctx) {
    if (!gpu || !gpu->ready || gpu->busy || !expected_epoch || !frame ||
        !epoch || !read || !active || !geometry || !restore || !restore->vertexShader ||
        pass >= CUP_OPENING_VERTEX_PASSES)
        return 0;
    for (unsigned i = 0; i < CUP_OPENING_VERTEX_PASSES; i++)
        if (restore == &gpu->program[i])
            return 0;
    gpu->busy = 1;
    CupOpeningVertexDraw draw;
    int ok = 0;
    if (active(ctx, expected_epoch, frame) &&
        cup_opening_vertex_stage(pass, expected_epoch, epoch, read, ctx, &draw) &&
        active(ctx, expected_epoch, frame) && epoch(ctx) == expected_epoch) {
        C3D_BindProgram(&gpu->program[pass]);
        for (unsigned i = 0; i < draw.spec->num_uniforms; i++) {
            float xyzw[4];
            _Static_assert(sizeof(xyzw) == sizeof(draw.uniform_words[0]), "binary32 vector");
            memcpy(xyzw, draw.uniform_words[i], sizeof(xyzw));
            C3D_FVUnifSet(GPU_VERTEX_SHADER, (int)i, xyzw[0], xyzw[1], xyzw[2], xyzw[3]);
        }
        ok = geometry(ctx, pass) && active(ctx, expected_epoch, frame) &&
             epoch(ctx) == expected_epoch;
        C3D_BindProgram(restore);
    }
    gpu->busy = 0;
    return ok;
}

int cup_opening_vertex_gpu_close(CupOpeningVertexGpu *gpu, CupOpeningVertexIdle idle, void *ctx) {
    if (!gpu || !idle || !gpu->ready || gpu->busy)
        return 0;
    gpu->busy = 1;
    if (!idle(ctx)) {
        gpu->busy = 0;
        return 0;
    }
    C3D_FrameSync();
    release(gpu);
    return 1;
}

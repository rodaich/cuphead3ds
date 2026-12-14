/* Host-only: real libctru shader loading, observed Citro3D API boundary. */
#include "cuphead_opening_vertex_gpu.h"
#include <assert.h>
#include <string.h>

C3D_FVec C3D_FVUnif[2][C3D_FVUNIF_COUNT];
bool C3D_FVUnifDirty[2][C3D_FVUNIF_COUNT];
static CupOpeningVertexGpu gpu;
static shaderProgram_s previous;
static shaderInstance_s previous_vsh;
static uint32_t binds, syncs, issued, epoch_value = 8;
static shaderProgram_s *bound;
static int allow_frame = 1, allow_idle, fail_read, fail_geometry;

void C3D_BindProgram(shaderProgram_s *program) {
    assert(program && program->vertexShader);
    binds++;
    bound = program;
}
void C3D_FrameSync(void) { assert(bound == &previous); syncs++; }
static uint32_t epoch(void *ctx) { (void)ctx; return epoch_value; }
static int frame(void *ctx, uint32_t e, uint32_t f) {
    (void)ctx;
    return allow_frame && e == 8 && f == 4;
}
static int idle(void *ctx) { (void)ctx; return allow_idle; }
static int uniform_words(void *ctx, uint32_t pass, uint32_t buffer, uint32_t vector, uint32_t out[4]) {
    (void)ctx;
    assert(pass == 1 && buffer == 2 && vector == 8);
    out[0]=0x80000000u; out[1]=0x3f800000u; out[2]=0x40000000u; out[3]=0x40400000u;
    return !fail_read;
}
static int geometry(void *ctx, uint32_t pass) {
    (void)ctx;
    assert(pass == 1 && bound == &gpu.program[1]);
    C3D_FVec v = C3D_FVUnif[GPU_VERTEX_SHADER][0];
    uint32_t x = 0;
    memcpy(&x, &v.x, sizeof x);
    assert(x == 0x80000000u && v.y == 1.0f && v.z == 2.0f && v.w == 3.0f);
    assert(C3D_FVUnifDirty[GPU_VERTEX_SHADER][0]);
    assert(!cup_opening_vertex_gpu_close(&gpu, idle, NULL));
    issued++;
    return !fail_geometry;
}
static int submit(void) {
    return cup_opening_vertex_gpu_submit(&gpu, 1, 8, 4, epoch, uniform_words,
                                         frame, geometry, &previous, NULL);
}
int main(void) {
    previous.vertexShader = &previous_vsh;
    assert(cup_opening_vertex_gpu_open(&gpu));
    assert(!cup_opening_vertex_gpu_open(&gpu));
    fail_read = 1;
    assert(!submit() && !binds && !issued);
    fail_read = 0; allow_frame = 0;
    assert(!submit() && !binds);
    allow_frame = 1;
    assert(submit() && binds == 2 && issued == 1 && bound == &previous);
    fail_geometry = 1;
    assert(!submit() && binds == 4 && issued == 2 && bound == &previous);
    assert(!cup_opening_vertex_gpu_close(&gpu, idle, NULL) && !syncs);
    allow_idle = 1;
    assert(cup_opening_vertex_gpu_close(&gpu, idle, NULL) && syncs == 1);
    assert(!submit() && !gpu.ready);
    return 0;
}

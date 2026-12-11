"""Minimal bounded scene bootstrap for original synthetic applications."""
import struct
import zlib

MAX_OBJECTS = 64

def scene_bytes(objects):
    """Serialize (id, type, parent_index, active, initial_state) records."""
    if not 1 <= len(objects) <= MAX_OBJECTS:
        raise ValueError("invalid object count")
    payload = b"".join(struct.pack("<IIIII", *row) for row in objects)
    return struct.pack("<4sIIII", b"SCN1", 1, len(objects), len(payload),
                       zlib.crc32(payload)) + payload

SCENE_RUNTIME = r"""
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define SCENE_CAP 64u
#define SCENE_ROOT 0xffffffffu

typedef struct {
    uint32_t id, type, parent, local_active, state, effective_active;
} SceneObject;
typedef int (*SceneCallback)(uint32_t id, uint32_t *state, uint32_t frame);
typedef struct {
    uint32_t type;
    SceneCallback awake, start, update;
} SceneType;
typedef struct {
    SceneObject objects[SCENE_CAP];
    uint32_t count, frame, phase;
    const SceneType *types;
    size_t type_count;
} Scene;

static uint32_t scene_read_u32(const unsigned char *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}
static uint32_t scene_crc(const unsigned char *p, size_t n) {
    uint32_t crc = 0xffffffffu;
    for (size_t i = 0; i < n; ++i) {
        crc ^= p[i];
        for (unsigned bit = 0; bit < 8; ++bit)
            crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1u)));
    }
    return ~crc;
}
static int scene_load(Scene *scene, const char *path) {
    unsigned char header[20], payload[SCENE_CAP * 20];
    Scene candidate = {0};
    FILE *f = fopen(path, "rb");
    if (!f) return 40;
    size_t n = fread(header, 1, sizeof(header), f);
    if (n != sizeof(header) || memcmp(header, "SCN1", 4) ||
        scene_read_u32(header + 4) != 1) { fclose(f); return 41; }
    uint32_t count = scene_read_u32(header + 8);
    uint32_t bytes = scene_read_u32(header + 12);
    if (!count || count > SCENE_CAP || bytes != count * 20u) {
        fclose(f); return 41;
    }
    n = fread(payload, 1, bytes, f);
    int extra = fgetc(f), error = ferror(f);
    fclose(f);
    if (n != bytes || extra != EOF || error) return 41;
    if (scene_crc(payload, bytes) != scene_read_u32(header + 16)) return 42;
    for (uint32_t i = 0; i < count; ++i) {
        const unsigned char *p = payload + i * 20;
        SceneObject *o = &candidate.objects[i];
        o->id = scene_read_u32(p); o->type = scene_read_u32(p+4);
        o->parent = scene_read_u32(p+8); o->local_active = scene_read_u32(p+12);
        o->state = scene_read_u32(p+16);
        if (!o->id || !o->type || o->local_active > 1 ||
            (o->parent != SCENE_ROOT && o->parent >= i)) return 43;
        for (uint32_t j = 0; j < i; ++j)
            if (candidate.objects[j].id == o->id) return 43;
        o->effective_active = o->local_active &&
            (o->parent == SCENE_ROOT || candidate.objects[o->parent].effective_active);
    }
    candidate.count = count; candidate.phase = 1;
    *scene = candidate;
    return 0;
}
static const SceneType *scene_find(const SceneType *types, size_t n, uint32_t id) {
    for (size_t i = 0; i < n; ++i) if (types[i].type == id) return &types[i];
    return NULL;
}
static int scene_boot(Scene *scene, const SceneType *types, size_t n) {
    if (scene->phase != 1 || !types || !n || n > SCENE_CAP) return 44;
    for (size_t i = 0; i < n; ++i) {
        if (!types[i].type) return 44;
        for (size_t j = 0; j < i; ++j)
            if (types[i].type == types[j].type) return 44;
    }
    for (uint32_t i = 0; i < scene->count; ++i)
        if (!scene_find(types, n, scene->objects[i].type)) return 45;
    // All active Awake callbacks precede all active Start callbacks.
    scene->types = types; scene->type_count = n;
    scene->phase = 3; // failed until all callbacks finish
    for (unsigned pass = 0; pass < 2; ++pass) {
        for (uint32_t i = 0; i < scene->count; ++i) {
            SceneObject *o = &scene->objects[i];
            const SceneType *type = scene_find(types, n, o->type);
            SceneCallback fn = pass ? type->start : type->awake;
            if (o->effective_active && fn && fn(o->id, &o->state, 0)) return 46;
        }
    }
    scene->phase = 2;
    return 0;
}
static int scene_tick(Scene *scene) {
    if (scene->phase != 2 || scene->frame == 0xffffffffu || !scene->types || !scene->type_count) return 44;
    const SceneType *types = scene->types;
    size_t n = scene->type_count;
    for (uint32_t i = 0; i < scene->count; ++i)
        if (!scene_find(types, n, scene->objects[i].type)) return 45;
    scene->phase = 3;
    for (uint32_t i = 0; i < scene->count; ++i) {
        SceneObject *o = &scene->objects[i];
        const SceneType *type = scene_find(types, n, o->type);
        if (o->effective_active && type->update &&
            type->update(o->id, &o->state, scene->frame)) return 46;
    }
    ++scene->frame;
    scene->phase = 2;
    return 0;
}
"""

FIXTURE_ROWS = [
    (1, 1, 0xffffffff, 1, 10),
    (2, 2, 0, 1, 20),
    (3, 1, 0, 0, 30),
    (4, 2, 2, 1, 40),
]

SCENE_FIXTURE = r"""
extern unsigned int cup_aot_06000005(unsigned int, unsigned int);
static unsigned phase_trace[12], trace_n;
static int scene_apply(uint32_t id, uint32_t *state, uint32_t event, uint32_t delta) {
    if (trace_n >= 12) return 1;
    phase_trace[trace_n++] = event * 10 + id;
    *state = cup_aot_06000005(*state, delta);
    return 0;
}
static int awake1(uint32_t id, uint32_t *s, uint32_t frame) { (void)frame; return scene_apply(id,s,1,1); }
static int start1(uint32_t id, uint32_t *s, uint32_t frame) { (void)frame; return scene_apply(id,s,2,2); }
static int update1(uint32_t id, uint32_t *s, uint32_t frame) { (void)frame; return scene_apply(id,s,3,3); }
static int awake2(uint32_t id, uint32_t *s, uint32_t frame) { (void)frame; return scene_apply(id,s,1,4); }
static int start2(uint32_t id, uint32_t *s, uint32_t frame) { (void)frame; return scene_apply(id,s,2,5); }
static int update2(uint32_t id, uint32_t *s, uint32_t frame) { (void)frame; return scene_apply(id,s,3,6); }
static int verify_scene_boot(const char *path) {
    const SceneType types[] = {{1,awake1,start1,update1},{2,awake2,start2,update2}};
    static const unsigned expected[] = {11,12,21,22,31,32,31,32,31,32};
    Scene scene = {0};
    trace_n = 0;
    int status = scene_load(&scene, path);
    if (status) return status;
    if ((status = scene_boot(&scene, types, 2))) return status;
    if (scene_boot(&scene, types, 2) != 44) return 47;
    for (unsigned i = 0; i < 3; ++i)
        if ((status = scene_tick(&scene))) return status;
    if (scene.count != 4 || scene.frame != 3 || trace_n != 10 ||
        memcmp(phase_trace, expected, sizeof(expected)) ||
        scene.objects[0].state != 22 || scene.objects[1].state != 47 ||
        scene.objects[2].state != 30 || scene.objects[3].state != 40) return 47;
    return 0;
}
"""

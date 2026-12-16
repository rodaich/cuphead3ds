#include "cuphead_opening_material.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_start_fx_cache.h"
/* Keep this bridge usable in freestanding ARM builds. */
static int text_equal(const char *a, const char *b) {
    if (!a || !b) return 0;
    while (*a && *a == *b) {
        ++a;
        ++b;
    }
    return *a == *b;
}

int cup_opening_material_begin(CupOpeningMaterial *s, const unsigned char *material,
                               uint32_t epoch) {
    if (!s) return 0;
    *s = (CupOpeningMaterial){0};
    if (!material || !epoch) return 0;
    CupOpeningMaterial draft = {.material=material, .generation=cup_rt_generation(), .epoch=epoch};
    if (!draft.generation || !cup_rt_typeof(material)) return 0;
    for (uint32_t i=0; i<CUP_OPENING_MATERIAL_KEYS; i++) {
        const CupOpeningMaterialKey *key = &cup_original_opening_material_keys[i];
        if (!key->words) continue;
        if (key->words != 1 && key->words != 4) return 0;
        draft.keys[i] = cup_rt_intern_string(key->units, key->length);
        if (!draft.keys[i] || cup_rt_generation() != draft.generation) return 0;
    }
    *s = draft;
    return 1;
}

static int current(const CupOpeningMaterial *s) {
    return s && s->epoch && s->generation == cup_rt_generation() &&
           cup_rt_typeof(s->material) != 0;
}

static int set(CupOpeningMaterial *s, const unsigned char *material,
               const unsigned char *key, const uint32_t *words, uint32_t count) {
    if (!current(s) || s->sealed || material != s->material || !key || !words)
        return 0;
    for (uint32_t i=0; i<CUP_OPENING_MATERIAL_KEYS; i++) {
        if (s->keys[i] != key || cup_original_opening_material_keys[i].words != count)
            continue;
        for (uint32_t j = 0; j < count; ++j) s->values[i][j] = words[j];
        s->written |= (uint8_t)(1u<<i);
        return 1;
    }
    return 0;
}

int cup_opening_material_vector(void *s, unsigned char *mat, const unsigned char *key,
                                const uint32_t words[4]) {
    return set(s,mat,key,words,4);
}

int cup_opening_material_float(void *s, unsigned char *mat, const unsigned char *key,
                               uint32_t word) {
    return set(s,mat,key,&word,1);
}

int cup_opening_material_grain(CupOpeningMaterial *s,const unsigned char *mat,
    const unsigned char *key,const unsigned char *texture)
{
    /* The original generated shader route table proves that IL key 2 is the
       only non-_MainTex resource. A missing write retains the material state. */
    const CupOpeningMaterialKey *k=&cup_original_opening_material_keys[2];
    if (!current(s) || s->sealed || s->material!=mat || !key || s->grain_texture ||
        !k->units || !k->length || k->words || cup_rt_typeof(texture)!=CUP_START_FX_TEXTURE ||
        cup_rt_intern_string(k->units,k->length)!=key || !current(s)) return 0;
    s->grain_texture=texture;
    return 1;
}

int cup_opening_material_seal(CupOpeningMaterial *s, const unsigned char *mat,
                              uint32_t epoch) {
    if (!current(s) || s->material != mat || s->epoch != epoch || s->sealed) return 0;
    for (uint32_t i=0;i<CUP_OPENING_MATERIAL_KEYS;i++)
        if (s->keys[i] && !(s->written & (1u<<i))) return 0;
    s->sealed = 1;
    return 1;
}

static const CupOpeningMaterialBinding *binding(uint32_t pass,const char *buffer,
                                                 const char *variable) {
    if (pass >= 3 || !buffer || !variable) return 0;
    const CupOpeningMaterialPass *p = &cup_original_opening_material_passes[pass];
    for (uint32_t i=0;i<p->count;i++) {
        const CupOpeningMaterialBinding *b = &p->bindings[i];
        if (text_equal(buffer,b->buffer) && text_equal(variable,b->variable)) return b;
    }
    return 0;
}

int cup_opening_material_owns(uint32_t pass,const char *buffer,const char *variable) {
    return binding(pass,buffer,variable) != 0;
}

int cup_opening_material_word(const void *context, uint32_t pass, const char *buffer,
                              const char *variable, uint32_t offset, uint32_t *word) {
    const CupOpeningMaterial *s = context;
    if (!current(s) || !s->sealed || (offset & 3) || !word) return 0;
    const CupOpeningMaterialBinding *b = binding(pass,buffer,variable);
    if (!b || b->key >= CUP_OPENING_MATERIAL_KEYS || offset/4 >= b->width ||
        b->width > cup_original_opening_material_keys[b->key].words ||
        !(s->written & (1u<<b->key))) return 0;
    *word = s->values[b->key][offset/4];
    return 1;
}

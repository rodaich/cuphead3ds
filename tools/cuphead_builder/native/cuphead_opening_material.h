#ifndef CUPHEAD_OPENING_MATERIAL_H
#define CUPHEAD_OPENING_MATERIAL_H
#include <stdint.h>

#define CUP_OPENING_MATERIAL_KEYS 7u
typedef struct {
    const uint16_t *units;
    uint16_t length, words; /* original SetFloat / SetVector; zero for texture */
} CupOpeningMaterialKey;
typedef struct {
    const char *buffer, *variable;
    uint8_t key, width;
} CupOpeningMaterialBinding;
typedef struct {
    const CupOpeningMaterialBinding *bindings;
    uint32_t count;
} CupOpeningMaterialPass;
extern const CupOpeningMaterialKey cup_original_opening_material_keys[CUP_OPENING_MATERIAL_KEYS];
extern const CupOpeningMaterialPass cup_original_opening_material_passes[3];

typedef struct {
    const unsigned char *material, *keys[CUP_OPENING_MATERIAL_KEYS];
    uint32_t generation, epoch;
    uint32_t values[CUP_OPENING_MATERIAL_KEYS][4];
    uint8_t written, sealed;
    const unsigned char *grain_texture; /* optional exact authored SetTexture for this draw */
} CupOpeningMaterial;

/* Caller owns material lifetime and supplies the genuine OnRenderImage receiver's
 * material. Begin once per draw, then pass SetFloat/Vector calls from that draw. */
int cup_opening_material_begin(CupOpeningMaterial *, const unsigned char *, uint32_t epoch);
int cup_opening_material_vector(void *, unsigned char *, const unsigned char *, const uint32_t[4]);
int cup_opening_material_float(void *, unsigned char *, const unsigned char *, uint32_t);
int cup_opening_material_grain(CupOpeningMaterial *,const unsigned char *,const unsigned char *,const unsigned char *);
int cup_opening_material_seal(CupOpeningMaterial *, const unsigned char *, uint32_t epoch);
/* CupOpeningNamedWord provider only for authenticated managed writes. Return
 * false for globals, textures or unavailable words. Those need other services. */
int cup_opening_material_owns(uint32_t pass,const char *buffer,const char *variable);
int cup_opening_material_word(const void *, uint32_t pass, const char *buffer,
                             const char *variable, uint32_t offset, uint32_t *word);
#endif

#ifndef CUPHEAD_OPENING_GRAIN_SOURCE_H
#define CUPHEAD_OPENING_GRAIN_SOURCE_H
#include <stdint.h>

#define CUP_U_OPENING_SHADER_ASSET UINT32_C(0x02ffffe8)
#define CUP_OPENING_SHADER_KEY_BYTES 32u
#define CUP_OPENING_GRAIN_WORDS 8u

typedef struct {
    uint32_t shader_slot,animated_slot,slots[CUP_OPENING_GRAIN_WORDS];
    uint8_t animated,shader_key[CUP_OPENING_SHADER_KEY_BYTES];
    uint32_t words[CUP_OPENING_GRAIN_WORDS];
} CupOpeningGrainSource;

extern const CupOpeningGrainSource cup_original_opening_grain_source;
/* The provider must return the generation-local shader asset wrapper for
 * the exact verified original source. Its 32-byte payload is the asset key;
 * compiled shader handles are associated externally by the shader backend. */
typedef int (*CupOpeningShaderResolve)(void *,uint32_t,const uint8_t *,unsigned char **);
int cup_opening_grain_hydrate(uint32_t,unsigned char *,const CupOpeningGrainSource *,
                              CupOpeningShaderResolve,void *);
#endif

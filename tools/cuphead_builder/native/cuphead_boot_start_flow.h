#ifndef CUPHEAD_BOOT_START_FLOW_H
#define CUPHEAD_BOOT_START_FLOW_H
#include "cuphead_start_fx_animation.h"
#include "cuphead_start_fx_cache.h"
#include "cuphead_start_font_dispatch.h"
#include "cuphead_start_wait_clock.h"

typedef struct {
    CupFirstStartStep (*start)(CupFirstStart *,uint32_t,unsigned char *,CupFirstStartContinuation *);
    CupFirstStartMove fx_parent,title_parent,title_child,animate_child,fonts_parent;
    int (*find_fx)(void *,unsigned char **);
    int (*initialize_fx)(void *,unsigned char *,unsigned char *);
    int (*dispatch_fonts)(void *,unsigned char **);
} CupBootStartMethods;

typedef struct {
    CupStartFxTextureCache *textures;
    CupStartFxAnimation clock;
    CupStartFxInitialize renderer; /* start_animation is owned by the flow. */
    CupStartTitleSource settings;
    CupStartFontLoadService fonts;
    CupFirstStartContinuation later; /* actual original PC8+ methods */
    CupFirstStartAwaitPoll await_engine; /* real fonts / waits / SceneLoader */
    void *await_context;
} CupBootStartServices;

typedef struct CupBootStartFlow {
    const struct CupBootStartFlow *owner;
    CupBootStartMethods original;
    CupBootStartServices services;
    CupFirstStart parent;
    CupFirstStartContinuation entry;
    CupFirstStartFx fx;
    CupStartFxInitialize effect;
    CupStartFxAnimationTask grain;
    CupStartTitleParent title;
    CupStartTitleCoroutine title_task;
    CupStartFonts fonts;
    CupStartWaitClock scaled_wait;
    uint32_t generation,frame,parent_frame,delta_frame,delta_bits;
    uint8_t started,busy,failed,reading_delta;
} CupBootStartFlow;

/* Bind once to the live scene-0 generation, after source archive admission.
 * Field pointers remain owned by the engine. The methods table is supplied
 * by the authenticated original generated translation unit. */
int cup_boot_start_flow_bind(CupBootStartFlow *,uint32_t,const CupBootStartMethods *,const CupBootStartServices *);
/* Defined only when all linked original phase-0 fragments pass raw CLR proof. */
int cup_boot_start_flow_bind_original(CupBootStartFlow *,uint32_t,const CupBootStartServices *);
int cup_boot_start_flow_begin_frame(CupBootStartFlow *,uint32_t);
/* Internal scaled-delta service for original startup coroutines. Samples
 * the provider once on demand and returns identical bits in that frame. */
int cup_boot_start_flow_delta_time(void *,uint32_t *);
CupFirstStartStep cup_boot_start_flow_start(CupBootStartFlow *,unsigned char *);
CupFirstStartStep cup_boot_start_flow_resume(CupBootStartFlow *);
/* The engine calls this at its coroutine update phase. The first synchronous
 * advance during StartCoroutine never turns into a second advance that frame. */
int cup_boot_start_flow_tick_effect(CupBootStartFlow *);
#endif

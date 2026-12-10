#ifndef CUPHEAD_REVIVE_POSITION_H
#define CUPHEAD_REVIVE_POSITION_H
#include "cuphead_unity_objects.h"

/* Checked support for an authored plain root player. The real production
 * provider must reserve and synchronize transforms/physics/presentation in
 * original order. Returning success is a commitment, not a dry-run receipt. */
typedef struct {
    void *context;
    int (*prepare)(void *,uint32_t,const unsigned char *,const CupTransformPoseWords *,const uint32_t *);
    int (*commit)(void *,uint32_t,const unsigned char *,const CupTransformPoseWords *,const uint32_t *);
} CupRevivePositionServices;
int cup_u_bind_revive_position(const CupRevivePositionServices *services);
int cup_u_set_revive_root_position(const unsigned char *player,unsigned char *transform,const uint32_t xyz[3]);
#endif

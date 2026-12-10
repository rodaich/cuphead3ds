#ifndef CUPHEAD_GAMEOBJECT_ACTIVATION_H
#define CUPHEAD_GAMEOBJECT_ACTIVATION_H
#include "cuphead_unity_objects.h"

/* Game-thread, non-reentrant activation for an enrolled source scope. The
 * provider must verify the true affected components and their original order,
 * preflight lifecycle/physics/presentation admission without write/allocation,
 * and dispatch synchronously after activeSelf is committed. Changes are in
 * registry order, not a Unity callback order. No optional or no-op provider. */
typedef struct {
    void *context;
    int (*prepare)(void *context,const unsigned char *target,uint32_t old_self,uint32_t new_self,
                   const CupActiveChange *changes,uint32_t count);
    int (*commit)(void *context,const unsigned char *target,uint32_t new_self,
                  const CupActiveChange *changes,uint32_t count);
} CupGameObjectActivationServices;

int cup_u_bind_gameobject_activation(const CupGameObjectActivationServices *services);
int cup_u_set_gameobject_active_scoped(const unsigned char *object,uint32_t active_self);
#endif

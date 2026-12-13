#ifndef CUPHEAD_BOOT_MANAGER_INSTANCES_H
#define CUPHEAD_BOOT_MANAGER_INSTANCES_H

/* Generated only after matching the original managed edition and Mono base.
 * Same callback ABI as CupBootFullInit.{online_get,plm_get}. */
int cup_aot_online_manager_get(void *context,unsigned char **result);
int cup_aot_plm_manager_get(void *context,unsigned char **result);

#endif

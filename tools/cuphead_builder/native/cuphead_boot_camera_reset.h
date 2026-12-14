#ifndef CUPHEAD_BOOT_CAMERA_RESET_H
#define CUPHEAD_BOOT_CAMERA_RESET_H
#include <stdint.h>

/* Narrow real provider for the original boot-camera reset. The caller
   supplies the current transform of its authentic cloned camera. Nonidentity
   local rotation and unknown transforms still require a Unity Euler provider. */
int cup_boot_camera_reset_original(void *unused,unsigned char *transform);
#endif

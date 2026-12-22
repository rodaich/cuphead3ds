#ifndef CUPHEAD_DEVICE_TITLE_MUSIC_3DS_H
#define CUPHEAD_DEVICE_TITLE_MUSIC_3DS_H

#include "cuphead_original_device_boot.h"
#include "cuphead_title_music_preload.h"

/* Attach the queue lazily, after the original closed MusicLoader Awake and
 * the device's authored preload name publication. Store it at a stable
 * address. The engine still owns the loader, Coroutine identities and file
 * workspaces; this callback may not start or advance a coroutine. */
typedef int (*CupDeviceTitleMusicActivate)(void *,const CupTitlePreloadNames *,
    CupTitleAudioSdQueue **);

typedef struct CupDeviceTitleMusic3ds {
    const struct CupDeviceTitleMusic3ds *owner;
    const CupOriginalDeviceBoot *boot;
    CupOriginalDeviceBootServices *services;
    CupStartPreload upstream;
    int (*upstream_ready)(void *,uint32_t,const CupTitlePreloadCatalog *);
    CupFirstStartAwaitPoll upstream_await;
    void *upstream_await_context,*context;
    CupDeviceTitleMusicActivate activate;
    CupTitleMusicPreloadEngine engine;
    CupTitleMusicPreload preload;
    uint32_t generation;
    uint8_t busy;
} CupDeviceTitleMusic3ds;

/* Install before boot open. Only original typed MusicLoader LoadAsset and
 * its exact yielded handles enter this domain; other loaders and waits keep
 * their original providers. Leave engine.current_loader null: the mount
 * reads the closed original Awake-published Instance, not an injected
 * singleton. Pump the SD queue before polling a music child.
 * The provider keeps the queue/workspaces until unmounted after frame drain. */
int cup_device_title_music_3ds_mount(CupDeviceTitleMusic3ds *,const CupOriginalDeviceBoot *,
    CupOriginalDeviceBootServices *,uint32_t,CupDeviceTitleMusicActivate,void *,
    const CupTitleMusicPreloadEngine *);
int cup_device_title_music_3ds_unmount(CupDeviceTitleMusic3ds *);

#endif

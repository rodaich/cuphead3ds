#include "cuphead_original_startup_provider_3ds.h"
#include <assert.h>
#include <string.h>

static uint32_t epoch=1;
static unsigned prepares,opens,ticks,loads,releases,mode,music_retire;
static CupOriginalDeviceBootServices *prepared_table;

static int music_frame(void *opaque,uint32_t generation,uint32_t scene_epoch,uint32_t frame)
{
    (void)opaque;(void)generation;(void)scene_epoch;(void)frame;
    return 0; /* device frame loop tested separately */
}

static int music_release(void *opaque)
{
    assert(opaque==&music_retire && !releases && !cup_original_startup_close());
    return ++music_retire==2;
}
uint32_t cup_rt_generation(void) { return epoch; }

int cup_original_startup_provider_prepare(CupOriginalDeviceBoot *boot,CupOriginalDeviceBootServices *services)
{
    assert(boot && services && !boot->owner && !cup_original_startup_open());
    prepares++;
    prepared_table=services;
    if (mode>=8) services->title_audio=(CupDeviceTitleAudio){&music_retire,music_frame,music_release};
    if (mode!=2) ++epoch;
    assert(!cup_original_startup_close());
    return mode!=1 && mode!=7 && mode!=9;
}
int cup_original_startup_provider_release(CupOriginalDeviceBoot *boot,CupOriginalDeviceBootServices *services)
{
    assert(boot && services);
    assert(!cup_original_startup_open() && !cup_original_loader_step());
    assert(!cup_original_startup_close());
    ++releases;
    if (mode==8) assert(music_retire==2);
    if (mode>=9) assert(!music_retire);
    return (mode!=6 && mode!=7 && mode!=8) || releases==2;
}
int cup_original_device_boot_open(CupOriginalDeviceBoot *boot,const CupOriginalDeviceBootServices *services)
{
    assert(boot && services && !boot->owner);
    opens++;
    boot->title_audio=services->title_audio;
    if (mode==3 || mode==10) return 0;
    boot->owner=boot;
    boot->generation=epoch;
    boot->session.phase=CUP_ORIGINAL_BOOT_OPENING;
    return 1;
}
int cup_original_device_boot_tick(CupOriginalDeviceBoot *boot,const Cup3dsHidSample *input)
{
    assert(boot->owner==boot && input->generation==epoch && input->frame==boot->session.frame+1);
    assert(input->held==33 && input->down==32 && input->up==4 && input->circle_x==-13);
    assert(input->system_tick==UINT64_C(0x100000015) && input->elapsed_ticks==55);
    assert(!cup_original_loader_step() && cup_original_startup_tick(input)==CUP_STARTUP_FRAME_ERROR);
    assert(loads==ticks);
    ++ticks;
    boot->session.frame=input->frame;
    if (mode==4) ++epoch;
    return 1;
}
int cup_original_device_boot_load(CupOriginalDeviceBoot *boot)
{
    assert(boot->session.frame==ticks && ticks==loads+1);
    assert(!cup_original_loader_step());
    ++loads;
    if (mode==5) return 0;
    boot->session.phase=CUP_ORIGINAL_BOOT_TITLE;
    return 1;
}
int main(int argc,char **argv)
{
    assert(argc==2 && strlen(argv[1])==1);
    mode=argv[1][0]=='a'?10u:(unsigned)(argv[1][0]-'0');
    assert(!cup_original_loader_step());
    assert(cup_original_startup_close());
    if ((mode>=1 && mode<=3) || mode==7 || mode>=9) {
        assert(!cup_original_startup_open());
        assert(prepares==1 && opens==(mode==3 || mode==10) && releases==1);
    } else {
        assert(cup_original_startup_open() && prepares==1 && opens==1);
        assert(!cup_original_startup_open() && !cup_original_loader_step());
        Cup3dsHidSample sample={epoch,2,33,32,4,-13,1,UINT64_C(0x100000015),55};
        assert(cup_original_startup_tick(&sample)==CUP_STARTUP_FRAME_ERROR && !ticks);
        sample.frame=1;
        --sample.generation;
        assert(cup_original_startup_tick(&sample)==CUP_STARTUP_FRAME_ERROR && !ticks);
        ++sample.generation;
        assert(cup_original_startup_tick(&sample)==(mode==4?CUP_STARTUP_FRAME_ERROR:CUP_STARTUP_FRAME_CONTINUE));
        sample.frame=2;
        assert(cup_original_startup_tick(&sample)==CUP_STARTUP_FRAME_ERROR && ticks==1);
        assert(cup_original_loader_step()==(mode==0 || mode==6 || mode==8));
        assert(!cup_original_loader_step() && loads==(mode!=4));
        if (!mode) {
            assert(cup_original_startup_tick(&sample)==CUP_STARTUP_FRAME_CONTINUE);
            assert(cup_original_loader_step()==1 && loads==2);
        }
    }
    if (mode==6) {
        assert(!cup_original_startup_close() && releases==1);
        assert(!cup_original_startup_open() && !cup_original_loader_step());
    }
    if (mode==8) {
        /* Shutdown must retire the admitted boot owner, not a subsequently
           cleared provider table, and retry retire before provider detach. */
        prepared_table->title_audio=(CupDeviceTitleAudio){0};
        assert(!cup_original_startup_close() && music_retire==1 && !releases);
        assert(!cup_original_startup_open() && !cup_original_loader_step());
        assert(!cup_original_startup_close() && music_retire==2 && releases==1);
    }
    assert(cup_original_startup_close());
    assert(cup_original_startup_close());
    assert(releases==((mode==6 || mode==7 || mode==8)?2u:1u));
    assert(!cup_original_startup_open() && !cup_original_loader_step());
    return 0;
}

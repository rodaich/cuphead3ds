#include <3ds.h>
#include "pcm_fixture.h"
#include "cuphead_object_arena.h"
#include <stdio.h>

static _Alignas(8) unsigned char arena[512];
static _Alignas(8) unsigned char replacement_arena[512];
static _Alignas(8) unsigned char scratch[FIXTURE_FRAMES*4];

static int check_retirement(CupStagePcmFile *stream,unsigned *wait_frames)
{
    const char *path="sdmc:/pcm-stream-fixture.pcm";
    if (cup_stage_pcm_file_open(stream,cup_rt_generation(),path,&catalog,0,0,
            scratch,sizeof scratch)!=CUP_NDSP_PCM16_OK ||
        cup_stage_pcm_file_pump(stream)!=CUP_NDSP_PCM16_OK ||
        cup_stage_pcm_file_pump(stream)!=CUP_NDSP_PCM16_OK ||
        !cup_rt_bind_arena(replacement_arena,sizeof replacement_arena) ||
        cup_stage_pcm_file_pump(stream)!=CUP_NDSP_PCM16_INVALID)
        return 0;
    u64 start=osGetTime();
    while (aptMainLoop() && osGetTime()-start<5000) {
        int result=cup_stage_pcm_file_close(stream);
        if (result==CUP_NDSP_PCM16_OK) {
            if (!*wait_frames || cup_stage_pcm_file_open(stream,cup_rt_generation(),
                    path,&catalog,0,0,scratch,sizeof scratch)!=CUP_NDSP_PCM16_OK)
                return 0;
            return cup_stage_pcm_file_close(stream)==CUP_NDSP_PCM16_OK;
        }
        if (result!=CUP_NDSP_PCM16_BUSY) return 0;
        ++*wait_frames;
        gspWaitForVBlank();
    }
    return 0;
}

int main(void)
{
    gfxInitDefault();
    consoleInit(GFX_TOP,NULL);
    CupStagePcmFile stream={0};
    unsigned submitted=0,busy=0,close_busy=0,ticks=0,retire_wait=0;
    int result=CUP_NDSP_PCM16_INVALID,ok=0;
    u64 start=osGetTime();
    if (cup_rt_bind_arena(arena,sizeof arena))
        result=cup_stage_pcm_file_open(&stream,cup_rt_generation(),
            "sdmc:/pcm-stream-fixture.pcm",&catalog,0,0,scratch,sizeof scratch);
    if (result==CUP_NDSP_PCM16_OK) {
        int eof=0;
        while (aptMainLoop() && osGetTime()-start<15000) {
            if (!eof) {
                for (int i=0;i<3;++i) {
                    result=cup_stage_pcm_file_pump(&stream);
                    if (result==CUP_NDSP_PCM16_OK) {
                        ++submitted;
                        continue;
                    }
                    if (result==CUP_STAGE_PCM_EOF) eof=1;
                    else if (result==CUP_NDSP_PCM16_BUSY) ++busy;
                    break;
                }
                if (result!=CUP_NDSP_PCM16_OK && result!=CUP_NDSP_PCM16_BUSY &&
                    result!=CUP_STAGE_PCM_EOF) break;
            }
            if (eof) {
                result=cup_stage_pcm_file_close(&stream);
                if (result==CUP_NDSP_PCM16_OK) {
                    ok=submitted==FIXTURE_BLOCKS && busy && close_busy;
                    break;
                }
                if (result!=CUP_NDSP_PCM16_BUSY) break;
                ++close_busy;
            }
            /* Exercise audio servicing at the real display cadence. The
             * render loop gets control back even when both slots are busy. */
            ++ticks;
            gspWaitForVBlank();
        }
    }
    u64 elapsed=osGetTime()-start;
    const int retired=ok && check_retirement(&stream,&retire_wait);
    ok=ok && retired;
    FILE *report=fopen("sdmc:/pcm-stream-report.txt","w");
    if (report) {
        fprintf(report,"%s submitted_blocks=%u submitted_frames=%u full_queue=%u draining=%u elapsed_ms=%llu result=%d\n",
            ok?"PCM_STREAM_DEVICE_PASS":"PCM_STREAM_DEVICE_FAIL",submitted,submitted*FIXTURE_FRAMES,
            busy,close_busy,(unsigned long long)elapsed,result);
        fprintf(report,"PCM_STREAM_RETIRE_%s wait_frames=%u playback_vblanks=%u\n",
            retired?"PASS":"FAIL",retire_wait,ticks);
        fclose(report);
    }
    printf("PCM streaming: %s\nBlocks: %u\n",ok?"PASS":"FAIL",submitted);
    /* The runner reads the report before terminating this dedicated probe.
     * Do not let the arena or scratch lifetime end while a DSP borrower lives. */
    while (aptMainLoop()) {
        gspWaitForVBlank();
        gfxSwapBuffers();
    }
    gfxExit();
    return ok?0:1;
}

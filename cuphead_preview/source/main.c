// Minimal native Citro2D renderer smoke test for Cuphead player sprites.
#include <3ds.h>
#include <citro2d.h>
#include <stdio.h>

#define FRAME_COUNT 5
#define SPRITE_DIR "sdmc:/3ds/Cuphead3DS/"
static const char* const kFrames[FRAME_COUNT] = {
    "cuphead_idle_0001.t3x", "cuphead_idle_0002.t3x",
    "cuphead_idle_0003.t3x", "cuphead_idle_0004.t3x",
    "cuphead_idle_0005.t3x"
};

int main(void)
{
    osSetSpeedupEnable(true);
    gfxInitDefault();
    C3D_Init(C3D_DEFAULT_CMDBUF_SIZE);
    C2D_Init(C2D_DEFAULT_MAX_OBJECTS);
    C2D_Prepare();
    consoleInit(GFX_BOTTOM, NULL);

    C3D_RenderTarget* top = C2D_CreateScreenTarget(GFX_TOP, GFX_LEFT);
    C2D_SpriteSheet sheets[FRAME_COUNT] = {0};
    C2D_Image images[FRAME_COUNT];
    int loaded[FRAME_COUNT] = {0};
    int loadedCount = 0;

    printf("CUPHEAD 3DS - NATIVE RENDER TEST\n\n");
    printf("Loading idle frames from:\n%s\n\n", SPRITE_DIR);
    for (int i = 0; i < FRAME_COUNT; ++i) {
        char path[128];
        snprintf(path, sizeof(path), "%s%s", SPRITE_DIR, kFrames[i]);
        sheets[i] = C2D_SpriteSheetLoad(path);
        if (sheets[i]) {
            images[i] = C2D_SpriteSheetGetImage(sheets[i], 0);
            loaded[i] = 1;
            ++loadedCount;
            printf("OK  %s\n", kFrames[i]);
        } else {
            printf("MISS %s\n", kFrames[i]);
        }
    }
    printf("\nLoaded %d/%d frames\n", loadedCount, FRAME_COUNT);
    printf("START: exit\n");
    if (!loadedCount)
        printf("\nCopy generated .t3x files to\nsdmc:/3ds/Cuphead3DS/\n");

    int frame = 0;
    int visible[FRAME_COUNT];
    int visibleCount = 0;
    for (int i = 0; i < FRAME_COUNT; ++i)
        if (loaded[i]) visible[visibleCount++] = i;

    u64 last = osGetTime();
    while (aptMainLoop()) {
        hidScanInput();
        if (hidKeysDown() & KEY_START) break;
        u64 now = osGetTime();
        if (visibleCount > 1 && now - last >= 140) {
            frame = (frame + 1) % visibleCount;
            last = now;
        }
        C3D_FrameBegin(C3D_FRAME_SYNCDRAW);
        C2D_TargetClear(top, C2D_Color32(34, 38, 48, 255));
        C2D_SceneBegin(top);
        if (visibleCount) {
            C2D_Image image = images[visible[frame]];
            float width = 0.0f, height = 0.0f;
            C2D_ImageSize(image, &width, &height);
            float scale = 1.0f;
            if (width > 360.0f || height > 210.0f) {
                float sx = 360.0f / width, sy = 210.0f / height;
                scale = sx < sy ? sx : sy;
            }
            float x = (400.0f - width * scale) * 0.5f;
            float y = (240.0f - height * scale) * 0.5f;
            C2D_DrawImageAt(image, x, y, 0.5f, NULL, scale, scale);
        } else {
            C2D_DrawRectSolid(24, 24, 0.5f, 352, 192, C2D_Color32(80, 28, 28, 255));
        }
        C3D_FrameEnd(0);
        gspWaitForVBlank();
    }
    for (int i = 0; i < FRAME_COUNT; ++i)
        if (sheets[i]) C2D_SpriteSheetFree(sheets[i]);
    C2D_Fini();
    C3D_Fini();
    gfxExit();
    return loadedCount ? 0 : 1;
}

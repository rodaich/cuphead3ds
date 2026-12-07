#include <3ds.h>
#include <citro2d.h>
#include <stdio.h>

int main(void)
{
    gfxInitDefault();
    romfsInit();

    if (!C3D_Init(C3D_DEFAULT_CMDBUF_SIZE))
        svcBreak(USERBREAK_PANIC);
    if (!C2D_Init(C2D_DEFAULT_MAX_OBJECTS))
        svcBreak(USERBREAK_PANIC);
    C2D_Prepare();

    C2D_SpriteSheet sheet = C2D_SpriteSheetLoad("romfs:/gfx/cuphead.t3x");
    if (!sheet)
    {
        consoleInit(GFX_BOTTOM, NULL);
        printf("Cuphead sprite sheet not found.\n");
        printf("Run build_cuphead_smoke.ps1 first.\n");
        while (aptMainLoop())
        {
            hidScanInput();
            if (hidKeysDown() & KEY_START) break;
            gfxFlushBuffers();
            gfxSwapBuffers();
            gspWaitForVBlank();
        }
        C2D_Fini();
        C3D_Fini();
        romfsExit();
        gfxExit();
        return 1;
    }

    size_t count = C2D_SpriteSheetCount(sheet);
    size_t frame = 0;
    u64 lastFrame = osGetTime();
    C2D_Sprite sprite;
    C2D_SpriteFromSheet(&sprite, sheet, 0);
    C2D_SpriteSetCenter(&sprite, 0.5f, 0.5f);
    C2D_SpriteSetPos(&sprite, 200.0f, 120.0f);

    C3D_RenderTarget *top = C2D_CreateScreenTarget(GFX_TOP, GFX_LEFT);
    consoleInit(GFX_BOTTOM, NULL);
    printf("Cuphead3DS native sprite smoke test\n");
    printf("Frames in atlas: %lu\n", (unsigned long)count);
    printf("A: next frame | B: previous | START: exit\n");

    while (aptMainLoop())
    {
        hidScanInput();
        u32 down = hidKeysDown();
        if (down & KEY_START) break;
        if (count > 0 && (down & KEY_A)) frame = (frame + 1) % count;
        if (count > 0 && (down & KEY_B)) frame = (frame + count - 1) % count;

        if (count > 0 && osGetTime() - lastFrame >= 110)
        {
            frame = (frame + 1) % count;
            lastFrame = osGetTime();
        }

        if (count > 0)
            C2D_SpriteFromSheet(&sprite, sheet, frame);

        C3D_FrameBegin(C3D_FRAME_SYNCDRAW);
        C2D_TargetClear(top, C2D_Color32(28, 30, 36, 255));
        C2D_SceneBegin(top);
        if (count > 0)
            C2D_DrawSprite(&sprite);
        C3D_FrameEnd(0);
    }

    C2D_SpriteSheetFree(sheet);
    C2D_Fini();
    C3D_Fini();
    romfsExit();
    gfxExit();
    return 0;
}

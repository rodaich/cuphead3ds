// Native Cuphead movement/animation prototype for Nintendo 3DS.
// Uses only sprites exported from the user's local Cuphead installation.
#include <3ds.h>
#include <citro2d.h>
#include <stdio.h>
#include <string.h>

#define ANIM_COUNT 4
#define MAX_FRAMES 16
#define MAX_BULLETS 8
#define SPRITE_DIR "sdmc:/3ds/Cuphead3DS/"
enum { ANIM_IDLE, ANIM_RUN, ANIM_JUMP, ANIM_SHOOT };
typedef struct { C2D_SpriteSheet sheet; C2D_Image image; } SpriteFrame;
typedef struct { float x, y, vx, life; bool active; } Bullet;
static Bullet gBullets[MAX_BULLETS];
static SpriteFrame gFrames[ANIM_COUNT][MAX_FRAMES];
static int gFrameCount[ANIM_COUNT];

static int animationFromName(const char* name)
{
    if (!strcmp(name, "idle")) return ANIM_IDLE;
    if (!strcmp(name, "run")) return ANIM_RUN;
    if (!strcmp(name, "jump")) return ANIM_JUMP;
    if (!strcmp(name, "shoot")) return ANIM_SHOOT;
    return -1;
}

static int loadAnimations(void)
{
    FILE* f = fopen(SPRITE_DIR "cuphead-preview-animations.txt", "r");
    if (!f) return 0;
    char line[160], group[16], filename[112];
    int loaded = 0;
    while (fgets(line, sizeof(line), f)) {
        if (sscanf(line, "%15[^|]|%111s", group, filename) != 2) continue;
        int anim = animationFromName(group);
        if (anim < 0 || gFrameCount[anim] >= MAX_FRAMES) continue;
        char path[192];
        snprintf(path, sizeof(path), "%s%s", SPRITE_DIR, filename);
        C2D_SpriteSheet sheet = C2D_SpriteSheetLoad(path);
        if (!sheet) continue;
        int slot = gFrameCount[anim]++;
        gFrames[anim][slot].sheet = sheet;
        gFrames[anim][slot].image = C2D_SpriteSheetGetImage(sheet, 0);
        ++loaded;
    }
    fclose(f);
    return loaded;
}

static int chooseAnimation(bool grounded, bool moving, bool shooting)
{
    if (!grounded && gFrameCount[ANIM_JUMP]) return ANIM_JUMP;
    if (shooting && gFrameCount[ANIM_SHOOT]) return ANIM_SHOOT;
    if (moving && gFrameCount[ANIM_RUN]) return ANIM_RUN;
    return gFrameCount[ANIM_IDLE] ? ANIM_IDLE :
           gFrameCount[ANIM_RUN] ? ANIM_RUN :
           gFrameCount[ANIM_JUMP] ? ANIM_JUMP : ANIM_SHOOT;
}

int main(void)
{
    osSetSpeedupEnable(true);
    gfxInitDefault();
    C3D_Init(C3D_DEFAULT_CMDBUF_SIZE);
    C2D_Init(C2D_DEFAULT_MAX_OBJECTS);
    C2D_Prepare();
    consoleInit(GFX_BOTTOM, NULL);
    C3D_RenderTarget* top = C2D_CreateScreenTarget(GFX_TOP, GFX_LEFT);

    printf("CUPHEAD 3DS - NATIVE GAMEPLAY PROBE\n\n");
    printf("Loading exported animation frames...\n");
    int loaded = loadAnimations();
    printf("Idle %d | Run %d | Jump %d | Shoot %d\n\n",
           gFrameCount[ANIM_IDLE], gFrameCount[ANIM_RUN],
           gFrameCount[ANIM_JUMP], gFrameCount[ANIM_SHOOT]);
    printf("D-Pad: move   A: jump\n");
    printf("B: shoot      X: dash\n");
    printf("START: exit\n\n");
    if (!loaded)
        printf("No sprites loaded. Run cuphead build and copy its sdcard folder.");

    float x = 200.0f, y = 176.0f, velocityY = 0.0f;
    float dashTimer = 0.0f, shotCooldown = 0.0f;
    int facing = 1, animation = ANIM_IDLE, frame = 0;
    float animationClock = 0.0f;
    bool grounded = true;
    u64 last = osGetTime();

    while (aptMainLoop()) {
        hidScanInput();
        u32 down = hidKeysDown(), held = hidKeysHeld();
        if (down & KEY_START) break;

        u64 now = osGetTime();
        float dt = (float)(now - last) / 1000.0f;
        last = now;
        if (dt > 0.05f) dt = 0.05f;

        bool left = (held & KEY_DLEFT) != 0;
        bool right = (held & KEY_DRIGHT) != 0;
        bool moving = left || right;
        bool shooting = (held & KEY_B) != 0;
        if (shotCooldown > 0.0f) shotCooldown -= dt;
        if (shooting && shotCooldown <= 0.0f) {
            for (int i = 0; i < MAX_BULLETS; ++i) {
                if (!gBullets[i].active) {
                    gBullets[i] = (Bullet){ x + (float)facing * 22.0f, y - 8.0f, (float)facing * 520.0f, 0.85f, true };
                    shotCooldown = 0.18f;
                    break;
                }
            }
        }
        for (int i = 0; i < MAX_BULLETS; ++i) {
            Bullet* bullet = &gBullets[i];
            if (!bullet->active) continue;
            bullet->x += bullet->vx * dt;
            bullet->life -= dt;
            if (bullet->life <= 0.0f || bullet->x < -12.0f || bullet->x > 412.0f) bullet->active = false;
        }
        if (left) facing = -1;
        if (right) facing = 1;

        if ((down & KEY_A) && grounded) {
            velocityY = -390.0f;
            grounded = false;
        }
        if (down & KEY_X) dashTimer = 0.16f;
        if (dashTimer > 0.0f) {
            x += (float)facing * 520.0f * dt;
            dashTimer -= dt;
        } else {
            if (left) x -= 170.0f * dt;
            if (right) x += 170.0f * dt;
        }
        velocityY += 980.0f * dt;
        y += velocityY * dt;
        if (y >= 176.0f) {
            y = 176.0f;
            velocityY = 0.0f;
            grounded = true;
        }
        if (x < 28.0f) x = 28.0f;
        if (x > 372.0f) x = 372.0f;

        int nextAnimation = chooseAnimation(grounded, moving || dashTimer > 0.0f, shooting);
        if (nextAnimation != animation) {
            animation = nextAnimation;
            frame = 0;
            animationClock = 0.0f;
        }
        if (gFrameCount[animation] > 1) {
            animationClock += dt;
            float frameDuration = animation == ANIM_IDLE ? 0.16f : 0.09f;
            while (animationClock >= frameDuration) {
                animationClock -= frameDuration;
                frame = (frame + 1) % gFrameCount[animation];
            }
        } else {
            frame = 0;
        }

        C3D_FrameBegin(C3D_FRAME_SYNCDRAW);
        C2D_TargetClear(top, C2D_Color32(38, 43, 54, 255));
        C2D_SceneBegin(top);
        C2D_DrawRectSolid(0.0f, 194.0f, 0.8f, 400.0f, 2.0f, C2D_Color32(224, 196, 142, 255));
        if (gFrameCount[animation]) {
            C2D_Image image = gFrames[animation][frame].image;
            float width = (float)image.subtex->width;
            float height = (float)image.subtex->height;
            float scale = 1.25f;
            if (height * scale > 150.0f) scale = 150.0f / height;
            if (width * scale > 120.0f) scale = 120.0f / width;
            float drawX = x - width * scale * 0.5f;
            float drawY = y - height * scale * 0.5f;
            C2D_DrawImageAt(image, drawX, drawY, 0.5f, NULL, scale * (float)facing, scale);
        }
        C3D_FrameEnd(0);
    }

    for (int a = 0; a < ANIM_COUNT; ++a)
        for (int i = 0; i < gFrameCount[a]; ++i)
            if (gFrames[a][i].sheet) C2D_SpriteSheetFree(gFrames[a][i].sheet);
    C2D_Fini();
    C3D_Fini();
    gfxExit();
    return loaded ? 0 : 1;
}

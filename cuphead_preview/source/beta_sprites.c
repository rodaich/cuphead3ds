#include "beta_sprites.h"
#include <stdio.h>
#include <string.h>

#define BETA_SCREEN_W 400.0f
#define BETA_GROUND_Y 202.0f

static const char* const keys[BETA_SPR_COUNT] = {
    "stage_bg", "ground", "stage_decor_0", "stage_decor_1", "stage_cloud_0", "stage_cloud_1", "shot", "enemy_0", "enemy_1", "hp_full", "hp_empty", "menu_bg", "menu_logo"
};

static int key_index(const char* key) {
    for (int i = 0; i < BETA_SPR_COUNT; ++i)
        if (strcmp(key, keys[i]) == 0) return i;
    return -1;
}

bool beta_sprites_init(BetaSprites* sprites, const char* directory) {
    if (!sprites || !directory || !directory[0]) return false;
    memset(sprites, 0, sizeof(*sprites));
    char map_path[256];
    int n = snprintf(map_path, sizeof(map_path), "%s%sbeta-sprite-map.txt",
                     directory, directory[strlen(directory)-1] == '/' ? "" : "/");
    if (n < 0 || (size_t)n >= sizeof(map_path)) return false;

    FILE* file = fopen(map_path, "r");
    if (!file) {
        sprites->initialized = true;
        return true; /* graceful geometry fallback */
    }

    char line[192], key[32], filename[128];
    while (fgets(line, sizeof(line), file)) {
        if (sscanf(line, "%31[^|]|%127s", key, filename) != 2) continue;
        int id = key_index(key);
        if (id < 0 || sprites->available[id]) continue;
        char path[384];
        n = snprintf(path, sizeof(path), "%s%s%s", directory,
                     directory[strlen(directory)-1] == '/' ? "" : "/", filename);
        if (n < 0 || (size_t)n >= sizeof(path)) continue;
        C2D_SpriteSheet sheet = C2D_SpriteSheetLoad(path);
        if (!sheet || C2D_SpriteSheetCount(sheet) < 1) {
            if (sheet) C2D_SpriteSheetFree(sheet);
            continue;
        }
        sprites->sheets[id] = sheet;
        sprites->images[id] = C2D_SpriteSheetGetImage(sheet, 0);
        sprites->available[id] = true;
    }
    fclose(file);
    sprites->initialized = true;
    return true;
}

void beta_sprites_exit(BetaSprites* sprites) {
    if (!sprites) return;
    for (int i = 0; i < BETA_SPR_COUNT; ++i) {
        if (sprites->sheets[i]) C2D_SpriteSheetFree(sprites->sheets[i]);
        sprites->sheets[i] = NULL;
        sprites->available[i] = false;
    }
    sprites->initialized = false;
}

static void draw_scaled(const BetaSprites* s, int id, float x, float y,
                         float target_width, float depth) {
    if (!s->available[id]) return;
    C2D_Image image = s->images[id];
    float width = (float)image.subtex->width;
    if (width < 1.0f) return;
    float scale = target_width / width;
    C2D_DrawImageAt(image, x, y, depth, NULL, scale, scale);
}

void beta_sprites_draw_stage(const BetaSprites* s) {
    if (!s || !s->initialized) return;
    if (s->available[BETA_SPR_STAGE_BG]) {
        C2D_Image image = s->images[BETA_SPR_STAGE_BG];
        float width = (float)image.subtex->width;
        float height = (float)image.subtex->height;
        float scale = 400.0f / width;
        if (height * scale < 240.0f) scale = 240.0f / height;
        C2D_DrawImageAt(image, (400.0f - width * scale) * 0.5f,
                        (240.0f - height * scale) * 0.5f, 0.30f, NULL, scale, scale);
    }
    draw_scaled(s, BETA_SPR_STAGE_CLOUD_0, 34.0f, 22.0f, 118.0f, 0.34f);
    draw_scaled(s, BETA_SPR_STAGE_CLOUD_1, 270.0f, 48.0f, 94.0f, 0.35f);
    draw_scaled(s, BETA_SPR_STAGE_DECOR_0, -4.0f, 139.0f, 188.0f, 0.40f);
    draw_scaled(s, BETA_SPR_STAGE_DECOR_1, 183.0f, 117.0f, 220.0f, 0.42f);
    if (s->available[BETA_SPR_GROUND]) {
        draw_scaled(s, BETA_SPR_GROUND, 0.0f, 172.0f, 400.0f, 0.52f);
    }
}

void beta_sprites_draw_menu(const BetaSprites* s) {
    if (!s || !s->initialized) return;
    if (s->available[BETA_SPR_MENU_BG]) {
        C2D_Image image = s->images[BETA_SPR_MENU_BG];
        float width = (float)image.subtex->width;
        float height = (float)image.subtex->height;
        float scale = 400.0f / width;
        if (height * scale < 240.0f) scale = 240.0f / height;
        C2D_DrawImageAt(image, (400.0f - width * scale) * 0.5f,
                        (240.0f - height * scale) * 0.5f, 0.3f, NULL, scale, scale);
    } else {
        C2D_DrawRectSolid(0, 0, 0.2f, 400, 240, C2D_Color32(35, 49, 66, 255));
        C2D_DrawRectSolid(0, 150, 0.25f, 400, 90, C2D_Color32(63, 77, 58, 255));
        C2D_DrawRectSolid(0, 194, 0.3f, 400, 46, C2D_Color32(85, 61, 43, 255));
    }
    if (s->available[BETA_SPR_MENU_LOGO]) {
        C2D_Image image = s->images[BETA_SPR_MENU_LOGO];
        float w = (float)image.subtex->width;
        float h = (float)image.subtex->height;
        float scale = 260.0f / w;
        if (h * scale > 92.0f) scale = 92.0f / h;
        C2D_DrawImageAt(image, (400.0f - w * scale) * 0.5f, 24.0f, 0.65f,
                        NULL, scale, scale);
    }
}

void beta_sprites_draw_enemy(const BetaSprites* s, const EnemyState* e, int tick) {
    if (!s || !e || !e->active) return;
    int id = ((tick / 10) & 1) ? BETA_SPR_ENEMY_1 : BETA_SPR_ENEMY_0;
    if (!s->available[id]) id = s->available[BETA_SPR_ENEMY_0] ? BETA_SPR_ENEMY_0 : BETA_SPR_ENEMY_1;
    if (!s->available[id]) return;
    C2D_Sprite sprite;
    C2D_SpriteFromSheet(&sprite, s->sheets[id], 0);
    C2D_SpriteSetCenter(&sprite, 0.5f, 1.0f);
    C2D_SpriteSetPos(&sprite, e->x + e->w * 0.5f, e->y + e->h);
    float sx = e->w / (float)s->images[id].subtex->width;
    float sy = e->h / (float)s->images[id].subtex->height;
    if (e->vx > 0) sx = -sx;
    C2D_SpriteSetScale(&sprite, sx, sy);
    C2D_DrawSprite(&sprite);
}

void beta_sprites_draw_projectile(const BetaSprites* s, const Projectile* p) {
    if (!s || !p || !p->active || !s->available[BETA_SPR_SHOT]) return;
    C2D_Image image = s->images[BETA_SPR_SHOT];
    float sx = p->w / (float)image.subtex->width;
    float sy = p->h / (float)image.subtex->height;
    if (p->vx < 0) sx = -sx;
    C2D_DrawImageAt(image, p->vx < 0 ? p->x + p->w : p->x, p->y, 0.7f, NULL, sx, sy);
}

void beta_sprites_draw_player_hp(const BetaSprites* s, int hp, int max_hp) {
    if (!s || max_hp <= 0) return;
    for (int i = 0; i < max_hp; ++i) {
        int id = i < hp ? BETA_SPR_HP_FULL : BETA_SPR_HP_EMPTY;
        if (s->available[id])
            C2D_DrawImageAt(s->images[id], 12.0f + i * 18.0f, 10.0f, 0.75f, NULL,
                            14.0f / (float)s->images[id].subtex->width,
                            14.0f / (float)s->images[id].subtex->height);
    }
}

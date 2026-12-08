#include "beta_sprites.h"
#include <stdio.h>
#include <string.h>

#define BETA_SCREEN_W 400.0f
#define BETA_GROUND_Y 202.0f

static const char* const keys[BETA_SPR_COUNT] = {
    "stage_bg", "ground", "shot", "enemy_0", "enemy_1", "hp_full", "hp_empty"
};

static int key_index(const char* key) {
    for (int i = 0; i < BETA_SPR_COUNT; ++i)
        if (strcmp(key, keys[i]) == 0) return i;
    return -1;
}

bool beta_sprites_init(BetaSprites* sprites, const char* directory) {
    if (!sprites || !directory) return false;
    memset(sprites, 0, sizeof(*sprites));
    char map_path[256];
    int n = snprintf(map_path, sizeof(map_path), "%sbeta-sprite-map.txt",
                     directory[strlen(directory)-1] == '/' ? directory : directory);
    if (n < 0 || (size_t)n >= sizeof(map_path)) return false;
    /* Accept both directory strings with and without a trailing slash. */
    if (directory[strlen(directory)-1] != '/') {
        size_t len = strlen(map_path);
        if (len + 1 >= sizeof(map_path)) return false;
        memmove(map_path + strlen(directory) + 1,
                map_path + strlen(directory), len - strlen(directory) + 1);
        map_path[strlen(directory)] = '/';
    }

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

void beta_sprites_draw_stage(const BetaSprites* s) {
    if (!s || !s->initialized) return;
    if (s->available[BETA_SPR_STAGE_BG])
        C2D_DrawImageAt(s->images[BETA_SPR_STAGE_BG], 0, 0, 0.35f, NULL, 1, 1);
    if (s->available[BETA_SPR_GROUND]) {
        C2D_Image image = s->images[BETA_SPR_GROUND];
        float width = (float)image.subtex->width;
        if (width < 1.0f) return;
        for (float x = 0; x < BETA_SCREEN_W; x += width)
            C2D_DrawImageAt(image, x, BETA_GROUND_Y, 0.5f, NULL, 1, 1);
    }
}

void beta_sprites_draw_enemy(const BetaSprites* s, const EnemyState* e, int tick) {
    if (!s || !e || !e->active) return;
    int id = ((tick / 10) & 1) ? BETA_SPR_ENEMY_1 : BETA_SPR_ENEMY_0;
    if (!s->available[id]) id = s->available[BETA_SPR_ENEMY_0] ? BETA_SPR_ENEMY_0 : BETA_SPR_ENEMY_1;
    if (!s->available[id]) return;
    C2D_Image image = s->images[id];
    float sx = e->vx > 0 ? -1.0f : 1.0f;
    C2D_DrawImageAt(image, e->x + e->w * 0.5f - image.subtex->width * 0.5f,
                    e->y + e->h - image.subtex->height, 0.55f, NULL, sx, 1.0f);
}

void beta_sprites_draw_projectile(const BetaSprites* s, const Projectile* p) {
    if (!s || !p || !p->active || !s->available[BETA_SPR_SHOT]) return;
    C2D_DrawImageAt(s->images[BETA_SPR_SHOT], p->x, p->y, 0.7f, NULL,
                    p->vx < 0 ? -1.0f : 1.0f, 1.0f);
}

void beta_sprites_draw_player_hp(const BetaSprites* s, int hp, int max_hp) {
    if (!s || max_hp <= 0) return;
    for (int i = 0; i < max_hp; ++i) {
        int id = i < hp ? BETA_SPR_HP_FULL : BETA_SPR_HP_EMPTY;
        if (s->available[id])
            C2D_DrawImageAt(s->images[id], 12.0f + i * 18.0f, 10.0f, 0.75f, NULL, 1, 1);
    }
}

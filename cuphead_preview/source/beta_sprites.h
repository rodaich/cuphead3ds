#ifndef CUPHEAD_BETA_SPRITES_H
#define CUPHEAD_BETA_SPRITES_H

#include <stdbool.h>
#include <citro2d.h>
#include "beta_combat.h"

typedef enum {
    BETA_SPR_STAGE_BG,
    BETA_SPR_GROUND,
    BETA_SPR_STAGE_DECOR_0,
    BETA_SPR_STAGE_DECOR_1,
    BETA_SPR_STAGE_CLOUD_0,
    BETA_SPR_STAGE_CLOUD_1,
    BETA_SPR_SHOT,
    BETA_SPR_ENEMY_0,
    BETA_SPR_ENEMY_1,
    BETA_SPR_HP_FULL,
    BETA_SPR_HP_EMPTY,
    BETA_SPR_MENU_BG,
    BETA_SPR_MENU_LOGO,
    BETA_SPR_COUNT
} BetaSpriteId;

typedef struct {
    C2D_SpriteSheet sheets[BETA_SPR_COUNT];
    C2D_Image images[BETA_SPR_COUNT];
    bool available[BETA_SPR_COUNT];
    bool initialized;
} BetaSprites;

/* Optional resources are read from sdmc:/3ds/Cuphead3DS/beta-sprite-map.txt.
   Each line is KEY|filename.t3x. Missing entries intentionally use fallback art. */
bool beta_sprites_init(BetaSprites* sprites, const char* directory);
void beta_sprites_exit(BetaSprites* sprites);
void beta_sprites_draw_stage(const BetaSprites* sprites);
void beta_sprites_draw_menu(const BetaSprites* sprites);
void beta_sprites_draw_enemy(const BetaSprites* sprites, const EnemyState* enemy, int tick);
void beta_sprites_draw_projectile(const BetaSprites* sprites, const Projectile* projectile);
void beta_sprites_draw_player_hp(const BetaSprites* sprites, int hp, int max_hp);

#endif

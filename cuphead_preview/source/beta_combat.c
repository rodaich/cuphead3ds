#include "beta_combat.h"

void beta_reset_match(PlayerState* player, EnemyState* enemy, Projectile* shots, int max_shots) {
    *player = (PlayerState){.x=60.0f,.y=160.0f,.vx=0.0f,.vy=0.0f,
        .w=28.0f,.h=42.0f,.hp=3,.max_hp=3,.invuln_frames=0,.alive=true};
    *enemy = (EnemyState){.x=270.0f,.y=160.0f,.vx=-1.1f,.vy=0.0f,
        .w=38.0f,.h=42.0f,.patrol_min_x=180.0f,.patrol_max_x=340.0f,
        .hp=25,.max_hp=25,.contact_damage=1,.active=true};
    for (int i=0;i<max_shots;i++) shots[i].active=false;
}

void beta_step_combat(PlayerState* player, EnemyState* enemy, Projectile* shots, int max_shots) {
    if (!player->alive) return;
    if (player->invuln_frames>0) player->invuln_frames--;
    if (enemy->active) {
        enemy->x += enemy->vx;
        if (enemy->x <= enemy->patrol_min_x) {
            enemy->x=enemy->patrol_min_x; enemy->vx=-enemy->vx;
        } else if (enemy->x+enemy->w >= enemy->patrol_max_x) {
            enemy->x=enemy->patrol_max_x-enemy->w; enemy->vx=-enemy->vx;
        }
    }
    for (int i=0;i<max_shots;i++) {
        Projectile* shot=&shots[i];
        if (!shot->active) continue;
        shot->x += shot->vx;
        shot->y += shot->vy;
        if (shot->x < -32.0f || shot->x > 432.0f || shot->y < -32.0f || shot->y > 272.0f) {
            shot->active=false; continue;
        }
        if (enemy->active && aabb_overlap(proj_box(shot),enemy_box(enemy))) {
            shot->active=false; enemy->hp-=shot->damage;
            if (enemy->hp<=0) { enemy->hp=0; enemy->active=false; }
        }
    }
    if (enemy->active && player->invuln_frames==0 &&
        aabb_overlap(player_box(player),enemy_box(enemy))) {
        player->hp-=enemy->contact_damage;
        player->invuln_frames=60;
        if (player->hp<=0) { player->hp=0; player->alive=false; }
    }
}

#ifndef CUPHEAD_BETA_COMBAT_H
#define CUPHEAD_BETA_COMBAT_H
#include <stdbool.h>
#include <stdint.h>

typedef struct { float x, y, w, h; } AABB;
typedef struct {
    float x, y, vx, vy, w, h;
    int hp, max_hp, invuln_frames;
    bool alive;
} PlayerState;
typedef struct {
    float x, y, vx, vy, w, h;
    int damage;
    bool active;
} Projectile;
typedef struct {
    float x, y, vx, vy, w, h;
    float patrol_min_x, patrol_max_x;
    int hp, max_hp, contact_damage;
    bool active;
} EnemyState;

static inline bool aabb_overlap(AABB a, AABB b) {
    return a.x < b.x + b.w && a.x + a.w > b.x &&
           a.y < b.y + b.h && a.y + a.h > b.y;
}
static inline AABB player_box(const PlayerState* p) { return (AABB){p->x,p->y,p->w,p->h}; }
static inline AABB enemy_box(const EnemyState* e) { return (AABB){e->x,e->y,e->w,e->h}; }
static inline AABB proj_box(const Projectile* p) { return (AABB){p->x,p->y,p->w,p->h}; }

void beta_reset_match(PlayerState* player, EnemyState* enemy, Projectile* shots, int max_shots);
void beta_step_combat(PlayerState* player, EnemyState* enemy, Projectile* shots, int max_shots);
#endif

#include "../source/beta_combat.h"
#include <assert.h>

int main(void) {
    PlayerState player;
    EnemyState enemy;
    Projectile shots[8] = {0};

    beta_reset_match(&player, &enemy, shots, 8);
    assert(player.hp == 3 && player.alive);
    assert(enemy.hp == 25 && enemy.active);

    shots[0] = (Projectile){.x=enemy.x,.y=enemy.y,.w=10,.h=10,.damage=25,.active=true};
    beta_step_combat(&player, &enemy, shots, 8);
    assert(enemy.hp == 0 && !enemy.active && !shots[0].active);

    beta_reset_match(&player, &enemy, shots, 8);
    player.x = enemy.x;
    player.y = enemy.y;
    beta_step_combat(&player, &enemy, shots, 8);
    assert(player.hp == 2 && player.invuln_frames == 60);
    beta_step_combat(&player, &enemy, shots, 8);
    assert(player.hp == 2 && player.invuln_frames == 59);

    player.invuln_frames = 0;
    beta_step_combat(&player, &enemy, shots, 8);
    assert(player.hp == 1);
    player.invuln_frames = 0;
    beta_step_combat(&player, &enemy, shots, 8);
    assert(player.hp == 0 && !player.alive);

    beta_reset_match(&player, &enemy, shots, 8);
    assert(player.hp == 3 && player.alive && enemy.hp == 25 && enemy.active);
    return 0;
}

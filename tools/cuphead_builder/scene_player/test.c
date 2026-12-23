#include "player.c"
#include <assert.h>
static void tap(int k) { step(k, k); }
int main(int argc, char **argv) {
  if (argc == 2) {
    readsave();
    assert(progress[0] == 3 && progress[1] == 0 && progress[2] == 0);
    puts("reloaded both victories");
    return 0;
  }
  remove(SAVE ".a");
  remove(SAVE ".b");
  assert(load("romfs/scenes.bin"));
  assert(!revision);
  tap(KEY_A);
  tap(KEY_A);
  assert(mode == MAP);
  for (int i = 0; i < 2; i++) {
    if (level != i)
      tap(KEY_DOWN);
    tap(KEY_A);
    assert(mode == PLAY);
    tap(KEY_START);
    assert(mode == PAUSE);
    tap(KEY_A);
    for (int t = 0; t < 2500 && mode == PLAY; t++)
      step(0, 0);
    printf("no input %d mode %d hp %d\n", i, mode, hp);
    assert(mode == LOSS);
    tap(KEY_A);
    assert(hp == 3);
    for (int j = 0; j < 2; j++) {
      reset();
      if (i)
        rnd = 1002;
      int seen = 0;
      for (int t = 0; t < 2600 && mode == PLAY; t++) {
        int aimUp = abs(bx - px) < (level ? 27 : 54) && by < py - 30;
        int held = KEY_Y | (aimUp ? KEY_UP : 0);
        int down = 0;
        if (i == 0) {
          for (int k = 0; k < 16; k++)
            if (bad[k].kind && bad[k].x > px && bad[k].x - px < 40 + j % 60 &&
                bad[k].y > 134)
              down = KEY_B;
          if (phase == 1 && age < 12)
            held |= KEY_LEFT;
          if (phase == 1 && age == 12)
            held |= KEY_RIGHT;
          if (phase == 2 && t % (30 + j % 55) == 0)
            down = KEY_B;
        } else {
          int dx = bx - px;
          held = KEY_Y;
          if (face * dx < 0)
            held |= dx < 0 ? KEY_LEFT : KEY_RIGHT;
          if (abs(dx) < (phase ? 57 : 32) && by < py - 55)
            held |= KEY_UP;
          if (phase == 2) {
            if (smash == 18)
              down = KEY_B;
          } else {
            if (t % (30 + 1002 % 35) == (1002 / 35) % 30)
              down = KEY_B;
            if (abs(dx) < 35 + 1002 % 83 && by > 80 + 1002 % 75 && !rest &&
                face * dx > 0 && dir * dx < 0)
              down = KEY_X;
          }
        }
        if (!(seen & (1 << phase)) && age > 2 && !hurt) {
          render();
          char path[32];
          sprintf(path, "test%d%d.rgba", level, phase);
          FILE *f = fopen(path, "wb");
          assert(f);
          fwrite(screen, sizeof screen, 1, f);
          fclose(f);
          seen |= 1 << phase;
        }
        step(down, held);
      }
      if (mode == WIN) {
        printf("winner %d script %d hp %d t %d\n", i, j, hp, tick);
        assert(seen == 7);
        break;
      }
      if (j == 0)
        printf("attempt: phase %d hp %d boss %d t %d\n", phase, hp, boss, tick);
    }
    assert(mode == WIN);
    tap(KEY_B);
    assert(mode == MAP);
  }
  revision = progress[0] = 0;
  readsave();
  printf("save=%d\n", progress[0]);
  assert(progress[0] == 3);
}

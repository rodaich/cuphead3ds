#include "player.c"
#include <assert.h>
static void pairStep(unsigned down, unsigned held) {
  int before = mode;
  step(down, held);
  if (before == PLAY && mode == PLAY)
    step(0, held);
}

static void tap(int k) { pairStep(k, k); }
static unsigned trace = 2166136261u;
static void mixTrace(unsigned v) { trace = (trace ^ v) * 16777619u; }
static void verifyHud(void) {
  static Color baseline[400 * 240];
  for (level = 0; level < 2; level++) {
    reset();
    render();
    memcpy(baseline, screen, sizeof screen);
    boss = 1;
    render();
    assert(!memcmp(baseline, screen, sizeof screen));
    for (int i = 0; i < 5; i++) {
      hp = (int[]){0, 1, 1, 2, 3}[i];
      tick = i == 2 ? 3 : 0;
      int intended = hp;
      hp = 3;
      render();
      memcpy(baseline, screen, sizeof screen);
      hp = intended;
      render();
      // Only the lower-left badge may differ from the three-health frame.
      int changed = 0;
      for (int j = 0; j < 400 * 240; j++) {
        if (baseline[j] == screen[j])
          continue;
        assert(j % 400 < 44 && j / 400 >= 216);
        changed++;
      }
      assert(i == 4 ? changed == 0 : changed > 5);
      memcpy(screen, baseline, sizeof screen);
      memcpy(screen + 216 * 400, background[level + 1] + 216 * 400,
             24 * 400 * sizeof(Color));
      centered(128, i, 23, 226, 0, 0);
      Color expected[24][44];
      for (int y = 0; y < 24; y++)
        memcpy(expected[y], screen + (216 + y) * 400, sizeof expected[y]);
      render();
      for (int y = 0; y < 24; y++)
        assert(
            !memcmp(expected[y], screen + (216 + y) * 400, sizeof expected[y]));
    }
  }
  puts("PASS HUD: both fights, five badges, no boss HP overlay");
}
static int exercise(int argc) {
  if (argc == 2) {
    readsave();
    assert(progress[0] == 3 && progress[1] == 0 && progress[2] == 0);
    puts("reloaded both victories");
    return 0;
  }
  remove(SAVE ".a");
  remove(SAVE ".b");
#ifdef __3DS__
  assert(loadIsland("romfs:/front.bin"));
  assert(load("romfs:/scenes.bin"));
#else
  assert(loadIsland("romfs/front.bin"));
  assert(load("romfs/scenes.bin"));
#endif
  assert(!revision);
  tap(KEY_A);
  tap(KEY_A);
  assert(mode == MAP);
  for (int i = 0; i < 2; i++) {
    if (level != i) {
      tap(KEY_X);
      for (int t = 0; route >= 0 && t < 2000; t++) {
        step(0, 0);
        assert(allowed(mapX, mapY));
      }
    }
    assert(nearLevel == i && route < 0);
    tap(KEY_A);
    assert(card);
    tap(KEY_B);
    assert(!card && mode == MAP);
    tap(KEY_A);
    tap(KEY_A);
    assert(iris == 1);
    for (int k = 0; k < 103; k++)
      step(0, 0);
    assert(!iris && mode == PLAY && tick == 0);
    tap(KEY_START);
    assert(mode == PAUSE);
    tap(KEY_A);
    for (int t = 0; t < 2500 && mode == PLAY; t++)
      pairStep(0, 0);
    printf("no input %d mode %d hp %d\n", i, mode, hp);
    assert(mode == LOSS);
    tap(KEY_A);
    assert(hp == 3);
    for (int j = 0; j < (i ? 1 : 9); j++) {
      reset();
      if (i)
        rnd = 2109;
      if (i)
        j = 2109;
      int seen = 0;
      trace = 2166136261u;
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
            if (smash == 31)
              down = KEY_B;
          } else {
            if (t % (30 + j % 35) == (j / 35) % 30)
              down = KEY_B;
            if (abs(dx) < 35 + j % 83 && by > 80 + j % 75 && !rest &&
                face * dx > 0 && dir * dx < 0)
              down = KEY_X;
          }
        }
        if (!(seen & (1 << phase)) && age > 24 && !immune && !hurt) {
          render();
#ifndef __3DS__
          char path[32];
          sprintf(path, "test%d%d.rgba", level, phase);
          FILE *f = fopen(path, "wb");
          assert(f);
          fwrite(screen, sizeof screen, 1, f);
          fclose(f);
#endif
          seen |= 1 << phase;
        }
        pairStep(down, held);
        assert(!fault);
        mixTrace(bx);
        mixTrace(by);
        mixTrace(px);
        mixTrace(py);
        mixTrace(boss);
        mixTrace(hp);
        mixTrace(phase);
        mixTrace(activeAI);
      }
      if (mode == WIN) {
        printf("winner %d script %d hp %d t %d\n", i, j, hp, tick);
        assert(seen == 7);
        printf("trace %08x\n", trace);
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
  level = 0;
  reset();
  for (int t = 1; t <= 103; t++) {
    pairStep(0, 0);
    if (t < 13)
      assert(!visits[M_shoot] || !state[F_didShoot]);
    if (t == 13 || t == 43 || t == 73 || t == 103)
      assert(shootAge == spitTime[0] && state[F_didShoot] &&
             state[F_projectileParryFlag] == (t == 103));
  }
  reset();
  tap(KEY_B);
  assert(py < 198);
  pairStep(0, 0);
  add(bad, 16, px, py - 25, 0, 0, 2);
  tap(KEY_B);
  assert(parryFlash && velocity < 0 && hp == 3);
  for (int i = 0; i <= M_bounce; i++) {
    if (!visits[i])
      printf("unvisited %d\n", i);
    assert(visits[i]);
  }
  reset();
  int lastX = px, runFrames = 0, prev = -1;
  for (int i = 0; i < 40; i++) {
    step(0, KEY_RIGHT | (i >= 10 ? KEY_Y : 0) | (i >= 20 ? KEY_UP : 0));
    assert(px > lastX && pose == (i < 10 ? 102 : i < 20 ? 125 : 126));
    lastX = px;
    if (poseFrame() != prev)
      runFrames++;
    prev = poseFrame();
  }
  assert(runFrames == 16 && tick == 20);
  reset();
  step(0, 0);
  step(KEY_B, KEY_B);
  assert(py < 198 && pose == 103);
  for (int i = 0; i < 16; i++) {
    assert(poseFrame() == i / 2);
    step(0, KEY_B);
  }
  printf("40 moving frames, 16 run drawings, 8 jump drawings in 16 frames\n");
  verifyHud();
#ifndef __3DS__
  int used = 0;
  for (int i = 0; i < 34; i++)
    if (heard[i])
      used++;
    else
      printf("silent %d\n", i);
  printf("sound triggers %d/34\n", used);
#endif
  printf("PASS 22 methods and 6 stages\n");
  return 0;
}

#ifdef __3DS__
int main(void) {
  gfxInitDefault();
  consoleInit(GFX_BOTTOM, NULL);
  mkdir("sdmc:/3ds", 0777);
  if (R_FAILED(romfsInit()))
    return 2;
  FILE *log = freopen("sdmc:/3ds/scene-test.log", "w", stdout);
  if (!log)
    return 3;
  setvbuf(log, NULL, _IONBF, 0);
  int result = exercise(1);
  fclose(log);
  romfsExit();
  gfxExit();
  return result;
}
#else
int main(int argc, char **argv) {
  (void)argv;
  return exercise(argc);
}
#endif

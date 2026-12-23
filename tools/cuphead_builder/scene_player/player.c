// Unity 2017 scene data and imported encounter parameters. Native simulation.
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef __3DS__
#include <3ds.h>
#else
enum {
  KEY_A = 1,
  KEY_B = 2,
  KEY_Y = 4,
  KEY_LEFT = 8,
  KEY_RIGHT = 16,
  KEY_START = 32,
  KEY_SELECT = 64,
  KEY_UP = 128,
  KEY_DOWN = 256,
  KEY_X = 512
};
#endif
typedef uint32_t Color;
typedef struct {
  int group, order, x, y, w, h;
  Color *p;
} Frame;
static Frame *frames[123][100];
static int counts[123];
static Color background[4][400 * 240], screen[400 * 240];
static int mode, level, tick, clockTick, hp, boss, immune, hurt, px, py, vy, bx,
    by, dir, action, cool, face;
static bool running;
typedef struct {
  float x, y, vx, vy;
  int kind;
} Shot;
static Shot shots[24], bad[16];
static int clamp(int v, int a, int b) { return v < a ? a : v > b ? b : v; }
static void draw(int group, int index, int x, int y, int flip, int flash) {
  Frame *f = frames[group][index % counts[group]];
  x += flip ? -f->x - f->w : f->x;
  y += f->y;
  for (int j = clamp(-y, 0, f->h); j < f->h && j + y < 240; ++j) {
    for (int i = clamp(-x, 0, f->w); i < f->w && i + x < 400; ++i) {
      unsigned c = f->p[j * f->w + (flip ? f->w - i - 1 : i)], a = c >> 24;
      if (!a)
        continue;
      if (flash)
        c = 0xffffff;
      Color *d = screen + (y + j) * 400 + x + i;
      if (a == 255)
        *d = c;
      else {
        unsigned b = 256 - a;
        *d = ((((c & 0xff00ff) * a + (*d & 0xff00ff) * b) >> 8) & 0xff00ff) |
             ((((c & 0xff00) * a + (*d & 0xff00) * b) >> 8) & 0xff00);
      }
    }
  }
}
static bool load(const char *file) {
  FILE *f = fopen(file, "rb");
  int count;
  if (!f || !fread(&count, 4, 1, f) || count <= 0 || count > 500)
    return false;
  size_t bytes = 0;
  while (count--) {
    int a[6];
    if (fread(a, 4, 6, f) != 6)
      return false;
    int g = a[0], w = a[4], h = a[5];
    if (g < 0 || g >= 123 || counts[g] >= 100 || w < 1 || w > 1024 || h < 1 ||
        h > 1024 || a[2] < -8192 || a[2] > 8192 || a[3] < -8192 || a[3] > 8192)
      return false;
    bytes += w * h * 4;
    if (bytes > 36 * 1024 * 1024)
      return false;
    Frame *r = malloc(sizeof(Frame));
    if (!r)
      return false;
    *r = (Frame){g, a[1], a[2], a[3], w, h, malloc(w * h * 4)};
    if (!r->p || fread(r->p, 4, w * h, f) != (size_t)(w * h))
      return false;
    frames[g][counts[g]++] = r;
  }
  fclose(f);
  for (int i = 100; i <= 122; i++)
    if (!counts[i])
      return false;
  for (int j = 0; j < 4; j++) {
    int g = j == 0 ? 1 : j == 1 ? 12 : j == 2 ? 20 : 3;
    if (!counts[g])
      return false;
    memset(screen, 0, sizeof screen);
    for (int i = 0; i < counts[g]; i++)
      draw(g, i, 200, 120, 0, 0);
    memcpy(background[j], screen, sizeof screen);
  }
  return true;
}
#include "ai.h"
enum { TITLE, PLAY, PAUSE, WIN, LOSS, MAP, SLOTS, OPTIONS, ERASE, EXIT, HELP };
static int phase, age, stageHP, dash, rest, slot, row, settingsReturn,
    vol = 3, progress[3], mapX = 152, mapY = 151, saveError;
static int anim, waitFrames, stepNo, leaps, smash, wind, aim, hold, transition;
static float fx, fy, sx, sy, gravity;
static bool quit, crying;
static unsigned rnd = 125;
static int randn(int n) {
  rnd = 1664525 * rnd + 1013904223;
  return (rnd >> 8) % n;
}
static int ticks(float sec) { return (int)lroundf(sec * 30); }
static void change(int m) {
  mode = m;
  row = 0;
}
static int totalHP(void) {
  return level ? slime[0] : pot[0] + onion[0] + carrot[0];
}
static void initPhase(int index) {
  phase = index;
  age = anim = waitFrames = stepNo = leaps = smash = wind = action = hold = 0;
  crying = false;
  stageHP = level ? 0 : index == 0 ? pot[0] : index == 1 ? onion[0] : carrot[0];
  memset(bad, 0, sizeof bad);
  memset(shots, 0, sizeof shots);
  bx = level ? 294 : index == 0 ? 306 : 200;
  by = level ? 167 : 135;
  dir = -1;
  fx = bx;
  fy = by;
  sy = sx = 0;
  if (level && phase == 2) {
    waitFrames = ticks(tomb[1]);
    by = 120;
  }
  if (index) {
    immune = 45;
    transition = 20;
  }
}
static void reset(void) {
  tick = immune = hurt = action = cool = vy = dash = rest = transition = 0;
  px = 57;
  py = 198;
  face = 1;
  hp = 3;
  boss = totalHP();
  running = false;
  change(PLAY);
  initPhase(0);
}
#ifdef __3DS__
#define SAVE "sdmc:/3ds/cuphead-cenas02"
#else
#define SAVE "test-cenas02"
#endif
static int revision;
static unsigned check(unsigned *a) {
  unsigned v = 2166136261u;
  for (int i = 0; i < 6; i++)
    v = (v ^ a[i]) * 16777619u;
  return v;
}
static void readsave(void) {
  for (int i = 0; i < 2; i++) {
    FILE *f = fopen(i ? SAVE ".a" : SAVE ".b", "rb");
    if (!f)
      continue;
    unsigned a[7];
    bool ok = fread(a, sizeof a, 1, f) == 1;
    fclose(f);
    if (!ok || a[0] != 0x43555032 || a[6] != check(a) || a[1] > 0x7ffffffe ||
        a[1] <= (unsigned)revision || a[2] > 4 || a[3] > 3 || a[4] > 3 ||
        a[5] > 3)
      continue;
    revision = a[1];
    vol = a[2];
    for (int j = 0; j < 3; j++)
      progress[j] = a[3 + j];
  }
}
static void save(void) {
  unsigned a[7] = {0x43555032,  revision + 1, vol,
                   progress[0], progress[1],  progress[2]};
  a[6] = check(a);
  FILE *f = fopen(a[1] & 1 ? SAVE ".a" : SAVE ".b", "wb");
  saveError = 1;
  if (f) {
    bool ok = fwrite(a, sizeof a, 1, f) == 1;
    if (fclose(f) == 0 && ok) {
      revision++;
      saveError = 0;
    }
  }
}
static void add(Shot *s, int count, float x, float y, float vx, float vy,
                int kind) {
  for (int i = 0; i < count; i++)
    if (!s[i].kind) {
      s[i] = (Shot){x, y, vx, vy, kind};
      return;
    }
}
static void damage(void) {
  if (!immune && !dash) {
    hp--;
    immune = 45;
  }
}
static void target(float x, float y, float speed, int kind) {
  float dx = px - x, dy = py - 23 - y, r = fmaxf(1, hypotf(dx, dy));
  add(bad, 16, x, y, dx * speed / r, dy * speed / r, kind);
}
static void vegetables(void) {
  if (phase == 0) {
    int delay = ticks(pot[1]), pause = ticks(pot[3]), count = pot[4];
    int period = pause + (int)(count - 1) * ticks(pot[6]);
    int k = age % (delay + (int)pot[2] * period) - delay;
    action = 0;
    if (k >= 0) {
      int s = k / period;
      int spacing = ticks(pot[6] - s * pot[5]);
      int offset = k % period;
      if (offset / spacing < count) {
        action = 1;
        anim = offset % spacing * counts[106] / spacing;
        if (offset % spacing == 0)
          add(bad, 16, bx - 58, 185, pot[7] * .3125f / 30, 0,
              offset / spacing == count - 1 ? 2 : 1);
      }
    }
  } else if (phase == 1) {
    int k = age - ticks(onion[1]);
    crying = k >= 0;
    if (k >= 0 && k % 6 == 0) {
      int x = rain[(k / 66) % 7][k / 6 % 11];
      add(bad, 16, (x - 250) * .93f + 18, 0, 0, 4.6f, k % 30 == 0 ? 2 : 3);
    }
  } else {
    int k = age % ticks(carrot[2] + carrot[4] * carrot[5]);
    action = k >= ticks(carrot[2]);
    if (!action && k % ticks(carrot[11]) == 0)
      add(bad, 16, 30 + randn(340), 14, 0, 2, 4);
    if (action && (k - ticks(carrot[2])) % ticks(carrot[5]) == 0)
      target(200, 71, carrot[6] * .3125f / 30, 5);
  }
}
static void goopy(void) {
  if (phase == 2) {
    if (!smash) {
      float speed = tomb[0] * .3125f / 30;
      fx += dir * speed;
      if (fx < 57 || fx > 343) {
        dir = -dir;
        fx = clamp(fx, 57, 343);
      }
      bx = (int)fx;
      if (--waitFrames <= 0) {
        smash = ticks(tomb[3]) + 20;
        aim = clamp(px + offsets[stepNo++ % 6] * .3125f, 46, 354);
      }
    } else {
      if (smash > 20)
        bx += (aim - bx) / (smash - 20);
      else if (smash > 5 && smash < 16 && abs(px - bx) < 46 && py > 145)
        damage();
      if (--smash == 0) {
        fx = bx;
        waitFrames = ticks(tomb[1] + (tomb[2] - tomb[1]) * randn(100) / 100.f);
      }
    }
    return;
  }
  const float *p = jumps[phase];
  int ground = phase ? 145 : 177;
  if (wind) {
    action = 1;
    anim = (ticks(punch[0] + punch[1]) - wind) * (phase ? 19 : 16) /
           ticks(punch[0] + punch[1]);
    if (wind < ticks(punch[1]) && abs(px - bx) < (phase ? 117 : 73) &&
        abs(py - 25 - by) < 49)
      damage();
    --wind;
    return;
  }
  action = 0;
  if (waitFrames) {
    waitFrames--;
    return;
  }
  if (!sy && fy >= ground) {
    if (!orders[phase][stepNo])
      stepNo = 0;
    int cmd = orders[phase][stepNo++];
    if (cmd == 5) {
      waitFrames = 15;
      return;
    }
    if (leaps >= hold && leaps) {
      leaps = 0;
      wind = ticks(punch[0] + punch[1]);
      dir = px > bx ? 1 : -1;
      stepNo--;
      return;
    }
    if (!leaps)
      hold = (int)p[7] + randn((int)(p[8] - p[7] + 1));
    leaps++;
    int high = cmd == 1 || ((cmd == 3 || cmd == 4) && randn(2));
    int z = high ? 1 : 4;
    sy = -p[z] * .3125f / 30;
    sx = p[z + 1] * .3125f / 30;
    gravity = p[z + 2] * .3125f / 900;
  }
  if (!sy && fy < ground && sx == 0) {
    fy = ground;
    return;
  }
  fx += dir * sx;
  fy += sy;
  sy += gravity;
  int margin = phase ? 62 : 35;
  if (fx < margin || fx > 400 - margin) {
    dir = -dir;
    fx = clamp(fx, margin, 400 - margin);
  }
  if (fy >= ground) {
    fy = ground;
    sy = sx = 0;
    waitFrames = ticks(p[0]);
  }
  bx = fx;
  by = fy;
}
static void combat(unsigned down, unsigned held) {
  tick++;
  if (immune)
    immune--;
  if (hurt)
    hurt--;
  if (cool)
    cool--;
  if (rest)
    rest--;
  int move = !!(held & KEY_RIGHT) - !!(held & KEY_LEFT);
  running = move != 0;
  if (move && !dash)
    face = move;
  if ((down & KEY_X) && !rest) {
    dash = 6;
    rest = 25;
  }
  if (dash) {
    px += face * 12;
    dash--;
  } else
    px += move * 4;
  px = clamp(px, 17, 382);
  if ((down & (KEY_B | KEY_A)) && py == 198)
    vy = -15;
  py += vy++;
  if (py >= 198) {
    py = 198;
    vy = 0;
  }
  if (transition) {
    transition--;
    return;
  }
  if ((held & KEY_Y) && !cool) {
    int up = held & KEY_UP;
    add(shots, 24, px + (up ? 0 : face * 19), py - 25,
        up ? (move * 7) : face * 11, up ? (move ? -7 : -11) : 0, 1);
    cool = 4;
  }
  age++;
  if (level)
    goopy();
  else
    vegetables();
  int rx = level ? (phase == 1 ? 54 : phase == 2 ? 50 : 32) : phase ? 60 : 67;
  int ry = level        ? (phase == 1   ? 55
                           : phase == 2 ? 91
                                        : 32)
           : phase == 2 ? 100
                        : 72;
  for (int i = 0; i < 24; i++) {
    Shot *s = &shots[i];
    if (!s->kind)
      continue;
    s->x += s->vx;
    s->y += s->vy;
    for (int j = 0; j < 16; j++)
      if (bad[j].kind == 4 && fabsf(bad[j].x - s->x) < 13 &&
          fabsf(bad[j].y - s->y) < 14) {
        bad[j].kind = s->kind = 0;
        break;
      }
    if (s->kind && fabsf(s->x - bx) < rx && fabsf(s->y - by) < ry) {
      boss -= 5;
      stageHP -= 5;
      hurt = 1;
      s->kind = 0;
    }
    if (s->x > 405 || s->x < -5 || s->y < 0)
      s->kind = 0;
  }
  for (int i = 0; i < 16; i++) {
    Shot *s = &bad[i];
    if (!s->kind)
      continue;
    if (s->kind == 4) {
      float dx = px - s->x, dy = py - 23 - s->y, r = fmaxf(1, hypotf(dx, dy));
      s->vx = .93f * s->vx + .07f * dx / r * carrot[8] * .3125f / 30;
      s->vy = .93f * s->vy + .07f * dy / r * carrot[8] * .3125f / 30;
    }
    s->x += s->vx;
    s->y += s->vy;
    if (fabsf(s->x - px) < 17 && fabsf(s->y - (py - 21)) < 25) {
      if (s->kind == 2 && py < 198 && (down & KEY_B)) {
        vy = -13;
        immune = 10;
      } else
        damage();
      s->kind = 0;
    }
    if (s->x < -18 || s->x > 418 || s->y < -18 || s->y > 245)
      s->kind = 0;
  }
  if ((level || phase == 0) && phase != 2 && abs(px - bx) < rx + 4 &&
      abs(py - 22 - by) < ry + 9)
    damage();
  if (boss <= 0) {
    boss = 0;
    progress[slot] |= 1 << level;
    save();
    change(WIN);
  } else if (hp <= 0)
    change(LOSS);
  else if (phase < 2 &&
           (level ? boss <= slime[0] * slime[phase + 1] : stageHP <= 0))
    initPhase(phase + 1);
}
static int nav(unsigned down, int n) {
  return (row + n + !!(down & (KEY_DOWN | KEY_RIGHT)) -
          !!(down & (KEY_UP | KEY_LEFT))) %
         n;
}
static void step(unsigned down, unsigned held) {
  clockTick++;
  int ok = down & (KEY_A | KEY_START), back = down & KEY_B;
  switch (mode) {
  case TITLE:
    row = nav(down, 4);
    if (down & KEY_SELECT)
      change(EXIT);
    else if (ok) {
      if (row == 1)
        settingsReturn = TITLE;
      change((int[]){SLOTS, OPTIONS, HELP, EXIT}[row]);
    }
    break;
  case SLOTS:
    row = nav(down, 3);
    slot = row;
    if (back)
      change(TITLE);
    else if (ok) {
      level = progress[slot] == 1;
      change(MAP);
    } else if (down & KEY_X)
      change(ERASE);
    break;
  case ERASE:
    if (down & KEY_X) {
      progress[slot] = 0;
      save();
    }
    if (back || (down & KEY_X)) {
      change(SLOTS);
      row = slot;
    }
    break;
  case OPTIONS:
    if (down & KEY_LEFT)
      vol = clamp(vol - 1, 0, 4);
    if (down & KEY_RIGHT)
      vol = clamp(vol + 1, 0, 4);
    if (back || ok) {
      save();
      change(settingsReturn);
    }
    break;
  case HELP:
    if (back || ok)
      change(TITLE);
    break;
  case EXIT:
    if (back)
      change(TITLE);
    else if (ok)
      quit = true;
    break;
  case MAP:
    if (down & (KEY_UP | KEY_DOWN | KEY_LEFT | KEY_RIGHT))
      level ^= 1;
    if (back) {
      change(SLOTS);
      row = slot;
    } else if (ok)
      reset();
    else if (down & KEY_SELECT)
      change(TITLE);
    break;
  case PLAY:
    if (down & KEY_SELECT)
      change(MAP);
    else if (down & KEY_START)
      change(PAUSE);
    else
      combat(down, held);
    break;
  case PAUSE:
    row = nav(down, 4);
    if (back || (down & KEY_START))
      change(PLAY);
    else if (down & KEY_SELECT)
      change(MAP);
    else if (ok) {
      if (row == 0)
        change(PLAY);
      else if (row == 1)
        reset();
      else if (row == 2) {
        settingsReturn = PAUSE;
        change(OPTIONS);
      } else
        change(MAP);
    }
    break;
  case WIN:
  case LOSS:
    if (back || (down & KEY_SELECT) || (mode == WIN && ok)) {
      if (mode == WIN && progress[slot] != 3)
        level ^= 1;
      change(MAP);
    } else if (ok)
      reset();
    break;
  }
}
static void dot(int x, int y, int r, unsigned c) {
  for (int j = -r; j <= r; j++)
    for (int i = -r; i <= r; i++)
      if (i * i + j * j <= r * r && (unsigned)(x + i) < 400 &&
          (unsigned)(y + j) < 240)
        screen[(y + j) * 400 + x + i] = c;
}
static void centered(int g, int k, int x, int y, int flip, int flash) {
  Frame *f = frames[g][k % counts[g]];
  draw(g, k, x + (flip ? 1 : -1) * (f->x + f->w / 2), y - f->y - f->h / 2, flip,
       flash);
}
static void render(void) {
  if (mode == MAP) {
    memcpy(screen, background[3], sizeof screen);
    for (int i = 0; i < 2; i++) {
      int x = i ? 207 : 152, y = i ? 78 : 151;
      dot(x, y, 9, 0x12111a);
      dot(x, y, 7, (progress[slot] & (1 << i)) ? 0x6fd661 : 0x3546ef);
      dot(x, y, 3, 0xfffffa);
    }
    mapX = level ? 207 : 152;
    mapY = level ? 78 : 151;
    draw(101, clockTick / 4, mapX, mapY - 12, 0, 0);
    return;
  }
  if (mode < PLAY || mode > LOSS) {
    memcpy(screen, background[0], sizeof screen);
    draw(100, clockTick / 3, 200, 144, 0, 0);
    return;
  }
  memcpy(screen, background[level + 1], sizeof screen);
  if (mode != WIN) {
    if (level) {
      if (phase == 2)
        centered(smash ? 116 : 115,
                 smash ? clamp((31 - smash) / 2, 0, 13) : tick / 3, bx,
                 smash ? 136 : 118, dir > 0, hurt);
      else
        centered((phase ? 113 : 107) + action, action ? anim : tick / 3, bx, by,
                 dir > 0, hurt);
    } else if (!phase)
      draw(action ? 106 : 105, action ? anim : tick / 4, 274, 157, 0, hurt);
    else if (phase == 1) {
      draw(crying ? 110 : 109, tick / 3, 200, 158, 0, hurt);
      if (!crying)
        draw(122, tick / 3, 200, 155, 0, 0);
    } else {
      draw(111, tick / 3, 200, 214, 0, hurt);
      if (action)
        draw(112, tick / 3, 200, 214, 0, 0);
    }
  }
  if (mode != LOSS && (!immune || immune % 4 < 2))
    draw(dash       ? 117
         : py < 198 ? 103
         : running  ? 102
         : cool     ? 104
                    : 101,
         dash ? 6 - dash : tick / 2, px, py, face < 0, 0);
  for (int i = 0; i < 24; i++)
    if (shots[i].kind) {
      dot(shots[i].x, shots[i].y, 4, 0xfcc800);
      dot(shots[i].x, shots[i].y, 2, 0xffffff);
    }
  for (int i = 0; i < 16; i++) {
    Shot s = bad[i];
    if (!s.kind)
      continue;
    if (s.kind == 1 || s.kind == 4)
      centered(s.kind == 1 ? 118 : 119, tick / 3, s.x, s.y, 0, 0);
    else {
      dot(s.x, s.y, 8, 0x142133);
      dot(s.x, s.y, 6,
          s.kind == 2   ? 0xc963fc
          : s.kind == 3 ? 0xeea444
                        : 0x2744ef);
      dot(s.x - 2, s.y - 2, 2, 0xcbefff);
    }
  }
  for (int i = 0; i < 3; i++)
    dot(16 + i * 15, 16, 6, i < hp ? 0x2644ed : 0x222222);
  for (int j = 12; j < 19; j++)
    for (int i = 0; i < 152; i++)
      screen[j * 400 + 233 + i] = j == 12 || j == 18 || i == 0 || i == 151
                                      ? 0x21151b
                                  : i <= boss * 150 / totalHP() ? 0x4acaff
                                                                : 0x302a31;
}
#ifdef __3DS__
#include <sys/stat.h>
static ndspWaveBuf wave[4];
static FILE *music;
static bool sound;
static int track = -1, volume = -1;
#define CHUNK 4096
static bool audioInit(void) {
#ifdef AZAHAR_HLE
  static const unsigned char hleRequest[512] = {0};
  ndspUseComponent(hleRequest, sizeof hleRequest, 0xff, 0xff);
#endif
  if (R_FAILED(ndspInit()))
    return false;
  ndspSetOutputMode(NDSP_OUTPUT_STEREO);
  ndspChnSetRate(0, 22050);
  ndspChnSetFormat(0, NDSP_FORMAT_MONO_PCM16);
  for (int i = 0; i < 4; i++) {
    wave[i].data_vaddr = linearAlloc(CHUNK * 2);
    wave[i].nsamples = CHUNK;
    if (!wave[i].data_vaddr) {
      ndspExit();
      return false;
    }
  }
  return true;
}
static void pump(void) {
  if (!sound)
    return;
  int id = (mode >= PLAY && mode <= LOSS) ? 2 + level : mode == MAP ? 1 : 0;
  if (id != track) {
    ndspChnWaveBufClear(0);
    if (music)
      fclose(music);
    char path[] = "romfs:/track0.pcm";
    path[12] = '0' + id;
    music = fopen(path, "rb");
    track = id;
    for (int i = 0; i < 4; i++)
      wave[i].status = NDSP_WBUF_FREE;
    if (!music)
      return;
  }
  if (!music)
    return;
  int volumeNow = mode == PAUSE ? vol / 2 : vol;
  if (volume != volumeNow) {
    volume = volumeNow;
    float mix[12] = {volume * .21f, volume * .21f};
    ndspChnSetMix(0, mix);
  }
  static int next;
  for (int k = 0; k < 4; k++) {
    ndspWaveBuf *w = &wave[next];
    if (w->status != NDSP_WBUF_FREE && w->status != NDSP_WBUF_DONE)
      break;
    size_t n = fread(w->data_pcm16, 2, CHUNK, music);
    if (n < CHUNK) {
      rewind(music);
      n += fread(w->data_pcm16 + n, 2, CHUNK - n, music);
    }
    if (n != CHUNK) {
      fclose(music);
      music = NULL;
      return;
    }
    DSP_FlushDataCache(w->data_vaddr, CHUNK * 2);
    ndspChnWaveBufAdd(0, w);
    next = (next + 1) % 4;
  }
}
static const char *names[] = {"The Root Pack", "Goopy Le Grande"};
static const char *phases[] = {"Batata", "Cebola",        "Cenoura",
                               "Goopy",  "Goopy gigante", "Lapide"};
static void options(const char **labels, int n) {
  for (int i = 0; i < n; i++)
    printf("\x1b[%d;5H%s%s %s\x1b[0m", 10 + 2 * i, i == row ? "\x1b[33m" : "",
           i == row ? ">" : " ", labels[i]);
}
static void ui(void) {
  static int prev = -1;
  int key = mode + 16 * row + 128 * level + 256 * slot + 1024 * phase +
            4096 * vol + 32768 * progress[slot] + 131072 * saveError +
            262144 * (sound && music);
  if (key == prev)
    return;
  prev = key;
  consoleClear();
  printf("\x1b[3;5H\x1b[33mCUPHEAD   /   ILHA 1     02\x1b[0m");
  switch (mode) {
  case TITLE:
    options((const char *[]){"Jogar", "Audio", "Controles", "Sair"}, 4);
    printf("\x1b[21;5HA  Confirmar");
    break;
  case SLOTS:
    for (int i = 0; i < 3; i++)
      printf("\x1b[%d;5H%s Arquivo %d     %d / 2", 9 + 3 * i,
             i == slot ? ">" : " ", i + 1,
             !!(progress[i] & 1) + !!(progress[i] & 2));
    printf("\x1b[20;5HA  Abrir      X  Apagar\x1b[22;5HB  Voltar");
    break;
  case ERASE:
    printf("\x1b[10;5HApagar o arquivo %d?\x1b[15;5HX  Apagar     B  Cancelar",
           slot + 1);
    break;
  case HELP:
    printf("\x1b[8;5HDirecional   Mover e mirar\x1b[10;5HY   Atirar     B   "
           "Pular\x1b[12;5HX   Esquiva    START   Pausa\x1b[14;5HB no ar   "
           "Rebater rosa\x1b[16;5HSELECT   Voltar ao mapa\x1b[21;5HB  Voltar");
    break;
  case OPTIONS:
    printf("\x1b[10;5HVolume     <  %d%%  >\x1b[15;5HA / B   Salvar e voltar",
           vol * 25);
    break;
  case EXIT:
    printf("\x1b[10;5HEncerrar o jogo?\x1b[15;5HA  Sair      B  Voltar");
    break;
  case MAP:
    printf("\x1b[6;5HArquivo %d    %s", slot + 1,
           progress[slot] == 3 ? "Ilha concluida!" : "Escolha uma fase");
    options((const char *[]){names[level]}, 1);
    printf("\x1b[13;7H%s\x1b[18;5HDirecional   Trocar fase\x1b[20;5HA  Jogar   "
           "  B  Arquivos\x1b[22;5HSELECT   Menu",
           progress[slot] & (1 << level) ? "Concluida" : "Em aberto");
    break;
  case PAUSE:
    options(
        (const char *[]){"Continuar", "Reiniciar", "Audio", "Voltar ao mapa"},
        4);
    break;
  default:
    printf("\x1b[7;5H%s\x1b[10;5H%d/3   %s", names[level], phase + 1,
           phases[3 * level + phase]);
    if (mode == PLAY)
      printf("\x1b[14;5HY  Atirar    B  Pular\x1b[16;5HX  Esquiva   Cima  "
             "Mirar\x1b[20;5HSTART   Pausa");
    else
      printf("\x1b[14;5H%s\x1b[18;5H%s\x1b[20;5HB  Mapa",
             mode == WIN ? "VITORIA!" : "DERROTA",
             mode == WIN ? "A  Continuar" : "A  Tentar novamente");
  }
  if (!sound || !music)
    printf("\x1b[25;5HAudio indisponivel");
  if (saveError)
    printf("\x1b[27;5HErro ao salvar no SD");
}
int main(void) {
  gfxInitDefault();
  consoleInit(GFX_BOTTOM, NULL);
  printf("\x1b[10;8HCarregando a ilha...");
  if (R_FAILED(romfsInit()) || !load("romfs:/scenes.bin")) {
    printf("\x1b[13;5HFalha ao ler cenas. START para sair.");
    while (aptMainLoop()) {
      hidScanInput();
      if (hidKeysDown() & KEY_START)
        break;
      gspWaitForVBlank();
    }
    gfxExit();
    return 1;
  }
  mkdir("sdmc:/3ds", 0777);
  readsave();
  sound = audioInit();
  while (aptMainLoop() && !quit) {
    hidScanInput();
    step(hidKeysDown(), hidKeysHeld());
    pump();
    render();
    ui();
    u8 *fb = gfxGetFramebuffer(GFX_TOP, GFX_LEFT, NULL, NULL);
    for (int x = 0; x < 400; x++)
      for (int y = 239; y >= 0; y--) {
        unsigned c = screen[y * 400 + x];
        *fb++ = c >> 16;
        *fb++ = c >> 8;
        *fb++ = c;
      }
    gfxFlushBuffers();
    gfxSwapBuffers();
    gspWaitForVBlank();
    gspWaitForVBlank();
  }
  if (sound) {
    ndspChnWaveBufClear(0);
    ndspExit();
    for (int i = 0; i < 4; i++)
      linearFree((void *)wave[i].data_vaddr);
  }
  if (music)
    fclose(music);
  romfsExit();
  gfxExit();
  return 0;
}
#endif

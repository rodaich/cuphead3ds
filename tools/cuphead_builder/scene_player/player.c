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
static Frame *frames[140][100];
static int counts[140];
static Color background[4][400 * 240], screen[400 * 240];
static int mode, level, tick, clockTick, hp, boss, immune, hurt, px, py, bx, by,
    dir, action, cool, face;
static bool running, halfStep;
static int oldX, oldY;
static unsigned pendingFire;
static int pose, poseAge;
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
  if (!f || !fread(&count, 4, 1, f) || count <= 0 || count > 650)
    return false;
  size_t bytes = 0;
  while (count--) {
    int a[6];
    if (fread(a, 4, 6, f) != 6)
      return false;
    int g = a[0], w = a[4], h = a[5];
    if (g < 0 || g >= 139 || counts[g] >= 100 || w < 1 || w > 1024 || h < 1 ||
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
  for (int i = 100; i <= 127; i++)
    if (!counts[i])
      return false;
  for (int i = 129; i <= 138; i++)
    if (!counts[i])
      return false;
  if (counts[128] != 5)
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
static int anim, smash, transition;
static int shakeLength, shakeSize, shakeTime;
static bool overview;
#ifdef __3DS__
#include "mixer.h"
#else
static int heard[34];
static void effect(int id) { heard[id]++; }
#endif
#include "island.h"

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
static void bindEncounter(void);
static void motorStart(void);
static void initPhase(int index) {
  shakeTime = 0;
  phase = index;
  effect(level ? (index == 0   ? 21
                  : index == 1 ? 25
                               : 29)
               : (index == 0   ? 13
                  : index == 1 ? 16
                               : 18));
  age = anim = smash = action = 0;
  crying = false;
  stageHP = level ? 0 : index == 0 ? pot[0] : index == 1 ? onion[0] : carrot[0];
  memset(bad, 0, sizeof bad);
  memset(shots, 0, sizeof shots);
  bx = level ? 294 : index == 0 ? 306 : 200;
  by = level ? 167 : 135;
  dir = -1;

  if (level && phase == 2) {

    by = 120;
  }
  oldX = bx;
  oldY = by;
  bindEncounter();
  if (index) {
    immune = 45;
    transition = 20;
  }
}
static void reset(void) {
  tick = immune = hurt = action = cool = dash = rest = transition = 0;
  px = 57;
  py = 198;
  face = 1;
  hp = 3;
  boss = totalHP();
  running = halfStep = false;
  pendingFire = 0;
  pose = 101;
  poseAge = 0;
  change(PLAY);
  initPhase(0);
  motorStart();
}
#if defined(__3DS__) && defined(TEST_HARNESS)
#define SAVE "sdmc:/3ds/cuphead-test06"
#elif defined(__3DS__)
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
      effect(s == shots  ? 11
             : kind == 1 ? 14
             : kind == 2 ? (phase ? 17 : 15)
             : kind == 3 ? 17
             : kind == 4 ? 20
                         : 19);
      s[i] = (Shot){x, y, vx, vy, kind};
      return;
    }
}
static void damage(void) {
  if (!immune && !dash) {
    hp--;
    effect(hp ? 8 : 9);
    immune = 45;
  }
}
#include "scheduler.h"
static void combat(unsigned down, unsigned held) {
  // One input and one original motor integration per refresh.
  if (shakeTime)
    shakeTime--;
  halfStep = !halfStep;
  if (halfStep) {
    pendingFire = held & KEY_Y;
    tick++;
    if (immune)
      immune--;
    if (hurt)
      hurt--;
    if (cool)
      cool--;
  }
  int wasGround = ground, wasDash = dash;
  motorTick(down, held, halfStep);
  if (wasGround && !ground)
    effect(6);
  if (!wasDash && dash)
    effect(7);
  bool firing = (held & KEY_Y) || cool;
  int nextPose = py < 198  ? 103
                 : running ? (!firing         ? 102
                              : held & KEY_UP ? 126
                                              : 125)
                 : firing  ? (held & KEY_UP ? 127 : 104)
                           : 101;
  bool stride = (pose == 102 || pose == 125 || pose == 126) &&
                (nextPose == 102 || nextPose == 125 || nextPose == 126);
  poseAge = pose == nextPose || stride ? (poseAge + 1) % 240 : 0;
  pose = nextPose;
  if (halfStep)
    return;
  oldX = bx;
  oldY = by;
  held |= pendingFire;
  int move = !!(held & KEY_RIGHT) - !!(held & KEY_LEFT);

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
  float beforeY = worldY;
  int wasAction = action, wasSlam = slamAge;
  managedTick();
  if (level && phase < 2) {
    if (beforeY > 0 && worldY <= 0)
      effect(phase ? 27 : 23);
    if (!wasAction && action)
      effect(phase ? 28 : 24);
  }
  if (level && phase == 2 && wasSlam < slamTime[3] && slamAge >= slamTime[3])
    effect(30);
  if (fault) {
    change(PAUSE);
    return;
  }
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
    if (s->kind && !(slamAge >= slamTime[1] && slamAge < slamTime[5]) &&
        fabsf(s->x - bx) < rx && fabsf(s->y - by) < ry) {
      effect(12);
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
      if (s->kind == 2 && parrying && !ground) {
        effect(10);
        visits[M_bounce]++;
        run_bounce(&fibers[M_bounce]);
        parrying = 0;
        parryFlash = parryTime[0];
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
    effect(level ? 31 : 32);
    effect(33);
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
  if (iris) {
    if (iris == 40) {
      reset();
      iris = 41;
    } else if (++iris > 103)
      iris = 0;
    return;
  }
  if (mode != PLAY && mode != MAP) {
    if (down & (KEY_UP | KEY_DOWN | KEY_LEFT | KEY_RIGHT))
      effect(0);
    if (back || ok)
      effect(1);
  }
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
      arrive();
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
    if (!card && (down & KEY_Y)) overview = !overview;
    if (card) {
      if (back) {
        card = false;
        effect(0);
      } else if (ok) {
        effect(3);
        iris = 1;
        card = false;
      }
    } else if (back) {
      change(SLOTS);
      row = slot;
    } else if (down & KEY_SELECT)
      change(TITLE);
    else if (ok && nearLevel >= 0) {
      route = -1;
      moving = false;
      card = true;
      effect(2);
    } else
      walkIsland(down, held);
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
      locate();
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
// Display the midpoint on the refresh that advances the encounter.
// The next refresh shows its endpoint. Never interpolate across a phase reset.
static int presentCoord(int from, int to) {
  return halfStep ? to : (from + to + 1) / 2;
}
static Shot presentShot(Shot s) {
  if (!halfStep) {
    s.x -= s.vx * .5f;
    s.y -= s.vy * .5f;
  }
  return s;
}
static int poseFrame(void) {
  int index = pose == 101   ? 0
              : pose == 102 ? 1
              : pose == 103 ? 2
              : pose == 125 ? 3
              : pose == 126 ? 4
                            : 5;
  int period = motionPeriods[index];
  return (poseAge % period) * counts[pose] / period;
}
static void render(void) {
  int showX = presentCoord(oldX, bx), showY = presentCoord(oldY, by);
  if (mode == MAP) {
    memcpy(screen, background[3], sizeof screen);
    for (int i = 0; i < 2; i++)
      draw(120 + i, clockTick / 8, nodes[i][0], nodes[i][1], 0, 0);
    centered((moving ? 134 : 129) + walkDir, moving ? strideAge : clockTick / 7,
             mapX, mapY - 9, mapFlip, 0);
    if (!overview) {
      static Color crop[120][200];
      int left = clamp(mapX-100,0,200), top = clamp(mapY-68,0,120);
      for (int j=0;j<120;j++)
        memcpy(crop[j],screen+(top+j)*400+left,sizeof crop[j]);
      for (int j=0;j<120;j++) {
        Color *out = screen+j*800;
        for (int k=0;k<200;k++)
          out[k*2]=out[k*2+1]=crop[j][k];
        memcpy(out+400,out,400*sizeof(Color));
      }
    }
    if (card)
      centered(139, 3 + level, 200, 120, 0, 0);
    return;
  }
  if (mode < PLAY || mode > LOSS) {
    memcpy(screen, background[0], sizeof screen);
    draw(100, clockTick / 6, 200, 144, 0, 0);
    if (mode == SLOTS || mode == ERASE)
      centered(139, slot, 200, 120, 0, 0);
    return;
  }
  memcpy(screen, background[level + 1], sizeof screen);
  if (mode != WIN) {
    if (level) {
      if (phase == 2)
        centered(smash ? 116 : 115,
                 smash ? clamp((31 - smash) / 2, 0, 13) : tick / 3, showX,
                 smash ? 136 : 118, dir > 0, hurt);
      else
        centered((phase ? 113 : 107) + action, action ? anim : tick / 3, showX,
                 showY, dir > 0, hurt);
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
    draw(parryFlash ? 124
         : parrying ? 123
         : dash     ? 117
                    : pose,
         parryFlash ? parryTime[0] - parryFlash
         : parrying ? parryTime[0] - parrying
         : dash     ? 6 - dash
                    : poseFrame(),
         px, py, face < 0, 0);
  for (int i = 0; i < 24; i++)
    if (shots[i].kind) {
      Shot q = presentShot(shots[i]);
      dot(lroundf(q.x), lroundf(q.y), 4, 0xfcc800);
      dot(lroundf(q.x), lroundf(q.y), 2, 0xffffff);
    }
  for (int i = 0; i < 16; i++) {
    Shot s = presentShot(bad[i]);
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
  if (shakeTime) {
    int offset = (shakeSize * shakeTime + shakeLength - 1) / shakeLength;
    size_t bytes = (240-offset)*400*sizeof(Color);
    if ((shakeTime/2)&1)
      memmove(screen+400*offset,screen,bytes);
    else
      memmove(screen,screen+400*offset,bytes);
  }
  // anim_hud_health_1 alternates two drawings every 2/24 second.
  int frame60 = tick * 2 - (halfStep ? 1 : 0);
  int badge = hp <= 0 ? 0 : hp == 1 ? 1 + (frame60 / 5) % 2 : hp == 2 ? 3 : 4;
  centered(128, badge, 23, 226, 0, 0);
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
  loadBank();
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
  if (mode == MAP)
    key += 524288 * (1 + nearLevel + 3 * card + 6 * (route >= 0));
  if (key == prev)
    return;
  prev = key;
  consoleClear();
  printf("\x1b[3;5H\x1b[33mCUPHEAD   /   ILHA 1     06\x1b[0m");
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
    printf("\x1b[6;5HArquivo %d    Ilha Tinteiro", slot + 1);
    if (!card) printf("\x1b[22;5HY   Alternar zoom");
    if (nearLevel >= 0)
      printf("\x1b[9;5H%s    %s", names[level],
             progress[slot] & (1 << level) ? "Venceu" : "");
    if (card)
      printf(
          "\x1b[13;5HDificuldade   Regular\x1b[17;5HA  Jogar    B  Cancelar");
    else
      printf("\x1b[12;5H%s\x1b[15;5HDirecional   Caminhar\x1b[17;5HX   "
             "%s\x1b[20;5HB   Arquivos    SELECT   Menu",
             nearLevel >= 0 ? "A   Entrar" : "Aproxime-se de uma fase",
             route >= 0 ? "Parar" : "Ir ao outro chefe");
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
  if (fault)
    printf("\x1b[26;5HErro IA %d", fault);
  if (saveError)
    printf("\x1b[27;5HErro ao salvar no SD");
}
#ifndef TEST_HARNESS
int main(void) {
  gfxInitDefault();
  consoleInit(GFX_BOTTOM, NULL);
  printf("\x1b[10;8HCarregando a ilha...");
  if (R_FAILED(romfsInit()) || !load("romfs:/scenes.bin") ||
      !loadIsland("romfs:/front.bin")) {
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
  osSetSpeedupEnable(true);
  u64 last = 0;
  unsigned elapsed = 0, framesShown = 0;
  int measured = 0;
  while (aptMainLoop() && !quit) {
    hidScanInput();
    unsigned down = hidKeysDown(), held = hidKeysHeld();
    u64 now = osGetTime();
    unsigned delta = last && now >= last && now - last < 500 ? now - last : 17;
    last = now;
    // Recover missed refreshes without repeating button edges or advancing
    // menus.
    int steps = mode == PLAY && !(down & (KEY_START | KEY_SELECT))
                    ? clamp((delta * 60 + 500) / 1000, 1, 3)
                    : 1;
    for (int i = 0; i < steps; i++) {
      step(i ? 0 : down, held);
      if (mode != PLAY)
        break;
    }
    if (mode == PLAY) {
      elapsed += delta;
      framesShown++;
      if (elapsed >= 1000) {
        measured = (framesShown * 1000 + elapsed / 2) / elapsed;
        framesShown = elapsed = 0;
      }
    } else
      framesShown = elapsed = measured = 0;
    pump();
    render();
    if (iris) {
      int index =
          iris <= 40 ? 15 - (iris - 1) * 16 / 40 : (iris - 41) * 17 / 63;
      for (int j = 0; j < 96000; j++) {
        unsigned a = masks[index][j];
        if (a == 255)
          screen[j] = 0;
        else if (a) {
          unsigned c = screen[j], k = 256 - a;
          screen[j] = (((c & 0xff00ff) * k >> 8) & 0xff00ff) |
                      (((c & 0xff00) * k >> 8) & 0xff00);
        }
      }
    }
    ui();
    static int prevRate = -1;
    if (mode == PLAY && (measured != prevRate)) {
      if (measured)
        printf("\x1b[23;5H%2d FPS", measured);
    }
    prevRate = mode == PLAY ? measured : -1;
    u8 *fb = gfxGetFramebuffer(GFX_TOP, GFX_LEFT, NULL, NULL);
    // Rotate eight adjacent columns together so each row shares cache lines.
    for (int block = 0; block < 400; block += 8)
      for (int y = 239; y >= 0; y--) {
        Color *in = screen + y * 400 + block;
        u8 *out = fb + 3 * (block * 240 + 239 - y);
        for (int k = 0; k < 8; k++) {
          unsigned c = in[k];
          out[k * 720] = c >> 16;
          out[k * 720 + 1] = c >> 8;
          out[k * 720 + 2] = c;
        }
      }
    gfxFlushBuffers();
    gfxSwapBuffers();
    gspWaitForVBlank();
  }
  if (sound) {
    ndspChnWaveBufClear(0);
    for (int c = 1; c <= 10; c++)
      ndspChnWaveBufClear(c);
    ndspExit();
    releaseBank();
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

#endif

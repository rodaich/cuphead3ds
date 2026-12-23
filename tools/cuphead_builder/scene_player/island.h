// World 1 projection, UI and iris alpha from the local installation.
static int nodes[4][2], nearLevel = -1, route = -1, walkDir, strideAge, iris;
static bool mapFlip, moving, card;
static unsigned char paths[2][96000], masks[17][96000];
static Frame panels[5];
static bool loadIsland(const char *file) {
  FILE *f = fopen(file, "rb");
  if (!f)
    return false;
  bool ok = true;
  for (int i = 0; i < 5 && ok; i++) {
    Frame *p = &panels[i];
    ok = fread(&p->w, 4, 1, f) == 1 && fread(&p->h, 4, 1, f) == 1 &&
         p->w == (i < 3 ? 214 : 310) && p->h == (i < 3 ? 211 : 176);
    if (!ok)
      break;
    p->p = malloc(p->w * p->h * 4);
    ok = p->p && fread(p->p, 4, p->w * p->h, f) == (unsigned)(p->w * p->h);
    frames[139][i] = p;
  }
  counts[139] = 5;
  ok = ok && fread(masks, sizeof masks, 1, f) == 1 &&
       fread(nodes, sizeof nodes, 1, f) == 1 &&
       fread(paths, sizeof paths, 1, f) == 1;
  fclose(f);
  for (int i = 0; i < 4; i++)
    if ((unsigned)nodes[i][0] >= 400 || (unsigned)nodes[i][1] >= 240)
      return false;
  return ok;
}
static void locate(void) {
  nearLevel = -1;
  for (int i = 0; i < 2; i++) {
    int dx = mapX - nodes[i + 2][0], dy = mapY - nodes[i + 2][1];
    if (dx * dx + dy * dy <= 144)
      nearLevel = level = i;
  }
}
static void arrive(void) {
  mapX = nodes[level + 2][0];
  mapY = nodes[level + 2][1];
  route = -1;
  moving = card = mapFlip = false;
  walkDir = strideAge = iris = 0;
  locate();
}
static bool allowed(int x, int y) {
  return (unsigned)x < 400 && (unsigned)y < 240 && paths[0][400 * y + x];
}
static void walkIsland(unsigned down, unsigned held) {
  int dx = !!(held & KEY_RIGHT) - !!(held & KEY_LEFT);
  int dy = !!(held & KEY_DOWN) - !!(held & KEY_UP);
  if (dx || dy)
    route = -1;
  if (down & KEY_X)
    route = route >= 0 ? -1 : 1 - level;
  if (route >= 0) {
    int dir = paths[route][mapY * 400 + mapX];
    if (dir < 1 || dir > 4)
      route = -1;
    else {
      dx = (dir == 1) - (dir == 2);
      dy = (dir == 3) - (dir == 4);
    }
  }
  if (!dx && !dy) {
    moving = false;
    strideAge = 0;
    return;
  }
  if (clockTick % (dx && dy ? 3 : 2))
    return;
  int x = mapX, y = mapY;
  if (dx && allowed(mapX + dx, mapY))
    mapX += dx;
  if (dy && allowed(mapX, mapY + dy))
    mapY += dy;
  moving = mapX != x || mapY != y;
  if (moving) {
    if (dx)
      mapFlip = dx < 0;
    walkDir = dx ? 2 - dy : dy < 0 ? 4 : 0;
    if (!(strideAge % 8))
      effect(4 + (strideAge / 8) % 2);
    strideAge = (strideAge + 1) % 16;
    locate();
  }
}

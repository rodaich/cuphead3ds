"""Data-driven RGBA sprite rendering for the generic scene smoke application."""
import struct
import zlib

def sprite_bytes(rows):
    payload = b""
    for ident, x, y, w, h, scale, rgba in rows:
        if len(rgba) != w * h * 4:
            raise ValueError("incorrect pixel byte length")
        payload += struct.pack("<IiiIII", ident, x, y, w, h, scale) + rgba
    return struct.pack("<4sIIII", b"SPR1", 1, len(rows), len(payload), zlib.crc32(payload)) + payload

def checker(a, b):
    return bytes(channel for y in range(8) for x in range(8)
                 for channel in (a if (x+y)%2 else b))

SPRITES = [
    (1, 60, 40, 8, 8, 12, checker((255, 155, 20, 255), (180, 45, 10, 255))),
    (2, 72, 58, 8, 8, 12, checker((10, 210, 245, 220), (25, 85, 235, 150))),
    (3, 200, 30, 8, 8, 12, checker((255, 0, 255, 255), (255, 0, 255, 255))),
]

SPRITE_RUNTIME = r"""
#define VIEW_W 400u
#define VIEW_H 240u
#define SPRITE_CAP 64u
#define PIXEL_CAP 4096u
typedef struct {
    uint32_t id, w, h, scale;
    int32_t x, y;
    unsigned char rgba[PIXEL_CAP];
} Sprite;
typedef struct {
    uint32_t count;
    Sprite sprites[SPRITE_CAP];
} SpriteList;
static SpriteList visual;
static unsigned char sprite_data[SPRITE_CAP * (24u + PIXEL_CAP)];
static int sprite_load(SpriteList *list, const Scene *scene, const char *path) {
    unsigned char hdr[20];
    list->count = 0;
    FILE *f = fopen(path, "rb");
    if (!f) return 60;
    if (fread(hdr,1,20,f) != 20 || memcmp(hdr,"SPR1",4) ||
        scene_read_u32(hdr+4) != 1) { fclose(f); return 61; }
    uint32_t n=scene_read_u32(hdr+8), bytes=scene_read_u32(hdr+12);
    if (!n || n>SPRITE_CAP || bytes>sizeof(sprite_data)) { fclose(f); return 61; }
    size_t got=fread(sprite_data,1,bytes,f);
    int extra=fgetc(f), err=ferror(f);
    fclose(f);
    if (got!=bytes || extra!=EOF || err || scene_crc(sprite_data,bytes)!=scene_read_u32(hdr+16)) return 62;
    size_t off=0;
    for (uint32_t i=0;i<n;++i) {
        if (bytes-off<24) return 63;
        const unsigned char *p=sprite_data+off;
        Sprite *s=&list->sprites[i];
        s->id=scene_read_u32(p); s->x=(int32_t)scene_read_u32(p+4);
        s->y=(int32_t)scene_read_u32(p+8); s->w=scene_read_u32(p+12);
        s->h=scene_read_u32(p+16); s->scale=scene_read_u32(p+20);
        if (!s->w || !s->h || s->w>32 || s->h>32 || !s->scale || s->scale>16 ||
            s->x< -4096 || s->x>4096 || s->y< -4096 || s->y>4096) return 63;
        unsigned found=0;
        for (uint32_t j=0;j<scene->count;++j) if (scene->objects[j].id==s->id) found=1;
        if (!found) return 64;
        for (uint32_t j=0;j<i;++j) if (list->sprites[j].id==s->id) return 64;
        off+=24;
        size_t len=s->w*s->h*4;
        if (len>bytes-off) return 63;
        memcpy(s->rgba,sprite_data+off,len); off+=len;
    }
    if (off!=bytes) return 63;
    list->count=n; return 0;
}
static void pixel_bgr(unsigned char *fb, unsigned x, unsigned y, const unsigned char *rgba) {
    size_t at=((size_t)x*VIEW_H+(VIEW_H-1-y))*3;
    unsigned a=rgba[3];
    for (unsigned c=0;c<3;++c)
        fb[at+c]=(unsigned char)((rgba[2-c]*a + fb[at+c]*(255u-a)+127u)/255u);
}
static void sprite_draw(unsigned char *fb, const Scene *scene, const SpriteList *list) {
    memset(fb, 18, VIEW_W*VIEW_H*3);
    int32_t xx[SCENE_CAP]={0}, yy[SCENE_CAP]={0};
    for (uint32_t i=0;i<scene->count;++i) {
        const SceneObject *o=&scene->objects[i];
        const Sprite *s=NULL;
        for (uint32_t j=0;j<list->count;++j) if (list->sprites[j].id==o->id) s=&list->sprites[j];
        if (o->parent!=SCENE_ROOT) { xx[i]=xx[o->parent]; yy[i]=yy[o->parent]; }
        if (s) { xx[i]+=s->x; yy[i]+=s->y; }
        if (!s || !o->effective_active) continue;
        for (uint32_t y=0;y<s->h*s->scale;++y) {
            int32_t py=yy[i]+(int32_t)y;
            if (py<0 || py>=(int32_t)VIEW_H) continue;
            for (uint32_t x=0;x<s->w*s->scale;++x) {
                int32_t px=xx[i]+(int32_t)x;
                if (px<0 || px>=(int32_t)VIEW_W) continue;
                pixel_bgr(fb,(unsigned)px,(unsigned)py,s->rgba+4*((y/s->scale)*s->w+x/s->scale));
            }
        }
    }
}
static int render_scene(unsigned char *fb, const char *scene_path, const char *sprite_path) {
    Scene scene={0};
    int status=scene_load(&scene,scene_path);
    if (status) return status;
    if ((status=sprite_load(&visual,&scene,sprite_path))) return status;
    sprite_draw(fb,&scene,&visual);
    return 0;
}
"""

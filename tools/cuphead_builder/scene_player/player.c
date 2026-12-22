// Standalone scene player. Native input and encounter rules, no managed callbacks.
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <math.h>
#ifdef __3DS__
#include <3ds.h>
#else
enum {KEY_A=1, KEY_B=2, KEY_Y=4, KEY_LEFT=8, KEY_RIGHT=16, KEY_START=32, KEY_SELECT=64, KEY_UP=128, KEY_DOWN=256};
#endif
typedef uint32_t Color;
typedef struct {int group,order,x,y,w,h;Color *p;} Frame;
static Frame *frames[109][100];
static int counts[109];
static Color background[3][400*240], screen[400*240];
static int mode,level,tick,clockTick,hp,boss,immune,hurt,px,py,vy,bx,by,dir,action,cool,face;
static bool running;
typedef struct {int x,y,vx,vy;} Shot;
static Shot shots[24],bad[16];
static int clamp(int v,int a,int b){return v<a?a:v>b?b:v;}
static void draw(int group,int index,int x,int y,int flip,int flash){
 Frame*f=frames[group][index%counts[group]];
 x+=flip?-f->x-f->w:f->x;y+=f->y;
 for(int j=clamp(-y,0,f->h);j<f->h&&j+y<240;++j){
  for(int i=clamp(-x,0,f->w);i<f->w&&i+x<400;++i){
   unsigned c=f->p[j*f->w+(flip?f->w-i-1:i)],a=c>>24;
   if(!a)continue;
   if(flash)c=0xffffff;
   Color*d=screen+(y+j)*400+x+i;
   if(a==255)*d=c;
   else {unsigned b=256-a;
    *d=((((c&0xff00ff)*a+(*d&0xff00ff)*b)>>8)&0xff00ff)|((((c&0xff00)*a+(*d&0xff00)*b)>>8)&0xff00);
   }
  }
 }
}
static bool load(const char*file){
 FILE*f=fopen(file,"rb");int count;
 if(!f||!fread(&count,4,1,f)||count<=0||count>500)return false;
 size_t bytes=0;
 while(count--){
  int a[6];if(fread(a,4,6,f)!=6)return false;
  int g=a[0],w=a[4],h=a[5];
  if(g<0||g>=109||counts[g]>=100||w<1||w>1024||h<1||h>1024||a[2]<-8192||a[2]>8192||a[3]<-8192||a[3]>8192)return false;
  bytes+=w*h*4;if(bytes>24*1024*1024)return false;
  Frame*r=malloc(sizeof(Frame));if(!r)return false;
  *r=(Frame){g,a[1],a[2],a[3],w,h,malloc(w*h*4)};
  if(!r->p||fread(r->p,4,w*h,f)!=(size_t)(w*h))return false;
  frames[g][counts[g]++]=r;
 }
 fclose(f);
 for(int i=100;i<=108;i++)if(!counts[i])return false;
 for(int j=0;j<3;j++){
  int g=j==0?1:j==1?12:20;if(!counts[g])return false;
  memset(screen,0,sizeof screen);
  for(int i=0;i<counts[g];i++)draw(g,i,200,120,0,0);
  memcpy(background[j],screen,sizeof screen);
 }
 return true;
}
static void reset(void){
 tick=immune=hurt=action=cool=vy=0;px=57;py=198;bx=306;by=169;dir=-1;face=1;
 hp=3;boss=level?50:65;mode=1;running=false;
 memset(shots,0,sizeof shots);memset(bad,0,sizeof bad);
}
static void add(Shot*s,int count,int x,int y,int vx,int vy){
 for(int i=0;i<count;i++)if(!s[i].vx){s[i]=(Shot){x,y,vx,vy};return;}
}
static void damage(void){if(!immune){hp--;immune=45;}}
static void step(unsigned down,unsigned held){
 clockTick++;
 if(mode==0){
  if(down&(KEY_LEFT|KEY_RIGHT|KEY_UP|KEY_DOWN))level^=1;
  if(down&(KEY_A|KEY_START))reset();
  return;
 }
 if(down&KEY_SELECT){mode=0;return;}
 if(mode>=2){
  if(down&KEY_B)mode=0;
  else if(down&(KEY_A|KEY_START)){if(mode==2)mode=1;else reset();}
  return;
 }
 if(down&KEY_START){mode=2;return;}
 tick++;if(immune)immune--;if(hurt)hurt--;if(cool)cool--;
 int move=!!(held&KEY_RIGHT)-!!(held&KEY_LEFT);running=move!=0;
 if(move)face=move;
 px=clamp(px+move*4,17,382);
 if((down&(KEY_B|KEY_A))&&py==198)vy=-15;
 py+=vy++;if(py>=198){py=198;vy=0;}
 if((held&KEY_Y)&&!cool){add(shots,24,px+face*22,py-26,face*10,0);cool=4;}
 if(level){
  int t=tick%54;
  by=174-(int)(104*sinf(t*3.141593f/54));
  bx+=dir*4;if(bx<=42||bx>=357)dir=-dir;
  action=t<12&&tick%162<12;
  if(tick%81==0)add(bad,16,bx,174,bx>px?-5:5,0);
 }else{
  action=tick%72>=40;
  if(tick%72==56||tick%72==68)add(bad,16,246,185,-6,0);
 }
 for(int i=0;i<24;i++){
  Shot*s=&shots[i];if(!s->vx)continue;s->x+=s->vx;
  if(abs(s->x-bx)<(level?33:58)&&abs(s->y-by)<(level?31:62)){boss--;hurt=2;s->vx=0;}
  if(s->x>405||s->x< -5)s->vx=0;
 }
 for(int i=0;i<16;i++){
  Shot*s=&bad[i];if(!s->vx)continue;s->x+=s->vx;
  if(abs(s->x-px)<16&&abs(s->y-(py-21))<24){damage();s->vx=0;}
  if(s->x< -10||s->x>410)s->vx=0;
 }
 if(abs(px-bx)<(level?38:60)&&abs(py-22-by)<(level?39:65))damage();
 if(boss<=0)mode=3;else if(hp<=0)mode=4;
}
static void dot(int x,int y,int r,unsigned c){
 for(int j=-r;j<=r;j++)for(int i=-r;i<=r;i++)
 if(i*i+j*j<=r*r&&(unsigned)(x+i)<400&&(unsigned)(y+j)<240)screen[(y+j)*400+x+i]=c;
}
static void render(void){
 memcpy(screen,background[mode?level+1:0],sizeof screen);
 if(!mode){draw(100,clockTick/3,200,144,0,0);return;}
 if(mode!=3){
  if(level){
   int g=action?108:107,k=action?tick%162:(tick%54)/6;
   Frame*f=frames[g][k%counts[g]];int flip=dir>0;
   draw(g,k,bx+(flip?1:-1)*(f->x+f->w/2),by-f->y-f->h/2,flip,hurt);
  }else draw(action?106:105,action?(tick%72-40)*counts[106]/32:tick/4,274,157,0,hurt);
 }
 if(mode!=4&&(!immune||immune%4<2))draw(py<198?103:running?102:cool?104:101,tick/2,px,py,face<0,0);
 for(int i=0;i<24;i++)if(shots[i].vx){dot(shots[i].x,shots[i].y,4,0xfcc800);dot(shots[i].x,shots[i].y,2,0xffffff);}
 for(int i=0;i<16;i++)if(bad[i].vx){dot(bad[i].x,bad[i].y,9,0x142133);dot(bad[i].x,bad[i].y,7,0x2744ef);dot(bad[i].x-2,bad[i].y-2,2,0xcbefff);}
 for(int i=0;i<3;i++)dot(16+i*15,16,6,i<hp?0x2644ed:0x222222);
 for(int j=12;j<19;j++)for(int i=0;i<152;i++)screen[j*400+233+i]=j==12||j==18||i==0||i==151?0x21151b:i<=boss*150/(level?50:65)?0x4acaff:0x302a31;
}
#ifdef __3DS__
int main(void){
 gfxInitDefault();consoleInit(GFX_BOTTOM,NULL);
 printf("\x1b[10;9HCarregando cenas...");
 if(R_FAILED(romfsInit())||!load("romfs:/scenes.bin")){
  printf("\x1b[13;5HFalha ao ler cenas. START para sair.");
  while(aptMainLoop()){hidScanInput();if(hidKeysDown()&KEY_START)break;gspWaitForVBlank();}
  gfxExit();return 1;
 }
 int previous=-1;
 while(aptMainLoop()){
  hidScanInput();unsigned down=hidKeysDown(),held=hidKeysHeld();
  if(mode==0&&(down&KEY_SELECT))break;
  step(down,held);render();
  if(previous!=mode*2+level){
   previous=mode*2+level;consoleClear();
   printf("\x1b[3;6H\x1b[33mCUPHEAD   /   CENAS  3DS  01\x1b[0m");
   if(!mode)printf("\x1b[7;6HESCOLHA A BATALHA\x1b[10;6H%s  The Root Pack\x1b[12;6H%s  Goopy Le Grande\x1b[18;6HDirecional   Selecionar\x1b[20;6HA            Jogar\x1b[22;6HSELECT       Sair",level?" ":" >",level?" >":" ");
   else{
    printf("\x1b[7;6H%s\x1b[10;6H%s",level?"Goopy Le Grande":"The Root Pack",mode==1?"EM COMBATE":mode==2?"PAUSA":mode==3?"VITORIA!":"DERROTA");
    if(mode==1)printf("\x1b[13;6HDirecional   Mover\x1b[15;6HB            Pular\x1b[17;6HY            Atirar\x1b[19;6HSTART        Pausar\x1b[21;6HSELECT       Menu");
    else printf("\x1b[15;6HA     %s\x1b[17;6HB     Menu",mode==2?"Continuar":"Tentar de novo");
   }
  }
  u8*fb=gfxGetFramebuffer(GFX_TOP,GFX_LEFT,NULL,NULL);
  for(int x=0;x<400;x++)for(int y=239;y>=0;y--){unsigned c=screen[y*400+x];*fb++=c>>16;*fb++=c>>8;*fb++=c;}
  gfxFlushBuffers();gfxSwapBuffers();gspWaitForVBlank();gspWaitForVBlank();
 }
 romfsExit();gfxExit();return 0;
}
#else
int main(void){
 if(!load("romfs/scenes.bin"))return 1;
 for(int i=0;i<3;i++){
  if(i){level=i-1;reset();step(0,KEY_Y);}
  render();fwrite(screen,sizeof screen,1,stdout);
 }
 return 0;
}
#endif

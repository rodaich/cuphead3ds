#include <stdio.h>
#include <stdlib.h>
#include <stdbool.h>
#include <stdint.h>
#include <math.h>
#ifdef __3DS__
#include <3ds.h>
#endif
enum {MENU,PLAY,PAUSE,WIN,LOSE};
enum {LEFT=1,RIGHT=2,UP=4,DOWN=8,FIRE=16,OK=32,BACK=64,STOP=128};
typedef struct {float x,y,dx,dy; int alive;} Shot;
typedef struct {int mode,level,t,x,y,by,life,hp,guard,flash,cool,hits; Shot shots[80];} Game;
static Game g;
static int maxhp(void){return g.level?42:30;}
static void start(void){
 int l=g.level;
 g=(Game){.level=l,.mode=PLAY,.x=52,.y=120,.by=120,.life=5};
 g.hp=maxhp();
}
static void shot(int enemy,float x,float y,float dx,float dy){
 for(int i=0;i<80;i++) if(!g.shots[i].alive){
  g.shots[i]=(Shot){x,y,dx,dy,1+enemy};return;
 }
}
static int bound(int v,int a,int b){return v<a?a:v>b?b:v;}
static void tick(unsigned held,unsigned down){
 if(g.mode==MENU){
  if(down&(LEFT|RIGHT|UP|DOWN)) g.level^=1;
  if(down&OK)start();
  return;
 }
 if(down&BACK){g.mode=MENU;return;}
 if(g.mode==WIN||g.mode==LOSE){if(down&OK)start();return;}
 if(down&STOP){g.mode=g.mode==PLAY?PAUSE:PLAY;return;}
 if(g.mode==PAUSE){if(down&OK)g.mode=PLAY;return;}
 g.t++;
 if(g.cool)g.cool--;
 if(g.guard)g.guard--;
 if(g.flash)g.flash--;
 g.x=bound(g.x+3*(!!(held&RIGHT)-!!(held&LEFT)),18,253);
 g.y=bound(g.y+3*(!!(held&DOWN)-!!(held&UP)),36,218);
 if((held&FIRE)&&!g.cool){shot(0,g.x+14,g.y,7,0);g.cool=7;}
 g.by=122+(int)((g.level?67:49)*sinf(g.t*(g.level?.034f:.023f)));
 if(!g.level&&g.t%67==0){
  float angle=atan2f(g.y-g.by,330-g.x);
  for(int j=-1;j<=1;j++)shot(1,330,g.by,-2.4f*cosf(angle+j*.24f),2.4f*sinf(angle+j*.24f));
 }
 if(g.level){
  if(g.t%88==0){
   int gap=(g.t/88*3)%8;
   for(int j=0;j<9;j++)if(j!=gap&&j!=gap+1)shot(1,327,39+j*22,-2.1f,0);
  }
  if(g.t%39==0)shot(1,327,g.by,-3.2f,1.1f*sinf(g.t*.12f));
 }
 for(int i=0;i<80;i++){
  Shot *s=g.shots+i;if(!s->alive)continue;
  s->x+=s->dx;s->y+=s->dy;
  if(s->x<0||s->x>399||s->y<24||s->y>238){s->alive=0;continue;}
  if(s->alive==1&&fabsf(s->x-344)<24&&fabsf(s->y-g.by)<24){
   s->alive=0;g.hp--;g.flash=4;g.hits++;
   if(!g.hp){g.mode=WIN;return;}
  }else if(s->alive==2&&!g.guard&&fabsf(s->x-g.x)<10&&fabsf(s->y-g.y)<9){
   s->alive=0;g.guard=65;
   if(!--g.life){g.mode=LOSE;return;}
  }
 }
}
#define INK 0x10132b
#define ICE 0x75f3dd
#define SUN 0xffbd54
#define RED 0xff586e
#define PAPER 0xfff3d9
static unsigned char *fb;
static void rect(int x,int y,int w,int h,int color){
 int end=bound(x+w,0,400),bottom=bound(y+h,0,240);
 for(int i=bound(x,0,400);i<end;i++){
  unsigned char *p=fb+3*(i*240+240-bottom);
  for(int j=bound(y,0,240);j<bottom;j++){*p++=color;*p++=color>>8;*p++=color>>16;}
 }
}
static void orb(int x,int y,int r,int c){
 for(int j=-r;j<=r;j++){int v=(int)sqrtf((float)(r*r-j*j));rect(x-v,y+j,v*2+1,1,c);}
}
static const uint8_t letters[][5]={
{14,17,31,17,17},{30,17,30,17,30},{15,16,16,16,15},{30,17,17,17,30},
{31,16,30,16,31},{31,16,30,16,16},{15,16,19,17,15},{17,17,31,17,17},
{31,4,4,4,31},{7,2,2,18,12},{17,18,28,18,17},{16,16,16,16,31},
{17,27,21,17,17},{17,25,21,19,17},{14,17,17,17,14},{30,17,30,16,16},
{14,17,17,19,15},{30,17,30,18,17},{15,16,14,1,30},{31,4,4,4,4},
{17,17,17,17,14},{17,17,17,10,4},{17,17,21,27,17},{17,10,4,10,17},
{17,10,4,4,4},{31,2,4,8,31}};
static void label(int x,int y,int scale,int c,const char *s){
 for(;*s;s++,x+=scale*6)if(*s>='A'&&*s<='Z')
 for(int j=0;j<5;j++)for(int i=0;i<5;i++)
 if(letters[*s-'A'][j]&(16>>i))rect(x+i*scale,y+j*scale,scale,scale,c);
}
static void guardian(int x,int y,int l,int t){
 int color=l?RED:SUN;
 for(int j=0;j<8;j++){
  float a=j*.785398f+t*.02f;
  int u=x+(int)(31*cosf(a)),v=y+(int)(31*sinf(a));
  if(l)rect(u-4,v-4,9,9,color);else orb(u,v,4,color);
 }
 orb(x,y,25,INK);orb(x,y,22,color);orb(x,y,17,INK);
 rect(x-14,y-5,28,10,PAPER);orb(x-6,y,7,color);orb(x-7,y,4,INK);
 rect(x-8,y-3,2,2,PAPER);
}
static void draw(int f){
 rect(0,0,400,240,INK);
 for(int j=0;j<16;j++)rect(0,80+j*10,400,10,0x151a37+j*0x010102);
 for(int i=1;i<94;i++)rect((i*1013+400-(f/(1+i%4))%400)%400,(i*i*37)%240,1+i%3,1,0x6576a5);
 if(g.mode==MENU){
  label(23,23,6,PAPER,"AURORA");
  label(26,66,2,ICE,"ESCOLHA A BATALHA");
  for(int l=0;l<2;l++){
   int x=23+182*l;
   rect(x,93,171,108,l==g.level?ICE:0x424567);
   rect(x+3,96,165,102,0x191c3a);
   guardian(x+85,137,l,f);
   label(x+26,180,2,l==g.level?ICE:PAPER,l?"MURALHA":"ORBITA");
  }
  label(25,219,2,PAPER,"DIRECIONAL    A JOGAR");
  return;
 }
 guardian(344,g.by,g.level,g.t);
 if(g.flash)orb(339,g.by,15,PAPER);
 if((g.guard/4)%2==0){
  rect(g.x-18,g.y-2,12,5,SUN);
  for(int i=-9;i<=9;i++)rect(g.x-9,g.y+i,24-abs(i)*2,1,ICE);
  rect(g.x-3,g.y-3,9,7,INK);rect(g.x-2,g.y-2,5,3,PAPER);
 }
 for(int j=0;j<80;j++){
  Shot s=g.shots[j];if(s.alive==1)rect(s.x-5,s.y-1,11,3,ICE);
  if(s.alive==2){orb(s.x,s.y,5,RED);orb(s.x,s.y,2,PAPER);}
 }
 rect(0,0,400,24,INK);
 for(int j=0;j<5;j++)rect(10+16*j,8,13,8,j<g.life?ICE:0x454567);
 label(104,8,2,PAPER,g.level?"MURALHA":"ORBITA");
 rect(206,8,184,8,0x454567);rect(206,8,184*g.hp/maxhp(),8,SUN);
 if(g.mode!=PLAY){
  rect(49,71,302,96,ICE);rect(52,74,296,90,INK);
  label(77,91,4,PAPER,g.mode==WIN?"VITORIA":g.mode==LOSE?"DERROTA":"PAUSA");
  label(75,135,2,ICE,g.mode==PAUSE?"A CONTINUAR   B MENU":"A REPETIR   B MENU");
 }
}
#ifdef __3DS__
static unsigned input(u32 k){
 return ((k&KEY_LEFT)?LEFT:0)|((k&KEY_RIGHT)?RIGHT:0)|((k&KEY_UP)?UP:0)|
 ((k&KEY_DOWN)?DOWN:0)|((k&(KEY_Y|KEY_A))?FIRE:0)|((k&KEY_A)?OK:0)|
 ((k&KEY_B)?BACK:0)|((k&KEY_START)?STOP:0);
}
int main(void){
 gfxInitDefault();consoleInit(GFX_BOTTOM,NULL);
 printf("\x1b[3;4HAURORA   /   3DS\n\n   Direcional ou analogico   Mover\n\n   A ou Y   Atirar (segure)\n\n   START    Pausa\n   B        Voltar ao menu\n   SELECT   Sair\n");
 int f=0;
 while(aptMainLoop()){
  hidScanInput();
  if(hidKeysDown()&KEY_SELECT)break;
  tick(input(hidKeysHeld()),input(hidKeysDown()));
  fb=gfxGetFramebuffer(GFX_TOP,GFX_LEFT,NULL,NULL);
  draw(f); f=(f+1)%36000;
  gfxFlushBuffers();gfxSwapBuffers();gspWaitForVBlank();
 }
 gfxExit();return 0;
}
#else
#include <assert.h>
static unsigned char pixels[400*240*3];
int main(void){
 fb=pixels;
 for(int l=0;l<2;l++){
  if(g.level!=l)tick(0,RIGHT);
  assert(g.mode==MENU&&g.level==l);draw(0);
  tick(0,OK);tick(0,STOP);tick(RIGHT,0);assert(g.mode==PAUSE&&!g.t);
  tick(0,OK);tick(RIGHT,0);assert(g.x==55);draw(100);
  for(int i=0;i<5000&&g.mode==PLAY;i++)tick(0,0);
  assert(g.mode==LOSE);draw(200);
  tick(0,OK);assert(g.life==5&&g.mode==PLAY);
  for(int i=0;i<5000&&g.mode==PLAY;i++){
   int y=122+(int)((l?67:49)*sinf((g.t+15)*(l?.034f:.023f)));
   tick(FIRE|RIGHT|(y>g.y+1?DOWN:y<g.y-1?UP:0),0);
  }
  printf("level=%d mode=%d ticks=%d hits=%d life=%d\n",l,g.mode,g.t,g.hits,g.life);
  assert(g.mode==WIN);draw(300);tick(0,BACK);assert(g.mode==MENU);
 }
 return 0;
}
#endif

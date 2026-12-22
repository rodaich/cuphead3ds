#define main preview_main
#include "player.c"
#undef main
#include <assert.h>
int main(void){
 assert(load("romfs/scenes.bin"));
 for(int i=0;i<2;i++){
  if(i)step(KEY_DOWN,0);
  assert(level==i&&mode==0);
  step(KEY_A,0);
  step(KEY_START,0);
  assert(mode==2);
  step(0,KEY_Y);
  assert(!tick);
  step(KEY_A,0);
  for(int j=0;j<1200&&mode==1;j++)step(0,0);
  assert(mode==4);
  step(KEY_A,0);
  assert(hp==3&&mode==1);
  for(int j=0;j<2000&&mode==1;j++){
   int jump=0;
   for(int k=0;k<16;k++)if(bad[k].vx&&abs(bad[k].x-px)<70)jump=KEY_B;
   if(i)jump=(j%31==0)?KEY_B:0;
   step(jump,KEY_Y);
  }
  assert(mode==3);
  printf("level=%d mode=%d hp=%d boss=%d ticks=%d\n",i,mode,hp,boss,tick);
  step(KEY_SELECT,0);assert(mode==0);
 }
}

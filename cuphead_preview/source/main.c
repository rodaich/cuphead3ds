// Cuphead 3DS beta gameplay prototype: movement, projectiles, HP and AABB combat.
#include <3ds.h>
#include <citro2d.h>
#include <stdio.h>
#include <string.h>
#include "beta_combat.h"
#include "beta_sprites.h"
#include "beta_audio.h"

#define ANIM_COUNT 5
#define MAX_FRAMES 16
#define MAX_BULLETS 24
#define SCREEN_W 400.0f
#define SCREEN_H 240.0f
#define GROUND_Y 202.0f
#define PLAYER_DRAW_HEIGHT 76.0f
#define PLAYER_DRAW_MAX_WIDTH 68.0f
#define SPRITE_DIR "sdmc:/3ds/Cuphead3DS/"
enum { ANIM_IDLE, ANIM_RUN, ANIM_JUMP, ANIM_SHOOT, ANIM_HIT };
typedef struct { C2D_SpriteSheet sheet; C2D_Image image; } SpriteFrame;
static Projectile gBullets[MAX_BULLETS];
static SpriteFrame gFrames[ANIM_COUNT][MAX_FRAMES];
static int gFrameCount[ANIM_COUNT];
static PlayerState gPlayer;
static EnemyState gEnemy;
static C2D_TextBuf gHudBuf;
static C2D_Text gHudText;
static BetaSprites gBetaSprites;
static BetaAudio gAudio;
static bool gMenuActive = true;
static int gMenuSelection = 0;
static unsigned int gAnimTick;
static int gEnemyHitFlashFrames;
static float gEnemyHitShake;

static int animationFromName(const char* name) {
    if (!strcmp(name,"idle")) return ANIM_IDLE;
    if (!strcmp(name,"run")) return ANIM_RUN;
    if (!strcmp(name,"jump")) return ANIM_JUMP;
    if (!strcmp(name,"shoot")) return ANIM_SHOOT;
    if (!strcmp(name,"hit") || !strcmp(name,"hurt") || !strcmp(name,"damage")) return ANIM_HIT;
    return -1;
}
static int loadAnimations(void) {
    FILE* f=fopen(SPRITE_DIR "cuphead-preview-animations.txt","r");
    if (!f) return 0;
    char line[160],group[16],filename[112]; int loaded=0;
    while (fgets(line,sizeof(line),f)) {
        if (sscanf(line,"%15[^|]|%111s",group,filename)!=2) continue;
        int anim=animationFromName(group);
        if (anim<0 || gFrameCount[anim]>=MAX_FRAMES) continue;
        char path[192]; snprintf(path,sizeof(path),"%s%s",SPRITE_DIR,filename);
        C2D_SpriteSheet sheet=C2D_SpriteSheetLoad(path);
        if (!sheet) continue;
        int slot=gFrameCount[anim]++;
        gFrames[anim][slot].sheet=sheet;
        gFrames[anim][slot].image=C2D_SpriteSheetGetImage(sheet,0);
        ++loaded;
    }
    fclose(f); return loaded;
}
static int chooseAnimation(bool grounded,bool moving,bool shooting) {
    if (gPlayer.invuln_frames > 0 && gFrameCount[ANIM_HIT]) return ANIM_HIT;
    if (!grounded && gFrameCount[ANIM_JUMP]) return ANIM_JUMP;
    if (shooting && gFrameCount[ANIM_SHOOT]) return ANIM_SHOOT;
    if (moving && gFrameCount[ANIM_RUN]) return ANIM_RUN;
    return gFrameCount[ANIM_IDLE]?ANIM_IDLE:gFrameCount[ANIM_RUN]?ANIM_RUN:
           gFrameCount[ANIM_JUMP]?ANIM_JUMP:ANIM_SHOOT;
}
static void drawHud(void) {
    char label[48];
    C2D_DrawRectSolid(8.0f,6.0f,0.7f,112.0f,30.0f,C2D_Color32(20,20,27,220));
    C2D_DrawRectSolid(220.0f,6.0f,0.7f,172.0f,30.0f,C2D_Color32(20,20,27,220));
    snprintf(label,sizeof(label),"PLAYER %d/%d",gPlayer.hp,gPlayer.max_hp);
    C2D_TextBufClear(gHudBuf);
    C2D_TextParse(&gHudText,gHudBuf,label); C2D_TextOptimize(&gHudText);
    C2D_DrawText(&gHudText,C2D_WithColor,14.0f,8.0f,0.95f,0.38f,0.38f,C2D_Color32(255,255,255,255));
    snprintf(label,sizeof(label),"ENEMY %d/%d",gEnemy.hp,gEnemy.max_hp);
    C2D_TextBufClear(gHudBuf);
    C2D_TextParse(&gHudText,gHudBuf,label); C2D_TextOptimize(&gHudText);
    C2D_DrawText(&gHudText,C2D_WithColor,227.0f,8.0f,0.95f,0.38f,0.38f,C2D_Color32(255,255,255,255));
}
static void drawMenuText(const char* value, float x, float y, float scale, u32 color) {
    C2D_TextBufClear(gHudBuf);
    C2D_TextParse(&gHudText, gHudBuf, value);
    C2D_TextOptimize(&gHudText);
    C2D_DrawText(&gHudText, C2D_WithColor, x, y, 0.9f, scale, scale, color);
}

static void drawMenu(void) {
    beta_sprites_draw_menu(&gBetaSprites);
    if (!gBetaSprites.available[BETA_SPR_MENU_BG])
        drawMenuText("CUPHEAD", 132.0f, 54.0f, 1.15f, C2D_Color32(255, 229, 174, 255));
    drawMenuText("3DS EDITION", 158.0f, 118.0f, 0.42f, C2D_Color32(242, 230, 205, 255));
    float y = 154.0f + (float)gMenuSelection * 34.0f;
    C2D_DrawRectSolid(111.0f, y - 4.0f, 0.82f, 178.0f, 27.0f,
                      C2D_Color32(24, 22, 28, 220));
    drawMenuText("INICIAR", 159.0f, 158.0f, 0.62f,
                 gMenuSelection == 0 ? C2D_Color32(255, 220, 132, 255) : C2D_Color32(255, 255, 255, 255));
    drawMenuText("SAIR", 174.0f, 192.0f, 0.62f,
                 gMenuSelection == 1 ? C2D_Color32(255, 220, 132, 255) : C2D_Color32(255, 255, 255, 255));
    drawMenuText("A: CONFIRMAR     SETAS: SELECIONAR", 102.0f, 222.0f, 0.28f,
                 C2D_Color32(245, 240, 220, 255));
}

static void drawBar(float x,float y,float w,float h,int value,int maximum,u32 color) {
    C2D_DrawRectSolid(x,y,0.8f,w,h,C2D_Color32(35,35,42,255));
    if (maximum>0 && value>0) {
        float fill=w*(float)value/(float)maximum;
        C2D_DrawRectSolid(x,y,0.9f,fill,h,color);
    }
}
int main(void) {
    osSetSpeedupEnable(true);
    gfxInitDefault(); C3D_Init(C3D_DEFAULT_CMDBUF_SIZE);
    C2D_Init(C2D_DEFAULT_MAX_OBJECTS); C2D_Prepare();
    gHudBuf=C2D_TextBufNew(256);
    consoleInit(GFX_BOTTOM,NULL);
    C3D_RenderTarget* top=C2D_CreateScreenTarget(GFX_TOP,GFX_LEFT);
    beta_reset_match(&gPlayer,&gEnemy,gBullets,MAX_BULLETS);

    printf("CUPHEAD 3DS | BETA\n");
    loadAnimations();
    beta_sprites_init(&gBetaSprites, SPRITE_DIR);
    beta_audio_init(&gAudio, SPRITE_DIR);
    beta_audio_play(&gAudio, BETA_AUDIO_MENU_BGM);
    printf("D-PAD mover | A pular/reiniciar\nB atirar | X dash | Y reiniciar\nSTART sair\n");

    float velocityY=0.0f,dashTimer=0.0f,shotCooldown=0.0f;
    int facing=1,animation=ANIM_IDLE,frame=0;
    float animationClock=0.0f; bool grounded=true;
    u64 last=osGetTime();

    while (aptMainLoop()) {
        hidScanInput(); u32 down=hidKeysDown(),held=hidKeysHeld();
        if (down&KEY_START) break;
        if (gMenuActive) {
            if (down & (KEY_UP | KEY_DOWN)) {
                gMenuSelection = 1 - gMenuSelection;
                beta_audio_play(&gAudio, BETA_AUDIO_MENU_SELECT);
            }
            if (down & KEY_A) {
                beta_audio_play(&gAudio, BETA_AUDIO_MENU_SELECT);
                if (gMenuSelection == 0) {
                    gMenuActive = false;
                    beta_reset_match(&gPlayer, &gEnemy, gBullets, MAX_BULLETS);
                    beta_audio_play(&gAudio, BETA_AUDIO_STAGE_BGM);
                } else {
                    break;
                }
            }
            C3D_FrameBegin(C3D_FRAME_SYNCDRAW);
            C2D_TargetClear(top, C2D_Color32(35, 49, 66, 255));
            C2D_SceneBegin(top);
            drawMenu();
            C3D_FrameEnd(0);
            ++gAnimTick;
            continue;
        }
        if ((down&KEY_Y) || (!gPlayer.alive && (down&KEY_A)) || (!gEnemy.active && (down&KEY_A))) {
            beta_reset_match(&gPlayer,&gEnemy,gBullets,MAX_BULLETS);
            velocityY=0.0f; dashTimer=0.0f; shotCooldown=0.0f; grounded=true; facing=1; animation=ANIM_IDLE; frame=0;
        }
        u64 now=osGetTime(); float dt=(float)(now-last)/1000.0f; last=now;
        if (dt>0.05f) dt=0.05f;
        bool left=(held&KEY_DLEFT)!=0,right=(held&KEY_DRIGHT)!=0;
        bool moving=left||right,shooting=(held&KEY_B)!=0;
        if (gPlayer.alive) {
            if (left) facing=-1;
            if (right) facing=1;
            if (shotCooldown>0.0f) shotCooldown-=dt;
            if (shooting && shotCooldown<=0.0f) {
                for (int i=0;i<MAX_BULLETS;i++) if (!gBullets[i].active) {
                    gBullets[i]=(Projectile){.x=gPlayer.x+(facing>0?gPlayer.w:0.0f),
                        .y=gPlayer.y+17.0f,.vx=(float)facing*8.5f,.vy=0.0f,
                        .w=10.0f,.h=6.0f,.damage=1,.active=true};
                    shotCooldown=0.18f; beta_audio_play(&gAudio, BETA_AUDIO_SHOOT); break;
                }
            }
            if ((down&KEY_A) && grounded) { velocityY=-390.0f; grounded=false; beta_audio_play(&gAudio, BETA_AUDIO_JUMP); }
            if (down&KEY_X) dashTimer=0.16f;
            if (dashTimer>0.0f) { gPlayer.x+=(float)facing*520.0f*dt; dashTimer-=dt; }
            else { if(left)gPlayer.x-=170.0f*dt; if(right)gPlayer.x+=170.0f*dt; }
            velocityY+=980.0f*dt; gPlayer.y+=velocityY*dt;
            if(gPlayer.y>=160.0f){gPlayer.y=160.0f;velocityY=0.0f;grounded=true;}
            if(gPlayer.x<12.0f)gPlayer.x=12.0f;
            if(gPlayer.x>360.0f)gPlayer.x=360.0f;
            int previousHp = gPlayer.hp;
            int previousEnemyHp = gEnemy.hp;
            beta_step_combat(&gPlayer,&gEnemy,gBullets,MAX_BULLETS);
            if (gPlayer.hp < previousHp) beta_audio_play(&gAudio, BETA_AUDIO_HIT);
            if (gEnemy.hp < previousEnemyHp) { gEnemyHitFlashFrames=9; gEnemyHitShake=2.0f; }
        }

        int nextAnimation=chooseAnimation(grounded,moving||dashTimer>0.0f,shooting);
        if(nextAnimation!=animation){animation=nextAnimation;frame=0;animationClock=0.0f;}
        if(gFrameCount[animation]>1){
            animationClock+=dt; float duration=animation==ANIM_IDLE?0.16f:0.09f;
            while(animationClock>=duration){animationClock-=duration;frame=(frame+1)%gFrameCount[animation];}
        } else frame=0;

        C3D_FrameBegin(C3D_FRAME_SYNCDRAW);
        C2D_TargetClear(top,C2D_Color32(38,43,54,255)); C2D_SceneBegin(top);
        beta_sprites_draw_stage(&gBetaSprites);
        if (gEnemyHitFlashFrames > 0) { --gEnemyHitFlashFrames; gEnemyHitShake = -gEnemyHitShake * 0.55f; }
        else gEnemyHitShake = 0.0f;
        if (!gBetaSprites.available[BETA_SPR_STAGE_BG])
            C2D_DrawRectSolid(0.0f,0.0f,0.3f,SCREEN_W,GROUND_Y,C2D_Color32(38,43,54,255));
        if (!gBetaSprites.available[BETA_SPR_GROUND]) {
            C2D_DrawRectSolid(0.0f,GROUND_Y,0.5f,SCREEN_W,SCREEN_H-GROUND_Y,C2D_Color32(65,48,37,255));
            C2D_DrawRectSolid(0.0f,GROUND_Y,0.6f,SCREEN_W,2.0f,C2D_Color32(224,196,142,255));
        }
        if (gEnemy.active) {
            if (gEnemyHitFlashFrames > 0) C2D_DrawRectSolid(gEnemy.x-3.0f, gEnemy.y-3.0f, 0.48f, gEnemy.w+6.0f, gEnemy.h+6.0f, C2D_Color32(255,238,190,100));\n            EnemyState hitDrawEnemy = gEnemy;
            hitDrawEnemy.x += gEnemyHitShake;
            beta_sprites_draw_enemy(&gBetaSprites,&hitDrawEnemy,(int)gAnimTick);
            if (gEnemyHitFlashFrames > 0)
                C2D_DrawRectSolid(gEnemy.x-2.0f,gEnemy.y-2.0f,0.48f,gEnemy.w+4.0f,gEnemy.h+4.0f,C2D_Color32(255,235,180,80));
            if (!gBetaSprites.available[BETA_SPR_ENEMY_0] && !gBetaSprites.available[BETA_SPR_ENEMY_1])
                C2D_DrawRectSolid(gEnemy.x,gEnemy.y,0.6f,gEnemy.w,gEnemy.h,C2D_Color32(190,75,68,255));
            drawBar(227.0f,27.0f,158.0f,5.0f,gEnemy.hp,gEnemy.max_hp,C2D_Color32(230,75,65,255));
        } else {
            C2D_DrawRectSolid(225.0f,12.0f,0.6f,150.0f,8.0f,C2D_Color32(80,190,110,255));
        }
        beta_sprites_draw_player_hp(&gBetaSprites,gPlayer.hp,gPlayer.max_hp);
        if (!gBetaSprites.available[BETA_SPR_HP_FULL] || !gBetaSprites.available[BETA_SPR_HP_EMPTY])
            drawBar(12.0f,27.0f,100.0f,5.0f,gPlayer.hp,gPlayer.max_hp,C2D_Color32(90,205,130,255));
        drawHud();
        for(int i=0;i<MAX_BULLETS;i++) if(gBullets[i].active) {
            beta_sprites_draw_projectile(&gBetaSprites,&gBullets[i]);
            if (!gBetaSprites.available[BETA_SPR_SHOT])
                C2D_DrawRectSolid(gBullets[i].x,gBullets[i].y,0.7f,gBullets[i].w,gBullets[i].h,C2D_Color32(255,225,120,255));
        }
        bool visible=(gPlayer.invuln_frames==0)||((gPlayer.invuln_frames/4)%2==0);
        if(gPlayer.alive && visible && gFrameCount[animation]){
            C2D_Sprite sprite;
            C2D_SpriteFromSheet(&sprite,gFrames[animation][frame].sheet,0);
            C2D_SpriteSetCenter(&sprite,0.5f,1.0f);
            float width=(float)sprite.image.subtex->width;
            float height=(float)sprite.image.subtex->height;
            float scale=PLAYER_DRAW_HEIGHT/height;
            if(width*scale>PLAYER_DRAW_MAX_WIDTH) scale=PLAYER_DRAW_MAX_WIDTH/width;
            C2D_SpriteSetPos(&sprite,gPlayer.x+gPlayer.w*0.5f,gPlayer.y+gPlayer.h);
            C2D_SpriteSetScale(&sprite,scale*(float)facing,scale);
            C2D_SpriteSetDepth(&sprite,0.5f);
            C2D_DrawSprite(&sprite);
        } else if(gPlayer.alive && visible) {
            C2D_DrawRectSolid(gPlayer.x,gPlayer.y,0.7f,gPlayer.w,gPlayer.h,C2D_Color32(230,190,90,255));
        }
        if(!gPlayer.alive || !gEnemy.active){
            C2D_DrawRectSolid(65.0f,103.0f,0.95f,270.0f,40.0f,C2D_Color32(24,22,28,235));
            C2D_TextBufClear(gHudBuf);
            const char* message=!gPlayer.alive ? "VOCE PERDEU - A: REINICIAR" : "INIMIGO DERROTADO - A: NOVA TENTATIVA";
            C2D_TextParse(&gHudText,gHudBuf,message); C2D_TextOptimize(&gHudText);
            C2D_DrawText(&gHudText,C2D_WithColor,76.0f,116.0f,0.96f,0.55f,0.55f,C2D_Color32(255,255,255,255));
        }
        C3D_FrameEnd(0);
        ++gAnimTick;
    }
    beta_audio_exit(&gAudio);
    beta_sprites_exit(&gBetaSprites);
    for(int a=0;a<ANIM_COUNT;a++)for(int i=0;i<gFrameCount[a];i++)
        if(gFrames[a][i].sheet)C2D_SpriteSheetFree(gFrames[a][i].sheet);
    C2D_TextBufDelete(gHudBuf); C2D_Fini(); C3D_Fini(); gfxExit(); return 0;
}

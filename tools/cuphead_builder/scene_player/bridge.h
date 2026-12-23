// Included after the generated identifiers and before the translated methods.
// Each fiber keeps its managed iterator fields across yields. Shared fields are
// scoped to the current encounter. References denote a small set of known
// objects.
#include "events.h"
typedef struct {
  float v[FIELD_CAP];
  int wait, done;
} Fiber;
static int run_canPunch(Fiber *);
static Fiber fibers[M_bounce + 1];
static float motor[FIELD_CAP], mx, my, velocity;
static int run_parry(Fiber *);
static int parrying, parryFlash;
static int axis, ground, bufferJump, bufferDash;
static unsigned heldButtons, newButtons, lastButtons;
static int run_walk(Fiber *), run_dash(Fiber *), run_playerJump(Fiber *),
    run_dashEnd(Fiber *), run_dashing(Fiber *);
static int button(int n) { return n == 2 ? (KEY_A | KEY_B) : KEY_X; }

static float state[FIELD_CAP];
static int fault, nextAI, activeAI, shootAge, slamAge, hitWindow, punchAge;
static int tweenFrames, tweenTotal, loopCount;
static float worldX, worldY, tweenStart, tweenEnd, beamDX, beamDY;
static unsigned visits[M_bounce + 1];
static float component(int entity, int axis) {
  if (entity == 9)
    return axis == F_x ? face
                       : !!(heldButtons & KEY_UP) - !!(heldButtons & KEY_DOWN);
  if (axis == F_x)
    return entity == 2 ? (px - 200) * 3.2f : worldX;
  if (axis == F_y)
    return worldY;
  return 0;
}
static int arrayLength(int a) {
  if (a == 1) {
    int n = 0;
    while (n < 24 && orders[phase][n])
      n++;
    return n;
  }
  if (a == 2)
    return 6;
  if (a == 3)
    return 11;
  if (a >= 100 && a < 111)
    return 1;
  fault = 2;
  return 1;
}
static int element(int a, int i) {
  if (i < 0 || i >= arrayLength(a)) {
    fault = 3;
    return 0;
  }
  if (a == 1)
    return orders[phase][i];
  if (a == 2)
    return 200 + i;
  if (a == 3)
    return 100 + i;
  return a;
}
static float span(float a, float b) {
  return a + (b - a) * (randn(65536) / 65536.f);
}
static float ease(float a, float b, float t) {
  t = fminf(1, fmaxf(t, 0));
  return a + (b - a) * (.5f - .5f * cosf(3.14159265f * t));
}
static int animWait(int label) {
  switch (label) {
  case STR_Jump_Squish_Loop:
    return activeAI == M_punchSelect ? clip_jump_squish_loop[phase]
                                     : clip_jump_squish_start[phase];
  case STR_Up:
    return clip_jump_squish_end[phase];
  case STR_Attack_Start:
    return beamTime[0];
  case STR_Punch_Pre_Hold:
    return fibers[M_punchAttack].v[F__turn___0] ? clip_punch_start_turn[phase]
                                                : clip_punch_start[phase];
  case STR_Punch_Hold:
    return clip_punch[phase];
  case STR_Punch_End:
    return clip_punch_end[phase];
  case STR_Move_Left:
  case STR_Move_Right:
    return moveTime[!!fibers[M_move].v[F__justStarted___0] ? 0 : 1];
  case STR_Smash_Pre_Hold:
    return slamTime[0];
  default:
    fault = 4;
    return 1;
  }
}
static float bridge(Fiber *c, int m, int op, float *a, int n) {
  const float *j = jumps[phase == 1];
  switch (op) {
  case B_GetFloatAt:
    return pot[5] + (pot[6] - pot[5]) * a[1];
  case B_WaitForSeconds:
    c->wait = clamp(ticks(a[1]), 1, 1800);
    return 0;
  case B_WaitForAnimationToEnd:
  case B_WaitForAnimationToStart:
    c->wait = animWait((int)a[2]);
    return 0;
  case B_SetTrigger:
    switch ((int)a[1]) {
    case STR_Shoot:
      shootAge = 0;
      break;
    case STR_AttackStart:
      action = 1;
      break;
    case STR_AttackEnd:
      action = 0;
      break;
    case STR_StartPunch:
    case STR_StartPunchTurn:
      punchAge = 1;
      state[F_facingDirection] = state[F_punchDirection];
      break;
    case STR_StartSmash:
      smash = 31;
      break;
    case STR_Continue:
      if (m == M_smash)
        slamAge = 1;
      break;
    }
    return 0;
  case B_GetNext:
    return 2;
  case B_get_transform:
  case B_get_position:
  case B_get_center:
  case B_op_Implicit:
  case B_get_CurrentPropertyState:
  case B_get_properties:
  case B_get_CurrentState:
  case B_get_animator:
    return a[0];
  case B_op_Equality:
    return a[0] == a[1];
  case B_get_IsDead:
    return hp <= 0;
  case B_get_FixedDelta:
    return m >= M_props ? 1.f / 60 : 1.f / 30;
  case B_get_player:
  case B_get_stats:
  case B_get_input:
  case B_get_actions:
  case B_get_Loadout:
  case B_get_levelStarted:
    return 1;
  case B_get_LookDirection:
  case B_get_TrueLookDirection:
    return 9;
  case B_get_Grounded:
    return ground;
  case B_get_LevelTime:
    return .25f + tick / 30.f;
  case B_GetAxisInt:
    return axis;
  case B_HandleParry:
    visits[M_parry]++;
    return run_parry(c);
  case B_get_IsHit:
    return 0;
  case B_set_Parrying:
    parrying = a[1] ? parryTime[0] : 0;
    return 0;
  case B_GetButtonDown:
    return !!(newButtons & button(a[1]));
  case B_GetButton:
    return !!(heldButtons & button(a[1]));
  case B_GetButtonUp:
    return !!(lastButtons & ~heldButtons & button(a[1]));
  case B_LeaveGround:
    ground = 0;
    return 0;
  case B_get_y:
    return velocity;
  case B_set_y:
    velocity = fminf(1, fmaxf(-10, a[1]));
    return 0;
  case B_get_IsDashing:
    visits[M_dashing]++;
    return run_dashing(c);
  case B_HandleWalking:
    visits[M_walk]++;
    return run_walk(c);
  case B_HandleJumping:
    visits[M_playerJump]++;
    return run_playerJump(c);
  case B_HandleDash:
    visits[M_dash]++;
    return run_dash(c);
  case B_DashComplete:
    visits[M_dashEnd]++;
    return run_dashEnd(c);
  case B_BufferInputs:
    if (newButtons & (KEY_B | KEY_A))
      bufferJump = 7;
    if (newButtons & KEY_X)
      bufferDash = 7;
    return 0;
  case B_ClearBufferedInput:
    bufferJump = bufferDash = 0;
    return 0;
  case B_HasBufferedInput:
    return a[1] ? bufferDash : bufferJump;
  case B_op_Inequality:
    return a[0] != a[1];
  case B_get_parent:
  case B_get_Locked:
  case B_get_ReverseTime:
  case B_get_ChaliceDuckDashed:
  case B_get_Ducking:
  case B_set_isFloating:
  case B_get_IsChessBoss:
  case B_ResetAll:
  case B_get_HasHitEnemy:
  case B_set_ChaliceDuckDashed:
  case B_HandleLocked:
  case B_Invoke:
    return 0;
  case B_hitPauseCoefficient:
    return 1;
  case B__ctor:
    return n ? a[0] : 0;
  case B_AddPosition:
    worldX += a[1];
    worldY += a[2];
    return 0;
  case B_SetPosition:
    if (a[1] != 0 || m == M_move)
      worldX = a[1];
    else
      worldY = a[2];
    return 0;
  case B_Turn:
    state[F_facingDirection] = c->v[F__moveDir___1];
    return 0;
  case B_Punch:
    nextAI = M_punchSelect;
    return 1;
  case B_inPunchPosition:
    visits[M_canPunch]++;
    return run_canPunch(&fibers[M_canPunch]);
  case B_StartPunch:
    nextAI = M_punchAttack;
    return 0;
  case B_StartJump:
    nextAI = M_jump;
    return 0;
  case B_StartSmash:
    nextAI = M_smash;
    return 0;
  case B_StartMove:
    nextAI = M_move;
    return 0;
  case B_TweenPositionX:
    tweenStart = a[1];
    tweenEnd = a[2];
    tweenFrames = tweenTotal = clamp(ticks(a[3]), 1, 300);
    c->wait = tweenTotal;
    return 0;
  case B_Abs:
    return fabsf(a[0]);
  case B_Clamp:
    return fminf(a[2], fmaxf(a[0], a[1]));
  case B_Ease:
    return ease(a[1], a[2], a[3]);
  case B_RandomBool:
  case B_Bool:
    return randn(2);
  case B_RandomFloat:
    return m == M_timer ? span(tomb[1], tomb[2]) : span(carrot[2], carrot[3]);
  case B_RandomInt:
    if (m == M_jump)
      return j[7] + randn((int)(j[8] - j[7]) + 1);
    if (m == M_carrots)
      return carrot[15] + randn((int)(carrot[16] - carrot[15]) + 1);
    return tearRange[0] + randn((int)(tearRange[1] - tearRange[0]) + 1);
  case B_Range:
    return m == M_jump ? randn((int)a[1]) : span(a[0], a[1]);
  case B_Split:
  case B_Substring:
  case B_Replace:
    return a[0];
  case B_get_Chars:
    if (m == M_jump)
      return (int)a[0] == 5   ? 'D'
             : (int)a[0] == 3 ? 'R'
             : (int)a[0] == 2 ? 'L'
                              : 'H';
    return '0';
  case B_FloatTryParse: {
    int f = a[1], i = a[0];
    if (f < 0 || f >= FIELD_CAP) {
      fault = 5;
      return 0;
    }
    if (m == M_jump && i == 5)
      c->v[f] = .5f;
    else if (m == M_move && i >= 200 && i < 206)
      c->v[f] = offsets[i - 200];
    else if (m == M_tears && i >= 100 && i < 111)
      c->v[f] = rain[loopCount % 7][i - 100];
    else {
      fault = 6;
      return 0;
    }
    return 1;
  }
  case B_Repeat:
    if (a[0] >= a[1])
      loopCount++;
    return fmodf(a[0], a[1]);
  case B_LookAt2D: {
    float dx = px - 200, dy = py - 94, r = fmaxf(1, hypotf(dx, dy));
    beamDX = dx / r;
    beamDY = dy / r;
    return 0;
  }
  case B_Create:
    if (m == M_shoot && n == 4) {
      add(bad, 16, bx - 58, 185, a[3] * .3125f / 30, 0,
          state[F_projectileParryFlag] ? 2 : 1);
    } else if (m == M_tears) {
      float x = 200 + a[2] * .3125f;
      float speed = 198.f / fmaxf(1, 30 * a[1]);
      add(bad, 16, x, 0, 0, speed, a[0] == 2 ? 2 : 3);
    } else if (m == M_rings && n == 4) {
      float v = a[3] * .3125f / 30;
      add(bad, 16, 200, 71, beamDX * v, beamDY * v, 5);
    } else if (m == M_carrots) {
      add(bad, 16, 200 + a[1] * (45 + randn(120)), 14, 0, 2, 4);
    }
    return 1;
  case B_Shake:
    if (n == 4 && a[1] > 0 && a[2] > 0) {
      shakeSize = clamp(lroundf(.3125f * a[1]), 1, 6);
      shakeTime = shakeLength = clamp(lroundf(60 * a[2]), 1, 60);
    }
    return 0;
  case B_SmallJumpAudio:
    effect(22);
    return 0;
  case B_BigJumpAudio:
    effect(26);
    return 0;
  case B_StartCoroutine:
    fibers[M_carrots] = (Fiber){0};
    return 1;
  // Presentation-only events handled by the scene renderer or not yet exposed.
  case B_get_eulerAngles:
  case B_get_Current:
  case B_carrot_cr:
  case B_Play:
  case B_Stop:
  case B_Add:
  case B_SetBool:
  case B_set_enabled:
  case B_SetParryable:
  case B_set_state:
    return 0;
  default:
    fault = 7;
    return 0;
  }
}

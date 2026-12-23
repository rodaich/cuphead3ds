#include "compiled.h"
static int (*const resume[])(Fiber *) = {
    run_potato,      run_shoot, run_tears,    run_rings,
    run_carrots,     run_jump,  run_canPunch, run_punchSelect,
    run_punchAttack, run_move,  run_timer,    run_smash};
static void advance(int id) {
  Fiber *f = &fibers[id];
  if (f->done || fault)
    return;
  if (f->wait > 0 && --f->wait > 0)
    return;
  visits[id]++;
  f->done = !resume[id](f);
}
static void startRoutine(int id) {
  activeAI = id;
  fibers[id] = (Fiber){0};
  if (id == M_move) {
    state[F_wantsToSmash] = 0;
    fibers[M_timer] = (Fiber){0};
  }
  if (id == M_jump) {
    punchAge = 0;
    action = 0;
  }
  if (id == M_tears)
    state[F_side] = randn(2);
}
static void bindEncounter(void) {
  memset(state, 0, sizeof state);
  memset(fibers, 0, sizeof fibers);
  fault = loopCount = shootAge = slamAge = hitWindow = punchAge = tweenFrames =
      0;
  nextAI = -1;
  shootAge = -1;
  state[F_seriesCount] = pot[2];
  state[F_idleTime] = pot[1];
  state[F_seriesDelay] = pot[3];
  state[F_bulletCount] = phase == 2 ? carrot[4] : pot[4];
  state[F_bulletDelay] = carrot[5];
  state[F_bulletSpeed] = phase == 2 ? carrot[6] : pot[7];
  state[F_pattern] = 3;
  state[F_projectilePrefab] = 1;
  state[F_pinkProjectilePrefab] = 2;
  state[F_tearAnticipate] = tearTiming[0];
  state[F_tearCommaDelay] = tearTiming[1];
  state[F_tearTime] = tearTiming[2];
  state[F_homingDelay] = carrot[11];
  state[F_homingBgSpeed] = carrot[14];
  state[F_startIdleTime] = carrot[1];
  state[F_patternString] = 1;
  state[F_attackOffsetString] = 2;
  state[F_moveSpeed] = tomb[0];
  state[F_anticipationHold] = tomb[3];
  int big = phase == 1;
  const float *j = jumps[big];
  state[F_isBig] = big;
  state[F_firstTime] = 1;
  state[F_jumpsBeforeFirstPunch] = state[F_bigSlimeInitialJumpPunchCount] =
      firstPunchCount[big];
  state[F_groundDelay] = j[0];
  state[F_highJumpVerticalSpeed] = j[1];
  state[F_highJumpHorizontalSpeed] = j[2];
  state[F_highJumpGravity] = j[3];
  state[F_lowJumpVerticalSpeed] = j[4];
  state[F_lowJumpHorizontalSpeed] = j[5];
  state[F_lowJumpGravity] = j[6];
  state[F_preHold] = punch[0];
  state[F_mainHold] = punch[1];
  state[F_maxX] = big ? 440 : 525;
  state[F_punchMaxX] = 500;
  state[F_punchMinX] = -180;
  worldX = (bx - 200) * 3.2f;
  worldY = 0;
  fibers[M_carrots].done = 1;
  startRoutine(level ? (phase == 2 ? M_move : M_jump)
                     : (phase == 2 ? M_rings
                        : phase    ? M_tears
                                   : M_potato));
}
static void managedTick(void) {
  if (!level) {
    if (phase == 1 && age < ticks(onion[1]))
      return;
    crying = phase == 1;
    if (shootAge >= 0) {
      shootAge++;
      if (shootAge == spitTime[0]) {
        visits[M_shoot]++;
        run_shoot(&fibers[M_shoot]);
      }
      if (shootAge >= spitTime[1])
        shootAge = -1;
    }
    advance(activeAI);
    if (!phase) {
      action = shootAge >= 0;
      anim = action ? shootAge * counts[106] / spitTime[1] : 0;
    }
    if (phase == 2) {
      advance(M_carrots);
      if (fibers[M_rings].done)
        startRoutine(M_rings);
    }
    return;
  }
  if (slamAge) {
    smash = clamp(31 - slamAge * 31 / slamTime[6], 1, 31);
    if (slamAge >= slamTime[2] && slamAge < slamTime[4] && abs(px - bx) < 46 &&
        py > 145)
      damage();
    if (++slamAge <= slamTime[6])
      return;
    slamAge = smash = 0;
  }
  if (nextAI >= 0) {
    startRoutine(nextAI);
    nextAI = -1;
  }
  if (phase == 2) {
    if (activeAI == M_move)
      advance(M_timer);
    if (tweenFrames > 0) {
      tweenFrames--;
      worldX = ease(tweenStart, tweenEnd, 1 - (float)tweenFrames / tweenTotal);
    }
  }
  advance(activeAI);
  if (!isfinite(worldX) || !isfinite(worldY) || fabsf(worldX) > 1600 ||
      fabsf(worldY) > 1600) {
    fault = 8;
    return;
  }
  bx = 200 + lroundf(worldX * .3125f);
  by = (phase == 0 ? 177 : phase == 1 ? 145 : 120) - lroundf(worldY * .3125f);
  dir = state[phase == 2 ? F_direction : F_facingDirection] ? 1 : -1;
  if (phase < 2 && activeAI == M_punchAttack && punchAge) {
    int pc = fibers[M_punchAttack].v[F__PC];
    action = 1;
    anim = clamp(pc * counts[phase ? 114 : 108] / 7, 0,
                 counts[phase ? 114 : 108] - 1);
    if ((pc == 4 || pc == 5) && (px - bx) * dir > 0 &&
        abs(px - bx) < (phase ? 117 : 73) && abs(py - 25 - by) < 49)
      damage();
  }
}
static void motorStart(void) {
  memset(motor, 0, sizeof motor);
  visits[M_props]++;
  run_props(&fibers[M_props]);
  motor[F_allowInput] = motor[F_allowJumping] = motor[F_able] = 1;
  parrying = parryFlash = 0;
  ground = 1;
  bufferJump = bufferDash = 0;
  velocity = 0;
  mx = px;
  my = py;
  lastButtons = 0;
}
static void motorTick(unsigned down, unsigned held) {
  if (parrying)
    parrying--;
  if (parryFlash)
    parryFlash--;
  axis = !!(held & KEY_RIGHT) - !!(held & KEY_LEFT);
  if (axis && !dash)
    face = axis;
  for (int s = 0; s < 2; s++) {
    newButtons = s ? 0 : down;
    heldButtons = held | newButtons;
    if (bufferJump)
      bufferJump--;
    if (bufferDash)
      bufferDash--;
    visits[M_input]++;
    run_input(&fibers[M_input]);
    visits[M_fall]++;
    run_fall(&fibers[M_fall]);
    mx = fminf(383,
               fmaxf(17, mx + (motor[F_move] + motor[F_dash]) * (.3125f / 60)));
    my += velocity * motor[F_maxSpeedY] * (.3125f / 60);
    if (my >= 198) {
      my = 198;
      velocity = 0;
      ground = 1;
      motor[F_state_17695] = motor[F_state_17721] = 0;
      parrying = 0;
    }
    if (my < 18) {
      my = 18;
      velocity = 0;
      motor[F_state_17695] = 2;
    }
    lastButtons = heldButtons;
  }
  px = lroundf(mx);
  py = lroundf(my);
  running = motor[F_move] != 0;
  dash = run_dashing(&fibers[M_dashing])
             ? clamp(6 - ticks(motor[F_timer_17709]) * 6 /
                             ticks(motor[F_dashTime]),
                     1, 6)
             : 0;
  rest = motor[F_state_17707] != 0;
}

#include "cuphead_object_arena.h"

extern void BUFFERINPUT(unsigned char *, uint32_t);
extern void CLEARBUFFEREDINPUT(unsigned char *);
extern uint32_t HASBUFFEREDINPUT(unsigned char *, uint32_t);
extern void ONHITCEILING(unsigned char *);
extern void SET_Y(unsigned char *, float);
extern float GET_Y(unsigned char *);

#define CHECK(condition) do { if (!(condition)) return __LINE__; } while (0)

static void write32(unsigned char *p, uint32_t value)
{
    for (unsigned i = 0; i < 4; ++i)
        p[i] = (unsigned char)(value >> (i * 8));
}

int main(void)
{
    _Alignas(8) unsigned char arena[1024];
    CHECK(cup_rt_bind_arena(arena, sizeof(arena)));
    unsigned char *motor = cup_rt_new(MOTOR_TAG, 24);
    unsigned char *jump = cup_rt_new(JUMP_TAG, 4);
    unsigned char *velocity = cup_rt_new(VELOCITY_TAG, 4);
    unsigned char *directions = cup_rt_new(DIRECTIONS_TAG, 8);
    unsigned char *left = cup_rt_new(HIT_TAG, 4);
    unsigned char *right = cup_rt_new(HIT_TAG, 4);
    CHECK(motor && jump && velocity && directions && left && right);
    CHECK(cup_rt_store_ref(motor+8, jump, JUMP_TAG));
    CHECK(cup_rt_store_ref(motor+12, velocity, VELOCITY_TAG));
    CHECK(cup_rt_store_ref(motor+16, directions, DIRECTIONS_TAG));
    CHECK(cup_rt_store_ref(directions, left, HIT_TAG));
    CHECK(cup_rt_store_ref(directions+4, right, HIT_TAG));
    motor[20] = 0xa5;
    BUFFERINPUT(motor, 0); /* original jump input enum */
    CHECK(HASBUFFEREDINPUT(motor, 0) && !HASBUFFEREDINPUT(motor, 1));
    CLEARBUFFEREDINPUT(motor);
    CHECK(!HASBUFFEREDINPUT(motor, 0));
    write32(motor+4, 0x3e09374bu); /* preceding binary32 value before expiry */
    CHECK(HASBUFFEREDINPUT(motor, 0));
    write32(motor+4, 0x7fc00000u);
    CHECK(!HASBUFFEREDINPUT(motor, 0)); /* ordered comparison rejects NaN */
    SET_Y(velocity, -12.0f);
    CHECK(GET_Y(velocity) == -10.0f);
    SET_Y(velocity, 3.0f);
    CHECK(GET_Y(velocity) == 1.0f);
    SET_Y(velocity, 0.75f);
    jump[0] = 1;
    ONHITCEILING(motor);
    CHECK(GET_Y(velocity) == 0.75f && left[0] == 0 && right[0] == 0);
    jump[0] = 0;
    ONHITCEILING(motor);
    CHECK(GET_Y(velocity) == 0.0f && left[0] == 1 && right[0] == 1 && motor[20] == 0xa5);
    return 0;
}

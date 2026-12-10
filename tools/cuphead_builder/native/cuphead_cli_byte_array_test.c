#include "cuphead_cli_byte_array.h"
#include "cuphead_object_arena.h"

static _Alignas(8) unsigned char arena[512], replacement[128];
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
#define TAG (CUP_RT_CLI_BYTE_ARRAY_TAG_BASE + 2u)

int main(void)
{
    uint32_t word = 0xfeedfaceu, payload = 0;
    CHECK(cup_rt_bind_arena(arena, sizeof arena));
    CHECK(!cup_rt_new_cli_byte_array(0x02e00001u, 1));
    CHECK(!cup_rt_new_cli_byte_array(TAG, UINT32_MAX));
    CHECK(!cup_rt_new_cli_byte_array(TAG, INT32_MAX));

    unsigned char *empty = cup_rt_new_cli_byte_array(TAG, 0);
    CHECK(empty && cup_rt_matches_payload(empty, TAG, 4));
    CHECK(!cup_rt_load_cli_byte_element(empty, TAG, 0, &word) && word == 0xfeedfaceu);
    CHECK(!cup_rt_store_cli_byte_element(empty, TAG, 0, 1));
    unsigned char *a = cup_rt_new_cli_byte_array(TAG, 3);
    CHECK(a && cup_rt_read_payload_size(a, TAG, &payload) && payload == 7);
    CHECK(cup_rt_load_cli_byte_element(a, TAG, 1, &word) && word == 0);
    CHECK(cup_rt_store_cli_byte_element(a, TAG, 1, 0x12345680u));
    CHECK(cup_rt_load_cli_byte_element(a, TAG, 1, &word) && word == 0x80);
    CHECK(cup_rt_store_cli_byte_element(a, TAG, 2, UINT32_MAX));
    CHECK(cup_rt_load_cli_byte_element(a, TAG, 2, &word) && word == 0xff);
    CHECK(a[4] == 0 && a[5] == 0x80 && a[6] == 0xff);
    CHECK(!cup_rt_load_cli_byte_element(a, TAG, 3, &word) && word == 0xff);
    CHECK(!cup_rt_load_cli_byte_element(a, TAG, UINT32_MAX, &word) && word == 0xff);
    CHECK(!cup_rt_load_cli_byte_element(a, TAG, 0, 0));
    CHECK(!cup_rt_store_cli_byte_element(a, TAG + 1, 1, 0) && a[5] == 0x80);

    /* A short object or forged count must not pass the header/payload checks. */
    unsigned char *short_payload = cup_rt_new(TAG, 1);
    CHECK(short_payload && !cup_rt_load_cli_byte_element(short_payload, TAG, 0, &word));
    a[0] = 4;
    CHECK(!cup_rt_load_cli_byte_element(a, TAG, 0, &word) && word == 0xff);
    a[0] = 3;

    /* Plausible fake tag/length inside a real payload is not a live allocation. */
    unsigned char *fake = cup_rt_new(0x02000001u, 24);
    CHECK(fake);
    fake[0] = (unsigned char)TAG;
    fake[1] = (unsigned char)(TAG >> 8);
    fake[2] = (unsigned char)(TAG >> 16);
    fake[3] = (unsigned char)(TAG >> 24);
    fake[4] = 5;
    fake[8] = 1;
    CHECK(!cup_rt_read_payload_size(fake + 8, TAG, &payload) && payload == 7);
    CHECK(!cup_rt_load_cli_byte_element(fake + 8, TAG, 0, &word) && word == 0xff);
    CHECK(!cup_rt_store_cli_byte_element(0, TAG, 0, 1));

    CHECK(cup_rt_bind_arena(replacement, sizeof replacement));
    CHECK(!cup_rt_load_cli_byte_element(a, TAG, 0, &word) && word == 0xff);
    CHECK(!cup_rt_store_cli_byte_element(a, TAG, 0, 1));
    CHECK(cup_rt_new_cli_byte_array(TAG, 1));
    return 0;
}

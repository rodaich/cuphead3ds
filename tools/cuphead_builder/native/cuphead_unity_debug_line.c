#include "cuphead_unity_debug_line.h"
#include "cuphead_object_arena.h"

static CupDebugLineSink output;
static void *output_context;
static uint32_t output_generation;
static unsigned delivering;

int cup_u_bind_debug_line_sink(CupDebugLineSink sink, void *context)
{
    uint32_t generation=cup_rt_generation();
    if (delivering || (sink ? !generation : context!=0))
        return 0;
    output=sink;
    output_context=context;
    output_generation=sink ? generation : 0;
    return 1;
}

int cup_u_debug_draw_line(const uint32_t start[3], const uint32_t end[3],
                           const uint32_t rgba[4], uint32_t duration_bits,
                           uint32_t depth_test)
{
    if (!output || delivering || output_generation!=cup_rt_generation() ||
        !start || !end || !rgba || depth_test>1)
        return 0;
    CupDebugLine line;
    for (unsigned i=0; i<3; ++i) {
        line.start[i]=start[i];
        line.end[i]=end[i];
    }
    for (unsigned i=0; i<4; ++i)
        line.rgba[i]=rgba[i];
    line.duration_bits=duration_bits;
    line.depth_test=depth_test;
    delivering=1;
    int accepted=output(&line,output_context);
    delivering=0;
    return accepted==1 && output_generation==cup_rt_generation();
}

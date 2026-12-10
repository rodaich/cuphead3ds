#include "cuphead_boundary_sweep.h"

int main(void)
{
    CupBoundaryInterval2D surface = {{4, -2}, {6, 2}};
    CupBoxCastQuery query = {{
        0,0,0x40000000,0x40000000,0,0x3f800000,0,0x7f800000}, 1u << 20};
    CupBoundarySweepWitness out;
    if (!cup_boundary_sweep_classify(&query,&surface,&out) ||
        out.kind != CUP_BOUNDARY_SWEEP_FACE || out.distance != 3 ||
        out.normal_xy[0] != -1 || out.normal_xy[1] != 0)
        return 1;
    query.words[7]=0x40400000; /* Finite limit exactly at the boundary. */
    if (!cup_boundary_sweep_classify(&query,&surface,&out) || out.kind != CUP_BOUNDARY_SWEEP_AMBIGUOUS)
        return 2;
    query.words[7]=0x40000000;
    if (!cup_boundary_sweep_classify(&query,&surface,&out) || out.kind != CUP_BOUNDARY_SWEEP_SEPARATED)
        return 3;
    query.words[7]=0x7f800000;
    query.words[1]=0x40400000; /* Grazing on the transverse edge. */
    if (!cup_boundary_sweep_classify(&query,&surface,&out) || out.kind != CUP_BOUNDARY_SWEEP_AMBIGUOUS)
        return 4;
    query.words[1]=0x40800000;
    if (!cup_boundary_sweep_classify(&query,&surface,&out) || out.kind != CUP_BOUNDARY_SWEEP_SEPARATED)
        return 5;
    query.words[1]=0;
    query.words[0]=0x40a00000; /* Starts within the expanded interval. */
    if (!cup_boundary_sweep_classify(&query,&surface,&out) || out.kind != CUP_BOUNDARY_SWEEP_AMBIGUOUS)
        return 6;
    query.words[0]=0x41000000;
    query.words[5]=0xbf800000;
    if (!cup_boundary_sweep_classify(&query,&surface,&out) ||
        out.kind != CUP_BOUNDARY_SWEEP_FACE || out.distance != 1 || out.normal_xy[0] != 1)
        return 7;
    query.words[5]=0;
    query.words[6]=0xbf800000;
    query.words[0]=0x40a00000;
    query.words[1]=0x40a00000;
    if (!cup_boundary_sweep_classify(&query,&surface,&out) ||
        out.kind != CUP_BOUNDARY_SWEEP_FACE || out.distance != 2 ||
        out.normal_xy[0] != 0 || out.normal_xy[1] != 1)
        return 8;
    query.words[4]=0x3f800000;
    if (cup_boundary_sweep_classify(&query,&surface,&out) ||
        out.kind != CUP_BOUNDARY_SWEEP_FACE || out.distance != 2)
        return 9;
    query.words[4]=0x80000000;
    query.words[2]=0x7fc00000;
    if (cup_boundary_sweep_classify(&query,&surface,&out) || out.distance != 2)
        return 10;
    query.words[2]=0x40000000;
    query.words[5]=0x3f800000;
    if (cup_boundary_sweep_classify(&query,&surface,&out) || out.distance != 2)
        return 11;
    query.words[5]=0;
    surface.min_xy[0]=surface.max_xy[0];
    if (cup_boundary_sweep_classify(&query,&surface,&out) || out.distance != 2)
        return 12;
    return 0;
}

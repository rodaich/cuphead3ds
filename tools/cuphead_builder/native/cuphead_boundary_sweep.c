#include "cuphead_boundary_sweep.h"
#include <float.h>

static double f32(uint32_t bits)
{
    union { uint32_t bits; float value; } u = { bits };
    return u.value;
}

static int finite32(uint32_t bits)
{
    return (bits & UINT32_C(0x7f800000)) != UINT32_C(0x7f800000);
}

static int finite64(double d)
{
    return d <= DBL_MAX && d >= -DBL_MAX;
}

static double magnitude(double value)
{
    return value < 0 ? -value : value;
}

static double max(double a, double b)
{
    return a > b ? a : b;
}

static int near(double d, double error)
{
    return magnitude(d) <= error;
}

int cup_boundary_sweep_classify(const CupBoxCastQuery *query,
                               const CupBoundaryInterval2D *surface,
                               CupBoundarySweepWitness *out)
{
    CupBoundarySweepWitness next = { 0, {0, 0}, CUP_BOUNDARY_SWEEP_AMBIGUOUS };
    if (!query || !surface || !out)
        return 0;

    const uint32_t *w = query->words;
    for (unsigned i = 0; i < 7; ++i)
        if (!finite32(w[i]))
            return 0;
    const int unbounded = w[7] == UINT32_C(0x7f800000);
    if (!unbounded && (!finite32(w[7]) || f32(w[7]) < 0))
        return 0;
    if (f32(w[4]) != 0)
        return 0;

    const double direction[2] = { f32(w[5]), f32(w[6]) };
    const unsigned axis = direction[0] == 0 ? 1u : 0u;
    const unsigned transverse = 1u - axis;
    if (magnitude(direction[axis]) != 1 || direction[transverse] != 0)
        return 0;

    double lo[2], hi[2], error[2];
    for (unsigned i = 0; i < 2; ++i) {
        const double a = surface->min_xy[i], b = surface->max_xy[i];
        const double origin = f32(w[i]), half = f32(w[i+2]) * 0.5;
        if (!finite64(a) || !finite64(b) || !(a < b) || !(half > 0))
            return 0;

        /* Minkowski expansion in coordinates relative to the cast's center.
         * Track a deliberately conservative binary64 error allowance over
         * both arithmetic steps; tiny gaps near either bound stay unknown. */
        lo[i] = (a - origin) - half;
        hi[i] = (b - origin) + half;
        if (!finite64(lo[i]) || !finite64(hi[i]))
            return 0;
        const double scale = max(max(magnitude(a), magnitude(b)), max(magnitude(origin), half));
        error[i] = scale * (8.0 * DBL_EPSILON) + DBL_MIN;
    }

    const int forward = direction[axis] > 0;
    const double entry = forward ? lo[axis] : -hi[axis];
    const double exit = forward ? hi[axis] : -lo[axis];
    const double limit = unbounded ? 0 : f32(w[7]);
    const double margin = unbounded ? 0 : error[axis] + magnitude(limit) * (4.0 * DBL_EPSILON);
    /* Taking a sufficiently separated axis first is safe even if another
     * axis would be tangent or intersect at the starting location. */
    if (lo[transverse] > error[transverse] || hi[transverse] < -error[transverse] ||
        exit < -error[axis] || (!unbounded && entry - limit > margin)) {
        next.kind = CUP_BOUNDARY_SWEEP_SEPARATED;
    } else if (!near(lo[transverse], error[transverse]) &&
               !near(hi[transverse], error[transverse]) &&
               entry > error[axis] && (unbounded || limit - entry > margin)) {
        next.kind = CUP_BOUNDARY_SWEEP_FACE;
        next.distance = entry;
        next.normal_xy[axis] = forward ? -1 : 1;
    }
    *out = next;
    return 1;
}

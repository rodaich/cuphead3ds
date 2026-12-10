"""Compile explicitly assigned Nintendo buttons using the original action IDs."""
from dataclasses import dataclass, field


KEYS=frozenset({
    "A","B","X","Y","L","R","ZL","ZR","START","SELECT",
    "DUP","DDOWN","DLEFT","DRIGHT",
})


class DigitalProfileError(ValueError):
    pass


def need(ok,why):
    if not ok:
        raise DigitalProfileError(why)


@dataclass(frozen=True,repr=False)
class DigitalProfile:
    rows: tuple=field(repr=False)


def compile_profile(original, mapping, required):
    """Do not invent a physical key or omit a required original action.

    required is the known direct-digital scope for the current port build.
    Analog actions, context changes and original remapping stay separate.
    Multiple original actions may intentionally share one physical key.
    """
    need(type(original) is tuple and len(original)<=64 and
         all(type(row) is tuple and len(row)==2 and type(row[0]) is str and
             row[0].isascii() and row[0].isidentifier() and type(row[1]) is int and
             -(1<<31)<=row[1]<1<<31 for row in original),
         "digital_profile_bad_original_actions")
    declared=dict(original)
    need(len(declared)==len(original),"digital_profile_duplicate_original_name")
    need(type(required) is tuple and 0<len(required)<=64 and all(type(s) is str for s in required)
         and len(set(required))==len(required) and set(required)<=declared.keys() and
         type(mapping) is dict and set(mapping)==set(required),
         "digital_profile_incomplete_explicit_assignment")
    need(all(type(key) is str and key in KEYS for key in mapping.values()),
         "digital_profile_unsupported_physical_button")
    rows=tuple(sorted((declared[name]&0xffffffff,key) for name,key in mapping.items()))
    need(len({r[0] for r in rows})==len(rows),"digital_profile_duplicate_action_id")
    return DigitalProfile(rows)


def emit(profile):
    need(type(profile) is DigitalProfile and profile.rows and len(profile.rows)<=64 and
         all(type(row) is tuple and len(row)==2 and type(row[0]) is int and 0<=row[0]<1<<32 and
             type(row[1]) is str and row[1] in KEYS for row in profile.rows) and
         all(a[0]<b[0] for a,b in zip(profile.rows,profile.rows[1:])),
         "digital_profile_unverified_native_input")
    codes=",".join(f"0x{action:08x}u" for action,_ in profile.rows)
    values=",\n".join(f"    {{0x{action:08x}u,KEY_{key}}}" for action,key in profile.rows)
    return f'''/* Private builder-generated assignments; no original controller map is assumed. */
#include "cuphead_3ds_rewired_digital.h"
#include <3ds/types.h>
#include <3ds/services/hid.h>
static const uint32_t cup_profile_action_ids[] = {{{codes}}};
static const Cup3dsDigitalAction cup_profile_digital_map[] = {{
{values}
}};
enum {{ CUP_PROFILE_ACTION_COUNT = {len(profile.rows)} }};
'''

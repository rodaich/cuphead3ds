"""Emit a private link pin for the whole original shader and its ordered stages."""
import re


def emit(shader_sha256, passes, *, blur=False):
    if len(passes)!=(4 if blur else 3) or any(len(p.get(stage,()))!=1
                            for p in passes for stage in ("progVertex","progFragment")):
        raise ValueError("opening_fx_identity_variant")
    def digest(value):
        if not isinstance(value,str) or not re.fullmatch("[a-f0-9]{64}",value) or not int(value,16):
            raise ValueError("opening_fx_identity_digest")
        return "{"+",".join(f"0x{byte:02x}u" for byte in bytes.fromhex(value))+"}"
    shader=digest(shader_sha256)
    vertices=[digest(p["progVertex"][0]["shader_sha256"]) for p in passes]
    fragments=[digest(p["progFragment"][0]["shader_sha256"]) for p in passes]
    declaration=("CupOpeningBlurShaderIdentity cup_original_opening_blur_shader_identity" if blur else
                 "CupOpeningFxShaderIdentity cup_original_opening_shader_identity")
    return ('#include "cuphead_opening_fx_material_owner.h"\n'
            f'const {declaration}={{'+
            shader+",{"+",".join(vertices)+"},{"+",".join(fragments)+"}};\n").encode("ascii")

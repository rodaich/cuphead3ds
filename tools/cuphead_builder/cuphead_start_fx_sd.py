"""Stage the private opening BC3 archive at the SDK's exact SD path."""
import hashlib
import os
from pathlib import Path
import shutil
import stat

from .cuphead_start_fx_order import emit_plan
from .cuphead_start_fx_payload import emit_payload_catalog
from .cuphead_start_fx_sampler_source import emit_sampler_catalog

SD_RELATIVE="3ds/cuphead3ds/opening-screen-fx.bc3"
NATIVE_NAME="opening-screen-fx.private.c"


def need(value):
    if not value:
        raise ValueError("opening_sd_package_unverified")


def stage_opening_sd(output,archive,source,order,raw_catalog,bc3):
    """No install files, executable, or receipt are published by this helper."""
    plan=emit_plan(source,order)
    data=emit_payload_catalog(bc3,bc3=True)
    emit_payload_catalog(raw_catalog)  # validate the authenticated source catalog shape too
    samplers=emit_sampler_catalog(raw_catalog)
    need(raw_catalog["bundle_sha256"]==bc3["bundle_sha256"]==source["bundle_sha"] and
         len(raw_catalog["rows"])==len(bc3["rows"])==len(order))
    dims={tuple(r[4:]):r[1:4] for r in source["textures"]}
    for key,row in zip(order,bc3["rows"]):
        w,h,count=dims[key]
        need(0<w<=4096 and 0<h<=4096 and 0<count<=max(w,h).bit_length())
        lengths=[((max(1,w>>i)+3)//4)*((max(1,h>>i)+3)//4)*16 for i in range(count)]
        need(row["bytes"]==sum(lengths) and row["base_bytes"]==lengths[0])
    entry=(
        '#include "cuphead_start_fx_file_3ds.h"\n'
        'int cup_original_screen_fx_sd_open(CupStartFxFile3ds *file,uint32_t generation,\n'
        '    unsigned char **wrappers,uint32_t capacity,CupStartFxTextureInput *out)\n'
        '{\n'
        f'    return cup_start_fx_file_3ds_open(file,generation,"/{SD_RELATIVE}",\n'
        '        &cup_original_screen_fx_textures,&cup_original_screen_fx_bc3,wrappers,capacity,out);\n'
        '}\n'
    )
    output=Path(output)
    archive=Path(archive)
    need(not archive.is_symlink())
    flags=os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0)
    with os.fdopen(os.open(archive,flags),"rb") as src:
        initial=os.fstat(src.fileno())
        need(stat.S_ISREG(initial.st_mode) and initial.st_size==bc3["bytes"])
        output.mkdir(mode=0o700)
        try:
            sidecar=output/"sd"/SD_RELATIVE
            sidecar.parent.mkdir(mode=0o700,parents=True)
            with os.fdopen(os.open(sidecar,os.O_WRONLY|os.O_CREAT|os.O_EXCL|
                                  getattr(os,"O_BINARY",0),0o600),"wb") as dst:
                for row in bc3["rows"]:
                    hashed=hashlib.sha256()
                    remaining=row["bytes"]
                    while remaining:
                        chunk=src.read(min(remaining,1<<20))
                        need(bool(chunk) and dst.write(chunk)==len(chunk))
                        remaining-=len(chunk)
                        hashed.update(chunk)
                    need(hashed.hexdigest()==row["sha256"])
                end=os.fstat(src.fileno())
                need(not src.read(1) and (initial.st_ino,initial.st_size,initial.st_mtime_ns,initial.st_ctime_ns)==
                     (end.st_ino,end.st_size,end.st_mtime_ns,end.st_ctime_ns))
            generated=output/NATIVE_NAME
            with os.fdopen(os.open(generated,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as dst:
                c=(plan+data+samplers+entry).encode("ascii")
                need(dst.write(c)==len(c))
        except BaseException:
            shutil.rmtree(output)
            raise
    return sidecar,generated

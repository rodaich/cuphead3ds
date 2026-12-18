"""Stage the private opening BC3 archive at the SDK's exact SD path."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat

from .cuphead_start_fx_order import emit_plan
from .cuphead_start_fx_payload import emit_payload_catalog
from .cuphead_start_fx_sampler_source import emit_sampler_catalog

SD_RELATIVE="3ds/cuphead3ds/opening-screen-fx.bc3"
NATIVE_NAME="opening-screen-fx.private.c"
MIP_INDEX_NAME="opening-screen-fx-mips.private.json"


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
    layout=[]
    for key,row in zip(order,bc3["rows"]):
        w,h,count=dims[key]
        need(0<w<=4096 and 0<h<=4096 and 0<count<=max(w,h).bit_length())
        lengths=[((max(1,w>>i)+3)//4)*((max(1,h>>i)+3)//4)*16 for i in range(count)]
        need(row["bytes"]==sum(lengths) and row["base_bytes"]==lengths[0])
        layout.append((w,h,lengths))
    entry=(
        '#include "cuphead_start_fx_file_3ds.h"\n'
        'int cup_original_screen_fx_sd_open(CupStartFxFile3ds *file,uint32_t generation,\n'
        '    unsigned char **wrappers,uint32_t capacity,CupStartFxTextureInput *out)\n'
        '{\n'
        f'    return cup_start_fx_file_3ds_open(file,generation,"/{SD_RELATIVE}",\n'
        '        &cup_original_screen_fx_textures,&cup_original_screen_fx_bc3,wrappers,capacity,out);\n'
        '}\n'
        'int cup_original_screen_fx_sd_mount(CupStartFxFile3ds *file,uint32_t generation,\n'
        '    unsigned char **wrappers,uint32_t capacity,CupStartFxTextureCache *cache,\n'
        '    CupOpeningFxViews *views,CupBootStartServices *boot)\n'
        '{\n'
        '    CupStartFxTextureInput input={0};\n'
        '    if (!cup_original_screen_fx_sd_open(file,generation,wrappers,capacity,&input)) return 0;\n'
        '    if (cup_start_fx_file_3ds_mount_scene(file,cache,views,boot)) return 1;\n'
        '    (void)cup_start_fx_file_3ds_close(file);\n'
        '    return 0;\n'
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
                mip_rows=[]
                for i,(row,(w,h,lengths)) in enumerate(zip(bc3["rows"],layout,strict=True)):
                    hashed=hashlib.sha256()
                    mip_hashes=[]
                    for length in lengths:
                        level=hashlib.sha256()
                        remaining=length
                        while remaining:
                            chunk=src.read(min(remaining,1<<20))
                            need(bool(chunk) and dst.write(chunk)==len(chunk))
                            remaining-=len(chunk)
                            level.update(chunk)
                            hashed.update(chunk)
                        mip_hashes.append(level.hexdigest())
                    need(hashed.hexdigest()==row["sha256"])
                    mip_rows.append(dict(row=i,width=w,height=h,offset=row["offset"],
                                         bytes=row["bytes"],sha256=row["sha256"],mips=mip_hashes))
                end=os.fstat(src.fileno())
                need(not src.read(1) and (initial.st_ino,initial.st_size,initial.st_mtime_ns,initial.st_ctime_ns)==
                     (end.st_ino,end.st_size,end.st_mtime_ns,end.st_ctime_ns))
            generated=output/NATIVE_NAME
            with os.fdopen(os.open(generated,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as dst:
                c=(plan+data+samplers+entry).encode("ascii")
                need(dst.write(c)==len(c))
            # Private build evidence, deliberately outside the SD output.
            with os.fdopen(os.open(output/MIP_INDEX_NAME,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),
                           "w",encoding="ascii") as dst:
                json.dump(dict(schema="cuphead-opening-bc3-mips-v1",bundle_sha256=bc3["bundle_sha256"],
                               bytes=bc3["bytes"],rows=mip_rows),dst)
        except BaseException:
            shutil.rmtree(output)
            raise
    return sidecar,generated

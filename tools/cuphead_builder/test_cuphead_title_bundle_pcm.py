"""Independent serialized AudioClip plus exact companion in a synthetic UnityFS."""
from hashlib import sha256
import json
import os
import shutil
import subprocess
from pathlib import Path
import struct
import tempfile
import unittest

from tools.cuphead_builder.cuphead_audio_pcm import AudioPCMError, PCM16
from tools.cuphead_builder.cuphead_title_bundle_routes import emit_native
from tools.cuphead_builder.cuphead_title_bundle_pcm import extract_clip, pack_music
from tools.cuphead_builder.test_cuphead_audio_pcm import wav
from tools.cuphead_builder.test_cuphead_bundle_texture_payload import CAB, VERSION, unityfs


def typetree_clip_payload(resource,nbytes,offset=3):
    from UnityPy.helpers.Tpk import get_typetree_node
    from UnityPy.helpers.TypeTreeHelper import write_typetree
    from UnityPy.helpers.UnityVersion import UnityVersion
    from UnityPy.streams import EndianBinaryWriter

    payload=EndianBinaryWriter(endian="<")
    write_typetree(dict(m_Name="fixture",m_LoadType=2,m_Channels=2,m_Frequency=44100,
                       m_BitsPerSample=16,m_Length=2/44100,m_IsTrackerFormat=False,m_Ambisonic=False,
                       m_SubsoundIndex=0,m_PreloadAudioData=True,m_LoadInBackground=False,m_Legacy3D=False,
                       m_Resource=dict(m_Source=resource,m_Offset=offset,m_Size=nbytes),m_CompressionFormat=0),
                   get_typetree_node(83,UnityVersion.from_str(VERSION)),payload)
    return payload.bytes


def clip_file(resource,nbytes):
    return serialized_clip(typetree_clip_payload(resource,nbytes),-7)


def native_fixture_payload():
    def aligned_string(s):
        return struct.pack("<I",len(s))+s+bytes((-len(s))%4)
    return (aligned_string(b"fixture")+struct.pack("<iiiif??2xi???x",2,2,44100,16,2/44100,
            False,False,0,True,False,False)+aligned_string(b"archive:/fixture.resource")+
            struct.pack("<QQi",0x100000003,509,0))


def serialized_clip(payload,pid):
    meta=VERSION.encode()+b"\0"+struct.pack("<IBIIBh",19,0,1,83,0,-1)+bytes(16)+struct.pack("<I",1)
    meta+=bytes((-len(meta))%4)+struct.pack("<qIII",pid,0,len(payload),0)+bytes(9)
    offset=(20+len(meta)+15)&~15
    return struct.pack(">4I",len(meta),offset+len(payload),17,offset)+bytes(4)+meta+bytes(offset-20-len(meta))+payload


class TitleBundlePCMTests(unittest.TestCase):
    def test_native_fixture_agrees_with_unity_2017_4_class_tree(self):
        try:
            import UnityPy  # noqa: F401
        except ImportError:
            self.skipTest("UnityPy unavailable")
        self.assertEqual(native_fixture_payload(),
                         typetree_clip_payload("archive:/fixture.resource",509,0x100000003))

    def test_existing_pcm_decoder_reads_only_original_named_bundle_resource(self):
        try:
            import UnityPy # noqa: F401
        except ImportError:
            self.skipTest("UnityPy unavailable")
        pcm=struct.pack("<4h",200,-200,123,-321)
        wire=wav(pcm,2)
        resource=CAB+".resource"
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            path=root/"music_fixture"

            def write(source):
                package=unityfs([(CAB,clip_file(source,len(wire))),(resource,b"pad"+wire+b"end")])
                path.write_bytes(package)
                return dict(bundle=path.name,bytes=len(package),sha256=sha256(package).hexdigest(),
                            kind="AudioClip",cab=CAB,path_id=-7,key="fixture",location=1)

            row=write(f"archive:/{CAB}/{resource}")
            result=extract_clip(root,row)
            self.assertEqual((result.rate,result.channels,result.frames,result.data),(44100,2,2,pcm))
            directory=root/"private"
            self.assertEqual(pack_music(root,[row],directory),1)
            receipt=json.loads((directory/"music.json").read_text())
            self.assertEqual(receipt["entries"][0]["bundle_sha256"],row["sha256"])
            self.assertEqual(receipt["schema"],"cuphead-title-pcm16-v2")
            self.assertEqual(receipt["entries"][0]["block_count"],1)
            self.assertEqual((directory/"music-0000.pcm16").read_bytes(),pcm)
            with self.assertRaises(AudioPCMError):
                extract_clip(root,dict(row,path_id=-8))
            with self.assertRaises(AudioPCMError):
                extract_clip(root,dict(row,sha256="0"*64))
            bad=write(f"archive:/wrong/{resource}")
            with self.assertRaises(ValueError):
                pack_music(root,[bad],root/"failed")
            self.assertFalse((root/"failed").exists())

    @unittest.skipUnless(os.name!="nt" and shutil.which("cc"),"requires Unix C compiler")
    def test_title_catalogs_stream_selected_private_file_and_refuse_wrong_track(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp)
            directory=tmp/"private"
            rows=[dict(kind="AudioClip",cab=CAB,path_id=-i,key=f"clip_{i}",location=1,
                       bundle=f"music_clip_{i}",bytes=100+i,sha256=f"{i:064x}")
                  for i in (1,2)]
            for row in rows:
                packet=unityfs([(CAB,serialized_clip(native_fixture_payload(),row["path_id"]))])
                (tmp/row["bundle"]).write_bytes(packet)
                row.update(bytes=len(packet),sha256=sha256(packet).hexdigest())
            def decode(_,row):
                return PCM16(44100,2,4097,(b"ABCD" if row is rows[0] else b"EFGH")*4097)
            self.assertEqual(pack_music(tmp,rows,directory,decode),2)
            native=Path(__file__).with_name("native")
            platform=Path(__file__).with_name("platform")
            (tmp/"bundle-sources.c").write_bytes(emit_native((
                {"loader":0x020003b2,"rows":[]},{"loader":0x020003af,"rows":rows})))
            extra=[]
            assembly=os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY")
            if assembly:
                from . import cuphead_title_audio_cache, cuphead_title_audio_completion, cuphead_title_audio_operations, cuphead_title_audio_iterator
                from . import cuphead_boot_asset_loader
                for unit in (cuphead_boot_asset_loader, cuphead_title_audio_cache,cuphead_title_audio_completion,cuphead_title_audio_operations,cuphead_title_audio_iterator):
                    path=tmp/(unit.__name__.split(".")[-1]+".c")
                    source=unit.source(assembly)
                    path.write_bytes(source if isinstance(source,bytes) else source.encode("ascii"))
                    extra.append(str(path))
                extra+=["-DCUP_TEST_FINISH",str(platform/"cuphead_title_audio_finish.c"),
                        str(platform/"cuphead_title_bundle_request.c"),str(platform/"cuphead_title_audio_sd_queue.c"),str(platform/"cuphead_title_music_preload.c"),
                        str(platform/"cuphead_device_title_music_3ds.c"),
                        str(native/"cuphead_title_preload_names.c"),str(native/"cuphead_managed_string.c")]
            test=tmp/"test.c"
            test.write_text(r"""
#include "cuphead_title_music_play_3ds.h"
#include "cuphead_title_audio_clip_bank.h"
#include "cuphead_unity_objects.h"
const CupTitleAudioClipType cup_original_title_audio_clip_type={0x01000048,0x02000101,0x02000202,83};
#include "cuphead_object_arena.h"
#include <string.h>
extern const CupStagePcmDiskCatalog cup_title_music_0000_pcm_catalog,cup_title_music_0001_pcm_catalog;
static unsigned calls,opens,close_busy,submit_busy,submit_attempts;
static _Alignas(8) unsigned char arena[8192];
static unsigned char scratch[16384];
CupNdspPcm16Result cup_ndsp_pcm16_open(uint32_t ch,uint32_t rate,uint32_t n,uint32_t max,uint32_t *token) {
    if (ch!=3 || rate!=44100 || n!=2 || max!=4096) return CUP_NDSP_PCM16_INVALID;
    ++opens;*token=5;return CUP_NDSP_PCM16_OK;
}
CupNdspPcm16Result cup_ndsp_pcm16_submit(uint32_t token,const void *data,uint32_t bytes,uint32_t frames) {
    if (token!=5 || (frames!=4096 && frames!=1) || bytes!=frames*4 ||
        memcmp(data,"EFGH",4)) return CUP_NDSP_PCM16_INVALID;
    ++submit_attempts;
    if (submit_busy) { --submit_busy;return CUP_NDSP_PCM16_BUSY; }
    ++calls;return CUP_NDSP_PCM16_OK;
}
CupNdspPcm16Result cup_ndsp_pcm16_close(uint32_t token) {
    if (token!=5) return CUP_NDSP_PCM16_INVALID;
    if (close_busy) { --close_busy;return CUP_NDSP_PCM16_BUSY; }
    return CUP_NDSP_PCM16_OK;
}
typedef struct {
    CupTitleMusicPrepared *prepared;
    const CupTitleBundleRequest *request;
    const CupTitleMusicWorkspaces *work;
    const char *directory;
    unsigned calls,reject;
} ClipProbe;

static int stage_clip(void *context,const CupTitleBundleRow *row,const CupTitleCabObject *object,
    CupTitleBundleReadObject read,void *reader)
{
    static const char source[]="archive:/fixture.resource";
    ClipProbe *p=context;
    CupTitleAudioClipFields fields;
    char bytes[sizeof source-1u],name[7];
    unsigned char unchanged=0x7eu;
    if (row!=p->request->row || object->class_id!=83u || object->path_id_bits!=UINT64_MAX-1u ||
        !cup_title_music_read_clip_fields(object,read,reader,&fields) ||
        fields.name_bytes!=sizeof name || fields.source_bytes!=sizeof bytes ||
        fields.load_type!=2u || fields.channels!=2u || fields.rate!=44100u || fields.bits_per_sample!=16u ||
        fields.length_binary32!=UINT32_C(0x383e37c6) || fields.subsound_index || fields.compression_format ||
        fields.resource_offset!=UINT64_C(0x100000003) || fields.resource_size!=509u ||
        fields.tracker || fields.ambisonic || !fields.preload || fields.background || fields.legacy3d ||
        !read(reader,4,name,sizeof name) || memcmp(name,"fixture",sizeof name) ||
        !read(reader,fields.source_offset,bytes,sizeof bytes) || memcmp(bytes,source,sizeof bytes) ||
        read(reader,object->bytes,&unchanged,1u) || unchanged!=0x7eu ||
        cup_title_music_prepare(p->prepared,p->request,&cup_original_title_bundles,
            &cup_original_title_music_pcm,p->directory,p->work)!=CUP_NDSP_PCM16_INVALID ||
        p->prepared->owner || opens || calls)
        return 0;
    CupTitleCabObject bad=*object;
    --bad.bytes;
    fields.rate=13u;
    if (cup_title_music_read_clip_fields(&bad,read,reader,&fields) || fields.rate!=13u)
        return 0;
    ++p->calls;
    return p->reject?0:1;
}

typedef struct {
    const unsigned char *clip;
    const CupTitleBundleRow *source;
    unsigned live,calls;
} ClipAuthority;

static int attest(void *context,const unsigned char *clip,uint32_t g,uint32_t type,const CupTitleBundleRow *source)
{
    ClipAuthority *a=context;
    ++a->calls;
    return a->live && clip==a->clip && source==a->source && type==0x0200f123u && g==cup_rt_generation();
}

#ifdef CUP_TEST_FINISH
#include "cuphead_title_audio_finish.h"
#include "cuphead_title_audio_iterator.h"
#include "cuphead_title_audio_sd_queue.h"
#include "cuphead_title_music_preload.h"
#include "cuphead_device_title_music_3ds.h"
#include "cuphead_boot_asset_loader.h"
#include "cuphead_unity_create.h"
#include "cuphead_managed_string.h"

static const uint16_t scene[]={'t'},name0[]={'c','l','i','p','_','1'},name1[]={'c','l','i','p','_','2'};
static const CupAuthoredPreloadString tracks[]={{name0,6},{name1,6}};
static const CupTitlePreloadCatalog names_catalog={{scene,1},{{0x020003b2u,0,0,0},{0x020003afu,1,2,tracks}}};
typedef struct {
    CupTitleAudioClipBank *bank;
    CupTitleAudioCache *cache;
    CupTitleAudioOperations *pending;
    unsigned char *key,*option,*coroutine,*clip,*handler;
    unsigned calls;
} FinishProbe;
static int dispatch(void *context,unsigned char *handler,unsigned char *clip) {
    FinishProbe *p=context;
    unsigned char *cached=0,*operation=0;
    uint32_t found=0;
    if (p->calls++ || handler!=p->handler || clip!=p->clip ||
        !cup_aot_title_audio_cache_try_get(p->cache,p->cache->loader,p->key,&found,&cached) ||
        found!=1 || cached!=clip ||
        !cup_aot_title_audio_operation_get(p->pending,p->cache->loader,p->key,&operation) ||
        cup_title_audio_finish(p->bank,p->cache,p->pending,p->key,p->option,p->coroutine,clip,dispatch,p))
        return 0;
    return 1;
}
typedef struct {
    FinishProbe *finish;
    CupTitleAudioIterator *iterator;
    uint32_t counter,stage,waits,hit,fail;
} LoaderProbe;
static int counter_read(void *ctx,uint32_t *out) {
    LoaderProbe *p=ctx; *out=p->counter; return 1;
}
static int counter_write(void *ctx,uint32_t count) {
    LoaderProbe *p=ctx;
    if ((p->stage==0 && count==5) || (p->stage==9 && count==4)) {
        p->counter=count; ++p->stage; return 1;
    }
    return 0;
}
static int find_bundle(void *ctx,const unsigned char *key,uint32_t *found,uint32_t *bundle) {
    LoaderProbe *p=ctx;
    if (p->stage!=1 || key!=p->finish->key || p->counter!=5) return 0;
    p->stage=p->hit?4:2; *found=p->hit; *bundle=p->hit?42:0; return 1;
}
static int start_bundle(void *ctx,const unsigned char *key,uint32_t *child) {
    LoaderProbe *p=ctx;
    if (p->stage!=2 || key!=p->finish->key) return 0;
    p->stage=3; *child=41; return 1;
}
static int poll_loader(void *ctx,uint32_t kind,uint32_t h,uint32_t *ready) {
    LoaderProbe *p=ctx;
    if (cup_aot_title_audio_iterator_step(p->iterator,p->iterator->frame)!=CUP_TITLE_AUDIO_REJECT ||
        !((p->stage==3 && kind==CUP_TITLE_AWAIT_BUNDLE && h==41) ||
          (p->stage==5 && kind==CUP_TITLE_AWAIT_CLIP && h==43))) return 0;
    *ready=p->waits++%2;
    return 1;
}
static int read_bundle(void *ctx,const unsigned char *key,uint32_t child,uint32_t *bundle) {
    LoaderProbe *p=ctx;
    if (p->stage!=3 || p->waits!=2 || child!=41 || key!=p->finish->key) return 0;
    p->stage=4; *bundle=42; return 1;
}
static int start_clip(void *ctx,const unsigned char *key,uint32_t bundle,uint32_t *request) {
    LoaderProbe *p=ctx;
    if (p->stage!=4 || bundle!=42 || key!=p->finish->key) return 0;
    p->stage=5; *request=43; return 1;
}
static int read_clip(void *ctx,uint32_t req,unsigned char **clip) {
    LoaderProbe *p=ctx;
    if (p->stage!=5 || p->waits!=(p->hit?2u:4u) || req!=43) return 0;
    p->stage=7; *clip=p->fail?0:p->finish->clip; return 1;
}
static int finish_clip(void *ctx,unsigned char *key,unsigned char *option,unsigned char *co,unsigned char *clip) {
    LoaderProbe *p=ctx;
    FinishProbe *f=p->finish;
    if (p->stage!=7 || p->counter!=5 ||
        !cup_title_audio_finish(f->bank,f->cache,f->pending,key,option,co,clip,dispatch,f)) return 0;
    p->stage=8; return 1;
}
static int unload_policy(void *ctx,uint32_t *enabled) {
    LoaderProbe *p=ctx;
    if (p->stage!=8 || p->counter!=5) return 0;
    p->stage=9; *enabled=1; return 1;
}
static int run_iterator(FinishProbe *finish,uint32_t hit,uint32_t fail) {
    CupTitleAudioIterator it={0};
    LoaderProbe probe={finish,&it,4,0,0,hit,fail};
    const CupTitleAudioIteratorOps ops={&probe,counter_read,counter_write,find_bundle,start_bundle,
        poll_loader,read_bundle,start_clip,read_clip,finish_clip,unload_policy};
    if (!cup_aot_title_audio_iterator_bind(&it,&ops,finish->key,finish->option,finish->coroutine,0x02ffffd1u,1u))
        return 0;
    const uint32_t last=hit?3:5;
    for (uint32_t frame=1;frame<last;++frame) {
        if (cup_aot_title_audio_iterator_step(&it,frame)!=CUP_TITLE_AUDIO_WAIT) return 0;
        const uint32_t waits=probe.waits;
        if (cup_aot_title_audio_iterator_step(&it,frame)!=CUP_TITLE_AUDIO_WAIT || probe.waits!=waits)
            return 0;
    }
    const int result=fail?CUP_TITLE_AUDIO_FAILED:CUP_TITLE_AUDIO_DONE;
    return cup_aot_title_audio_iterator_step(&it,last)==result &&
        cup_aot_title_audio_iterator_step(&it,last+1)==result &&
        probe.stage==(fail?7u:10u) && probe.counter==(fail?5u:4u);
}
typedef struct { FinishProbe finish; uint32_t counter; unsigned policy,enabled,created; } SdProbe;
static int sd_read(void *ctx,uint32_t *out) {
    *out=((SdProbe *)ctx)->counter; return 1;
}
static int sd_write(void *ctx,uint32_t n) {
    if (n>2u) return 0;
    ((SdProbe *)ctx)->counter=n; return 1;
}
static int sd_native(void *ctx,uint32_t location,uint32_t *out) {
    SdProbe *p=ctx;
    if (location!=1u || p->counter!=2u || p->policy++) return 0;
    *out=1; return 1;
}
static int sd_unload(void *ctx,uint32_t *out) {
    SdProbe *p=ctx;
    if (p->counter!=1u || p->finish.calls!=1u || p->policy++!=1u) return 0;
    *out=1; return 1;
}
static int sd_dispatch(void *ctx,unsigned char *handler,unsigned char *clip) {
    SdProbe *p=ctx;
    if (p->finish.clip || p->counter!=1u) return 0;
    p->finish.clip=clip; return dispatch(&p->finish,handler,clip);
}
static int dlc_enabled(void *ctx,uint32_t *out) {
    *out=((SdProbe *)ctx)->enabled; return 1;
}
static int create_coroutine(void *ctx,unsigned char *loader,unsigned char **out) {
    SdProbe *p=ctx;
    if (loader!=p->finish.pending->loader || p->created++) return 0;
    *out=cup_rt_new(0x02ffffd1u,4);
    return *out!=0;
}
/* A device frame fixture; the mounted service below still executes the
 * authentic recompiled music operations against real bounded SD file I/O. */
int cup_original_device_boot_read_frame_timing(const CupOriginalDeviceBoot *d,uint32_t g,
    uint32_t frame,CupDeviceBootFrameTiming *out) {
    if (!out || d->owner!=d || !d->input_scope_busy || !d->session.busy ||
        d->generation!=g || !frame || d->timing_frame!=frame || d->session.frame!=frame)
        return 0;
    *out=d->timing;
    return 1;
}
static void set_boot_frame(CupOriginalDeviceBoot *d,uint32_t frame) {
    d->owner=d;
    d->generation=cup_rt_generation();
    d->timing_frame=d->session.frame=d->pipeline.flow.frame=frame;
    d->input_scope_busy=d->session.busy=d->pipeline.flow.busy=1;
    d->session.phase=CUP_ORIGINAL_BOOT_OPENING;
    d->pipeline.flow.owner=&d->pipeline.flow;
    d->pipeline.flow.generation=d->generation;
}
typedef struct {
    CupTitleAudioSdQueue *queue;
    CupDeviceTitleMusic3ds *mount;
    const CupTitlePreloadNames *names;
    const unsigned char *other;
    unsigned activations,other_await,other_asset,dlc,ready;
} RouteProbe;
static int activate_audio(void *ctx,const CupTitlePreloadNames *names,CupTitleAudioSdQueue **out) {
    RouteProbe *p=ctx;
    if (names!=p->names || p->activations++ ||
        cup_device_title_music_3ds_unmount(p->mount)) return 0;
    *out=p->queue;
    return 1;
}
static int other_await(void *ctx,uint32_t frame,const unsigned char *handle,uint32_t *out) {
    RouteProbe *p=ctx;
    if (!frame || handle!=p->other) return 0;
    ++p->other_await; *out=0; return 1;
}
static int other_asset(void *ctx,uint32_t type,const unsigned char *key,unsigned char *option,
    unsigned char **out) {
    RouteProbe *p=ctx;
    if (type!=0x020003b2u || !key || !option) return 0;
    ++p->other_asset; *out=(unsigned char *)p->other; return 1;
}
static int other_dlc(void *ctx,unsigned char **out) {
    RouteProbe *p=ctx;
    ++p->dlc; *out=(unsigned char *)p->other; return 1;
}
static int other_ready(void *ctx,uint32_t type,const CupTitlePreloadCatalog *catalog) {
    RouteProbe *p=ctx;
    if (type!=0x020003afu || catalog!=p->names->catalog) return 0;
    ++p->ready; return 1;
}
static int finish_test(CupTitleAudioClipBank *bank,unsigned char *clip,const char *directory,
                       const CupTitleMusicWorkspaces *work) {
    CupOriginalDeviceBoot device={0};
    CupTitlePreloadNames *names=&device.preload_names;
    CupTitleAudioCache cache={0};
    CupTitleAudioOperations pending={0};
    const uint32_t loader_tag=0x020003afu,c_tag=0x02ffffd1u,h_tag=0x02ffffd2u;
    unsigned char *loader=cup_rt_new(loader_tag,20),*c=cup_rt_new(c_tag,4),*wrong=cup_rt_new(c_tag,4),
        *handler=cup_rt_new(h_tag,4),*option=cup_rt_new(CUP_START_ASSET_OPTION,8),*array=0,*op=0,*cached=0;
    uint32_t found=2;
    if (!loader || !c || !wrong || !handler || !option ||
        !cup_title_preload_names_open(names,&names_catalog) ||
        !cup_title_preload_names_lookup(names,loader_tag,cup_rt_intern_string(scene,1),&array) ||
        !cup_aot_title_audio_cache_initialize(&cache,loader,names) ||
        !cup_aot_title_audio_operations_initialize(&pending,loader,names,c_tag,h_tag)) return 0;
    unsigned char *keys[2];
    for (unsigned i=0;i<2;++i) {
        const unsigned char *p=cup_rt_array_reference_slot(array,CUP_START_PRELOAD_NAMES,i);
        if (!p) return 0;
        keys[i]=(unsigned char *)(uintptr_t)((uint32_t)p[0]|(uint32_t)p[1]<<8|
                                           (uint32_t)p[2]<<16|(uint32_t)p[3]<<24);
    }
    if (!cup_aot_title_audio_operation_reserve(&pending,keys[0],&op) ||
        !cup_aot_title_audio_operation_attach(&pending,op,wrong) ||
        !cup_aot_title_audio_operation_subscribe(&pending,op,handler) ||
        !cup_aot_title_audio_operation_reserve(&pending,keys[1],&op) ||
        !cup_aot_title_audio_operation_attach(&pending,op,c) ||
        !cup_aot_title_audio_operation_subscribe(&pending,op,0) ||
        !cup_aot_title_audio_operation_subscribe(&pending,op,handler)) return 0;
    FinishProbe p={bank,&cache,&pending,keys[1],option,c,clip,handler,0};
    if (cup_title_audio_finish(bank,&cache,&pending,keys[0],option,wrong,clip,dispatch,&p) ||
        cup_title_audio_finish(bank,&cache,&pending,keys[1],option,wrong,clip,dispatch,&p) ||
        p.calls ||
        !cup_aot_title_audio_cache_try_get(&cache,loader,keys[1],&found,&cached) ||
        found || cached ||
        !run_iterator(&p,1,1) || p.calls || !run_iterator(&p,0,0) ||
        p.calls!=1 || bank->completing ||
        !cup_aot_title_audio_operation_get(&pending,loader,keys[0],&op) ||
        cup_aot_title_audio_operation_get(&pending,loader,keys[1],&op) ||
        cup_title_audio_finish(bank,&cache,&pending,keys[1],option,c,clip,dispatch,&p)) return 0;
    if (p.calls!=1 || bank->entries[0].handle) return 0;
    CupTitleAudioSdQueue queue={0};
    CupDeviceTitleMusic3ds mount={0};
    CupOriginalDeviceBootServices services={0};
    RouteProbe route={.queue=&queue,.mount=&mount,.names=names,.other=wrong};
    SdProbe sd={.finish={bank,&cache,&pending,keys[0],option,0,0,handler,0}};
    const CupTitleAudioSdEngine engine={&sd,sd_read,sd_write,sd_native,sd_unload,sd_dispatch};
    const CupTitleMusicPreloadEngine boot={&sd,0,dlc_enabled,create_coroutine};
    CupStartPreload *load=&services.pipeline.preload;
    CupBootStartServices *flow=&services.pipeline.boot;
    *load=(CupStartPreload){&route,other_dlc,0,other_asset,0};
    services.preload_ready=other_ready;
    flow->await_engine=other_await;
    flow->await_context=&route;
    uint32_t ready=2;
    unsigned char *h=wrong,*same=0;
    if (!cup_aot_title_audio_operation_remove(&pending,loader,keys[0]) ||
        !cup_title_audio_sd_queue_bind(&queue,bank,&cache,&pending,directory,work,&engine) ||
        !cup_device_title_music_3ds_mount(&mount,&device,&services,cup_rt_generation(),activate_audio,&route,&boot) ||
        load->load_asset(load->context,loader_tag,keys[0],option,&h) || h!=wrong || route.activations) {
        fputs("SD preload mount or pre-frame guard failed\n",stderr); return 0;
    }
    set_boot_frame(&device,1);
    const uint32_t g=cup_rt_generation();
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    if (!owner || !cup_u_register(owner,owner) || !cup_u_register(loader,owner) ||
        services.preload_ready(load->context,loader_tag,&names_catalog) ||
        load->load_asset(load->context,loader_tag,keys[0],option,&h) ||
        h!=wrong || route.activations || route.ready ||
        cup_aot_boot_asset_loader_awake(g,loader)!=CUP_BOOT_LOADER_PUBLISHED ||
        cup_aot_boot_asset_loader_awake(g,loader)!=CUP_BOOT_LOADER_DUPLICATE_THROW) return 0;
    if (!load->dlc_load(load->context,&h) || h!=wrong ||
        !services.preload_ready(load->context,loader_tag,&names_catalog) ||
        !load->load_asset(load->context,0x020003b2u,keys[0],option,&h) || h!=wrong ||
        route.dlc!=1 || route.ready!=1 || route.other_asset!=1 || route.activations ||
        !load->load_asset(load->context,loader_tag,keys[0],option,&h) || h || sd.created ||
        !load->load_asset(load->context,loader_tag,keys[1],option,&h) || h || sd.created) {
        fputs("SD preload empty/cached branch failed\n",stderr); return 0;
    }
    sd.enabled=1;
    if (!load->load_asset(load->context,loader_tag,keys[0],option,&h) || !h ||
        !load->load_asset(load->context,loader_tag,keys[0],option,&same) || h!=same || sd.created!=1 ||
        !cup_aot_title_audio_operation_get(&pending,loader,keys[0],&op) ||
        !cup_aot_title_audio_operation_subscribe(&pending,op,handler) ||
        !flow->await_engine(flow->await_context,1,wrong,&ready) || ready || route.other_await!=1 ||
        !flow->await_engine(flow->await_context,1,h,&ready) || ready ||
        sd.counter!=2 || sd.policy!=1 || bank->entries[0].handle) {
        fputs("SD preload launch failed\n",stderr); return 0;
    }
    sd.finish.coroutine=h;
    set_boot_frame(&device,2);
    if (flow->await_engine(flow->await_context,1,h,&ready) ||
        !flow->await_engine(flow->await_context,2,h,&ready) ||
        !flow->await_engine(flow->await_context,2,h,&ready) || ready || sd.counter!=1 ||
        sd.policy!=1 || bank->entries[0].handle) {
        fputs("SD preload bundle wait failed\n",stderr); return 0;
    }
    set_boot_frame(&device,3);
    if (!flow->await_engine(flow->await_context,3,h,&ready) || ready!=1u || sd.counter ||
        sd.policy!=2 || sd.finish.calls!=1 || sd.finish.clip!=bank->entries[0].handle ||
        cup_aot_title_audio_operation_get(&pending,loader,keys[0],&op)) {
        fputs("SD preload clip completion failed\n",stderr); return 0;
    }
    mount.preload.failed=1;
    ready=7;
    if (flow->await_engine(flow->await_context,3,h,&ready) || ready!=7 ||
        route.other_await!=1 || route.activations!=1 || cup_device_title_music_3ds_unmount(&mount))
        return 0;
    device.input_scope_busy=device.session.busy=device.pipeline.flow.busy=0;
    CupFirstStartAwaitPoll retired=flow->await_engine;
    CupStartPreload retired_load=*load;
    if (!cup_device_title_music_3ds_unmount(&mount) ||
        retired(&mount,3,h,&ready) || retired_load.dlc_load(retired_load.context,&h) ||
        retired_load.load_asset(retired_load.context,loader_tag,keys[0],option,&h) || load->load_asset!=other_asset || load->dlc_load!=other_dlc ||
        services.preload_ready!=other_ready || load->context!=&route ||
        flow->await_engine!=other_await || flow->await_context!=&route) return 0;
    return 1;
}
#endif

int main(int argc,char **argv) {
    CupStagePcmFile state={0};
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 20;
    const CupTitleBundleCatalog *original=&cup_original_title_bundles;
    const CupTitleMusicPcmCatalog *catalog=&cup_original_title_music_pcm;
    FILE *input=tmpfile();
    if (!input) return 2;
    CupTitleBundleFile bundle={input,original->banks[1].rows+1,0x020003afu};
    CupTitleCabObject object={UINT64_MAX-1u,83u,512u,120u};
    const CupTitleMusicPcmTrack *selected=cup_title_music_pcm_select(catalog,original,1,&bundle,&object);
    if (!selected || strcmp(selected->basename,"music-0001.pcm16") ||
        selected->disk!=&cup_title_music_0001_pcm_catalog ||
        cup_title_music_pcm_select(catalog,original,0,&bundle,&object)) return 3;
    --object.path_id_bits;
    if (cup_title_music_pcm_select(catalog,original,1,&bundle,&object)) return 4;
    ++object.path_id_bits;
    CupTitleBundleRow fake[2]={original->banks[1].rows[0],original->banks[1].rows[1]};
    fake[1].digest[0]^=1;
    CupTitleBundleCatalog fake_catalog=*original;
    fake_catalog.banks[1].rows=fake;
    bundle.row=fake+1;
    if (cup_title_music_pcm_select(catalog,&fake_catalog,1,&bundle,&object) || fclose(input)) return 5;
    unsigned char work[5][256];
    CupTitleMusicWorkspaces w={{work[0],256},{work[1],256},{work[2],256},{work[3],256},{work[4],256}};
    const uint16_t key[]={'c','l','i','p','_','2'};
    if (argc!=5 ||
        cup_title_music_pcm_authenticate(catalog,original,1,key,6,1,argv[3],&w)!=selected ||
        cup_title_music_pcm_authenticate(catalog,original,0,key,6,1,argv[3],&w) ||
        cup_title_music_pcm_authenticate(catalog,original,1,key,6,0,argv[3],&w)) return 6;
    w.metadata.data=work[3]+1;
    if (cup_title_music_pcm_authenticate(catalog,original,1,key,6,1,argv[3],&w)) return 7;
    w.metadata.data=work[4];
    CupTitleBundleRequest request={original->banks[1].rows+1,0x020003afu,1,1};
    CupTitleBundleRequest wrong_request=request;
    wrong_request.generation=2;
    CupTitleMusicPrepared prepared={0};
    ClipProbe probe={&prepared,&request,&w,argv[3],0,1};
    if (cup_title_music_prepare_clip(&prepared,&request,original,catalog,argv[3],&w,stage_clip,&probe)
            !=CUP_NDSP_PCM16_BACKEND_ERROR || probe.calls!=1 || prepared.owner || prepared.preparing) return 18;
    probe.reject=0;
    if (cup_title_music_prepare_clip(&prepared,&request,original,catalog,argv[3],&w,stage_clip,&probe)
            !=CUP_NDSP_PCM16_OK || probe.calls!=2 ||
        !prepared.track || opens || calls ||
        cup_title_music_prepare(&prepared,&request,original,catalog,argv[3],&w)!=CUP_NDSP_PCM16_INVALID)
        return 13;
    CupTitleMusicPrepared authored={0};
    CupTitleAudioClipFields authored_fields={0};
    /* A reused staging buffer must not overwrite the publication cells,
     * even when an authenticated file or callback would later be refused. */
    union { CupTitleMusicPrepared prepared; CupTitleAudioClipFields fields; unsigned char bytes[256]; } alias;
    memset(&alias,0,sizeof alias);
    CupTitleMusicWorkspaces overlapping=w;
    overlapping.metadata.data=alias.bytes;
    if (cup_title_music_prepare(&alias.prepared,&request,original,catalog,argv[3],&overlapping)
            !=CUP_NDSP_PCM16_INVALID ||
        cup_title_music_prepare_fields(&authored,&request,original,catalog,argv[3],&overlapping,&alias.fields)
            !=CUP_NDSP_PCM16_INVALID ||
        cup_title_music_prepare_fields(&alias.prepared,&request,original,catalog,argv[3],&w,&alias.fields)
            !=CUP_NDSP_PCM16_INVALID || authored.owner || alias.prepared.owner ||
        alias.fields.rate || alias.bytes[255]) return 25;
    CupTitleMusicPcmTrack wrong_tracks[]={catalog->tracks[0],catalog->tracks[1]};
    CupStagePcmDiskCatalog wrong_disk=*wrong_tracks[1].disk;
    CupStagePcmDiskClip wrong_clip=wrong_disk.clips[0];
    wrong_clip.rate=32000u;
    wrong_disk.clips=&wrong_clip;
    wrong_tracks[1].disk=&wrong_disk;
    CupTitleMusicPcmCatalog wrong_pcm=*catalog;
    wrong_pcm.tracks=wrong_tracks;
    if (cup_title_music_prepare_fields(&authored,&request,original,&wrong_pcm,argv[3],&w,&authored_fields)
            !=CUP_NDSP_PCM16_INVALID || authored.owner || authored_fields.rate ||
        cup_title_music_prepare_fields(&authored,&request,original,catalog,argv[3],&w,&authored_fields)
            !=CUP_NDSP_PCM16_OK || authored.owner!=&authored || authored.track!=prepared.track ||
        authored_fields.rate!=44100u || opens || calls) return 19;
    CupTitleAudioClipBank clip_bank={0};
    unsigned char *published=NULL,*prior=NULL;
    CupTitleMusicClipBinding native_binding={0};
    const uint32_t explicit_checkpoint=cup_rt_allocation_checkpoint();
    if (!cup_title_audio_clip_bank_bind(&clip_bank,request.generation)) return 33;
    if (cup_title_audio_clip_bank_load(&clip_bank,&wrong_request,argv[3],&w,&published) || published ||
        cup_rt_allocation_checkpoint()!=explicit_checkpoint) return 36;
    if (!cup_title_audio_clip_bank_load(&clip_bank,&request,argv[3],&w,&published) ||
        !published || cup_rt_typeof(published)!=CUP_TITLE_AUDIO_CLIP_HANDLE) return 37;
    if (!cup_u_is_known_object(published,CUP_TITLE_AUDIO_CLIP_HANDLE) || cup_u_equal(published,NULL)) return 38;
    if (!cup_title_audio_clip_bank_load(&clip_bank,&request,argv[3],&w,&prior) || prior!=published) return 39;
    if (!cup_title_audio_clip_bank_read(&clip_bank,published,&authored_fields) ||
        authored_fields.rate!=44100u || authored_fields.channels!=2u) return 40;
    if (!cup_title_audio_clip_bank_bind_playback(&clip_bank,published,&native_binding) ||
        native_binding.source!=request.row || native_binding.clip!=published || opens || calls) return 41;
#ifdef CUP_TEST_FINISH
    if (!finish_test(&clip_bank,published,argv[3],&w) || opens || calls) return 42;
#endif
    unsigned char *native_decoy=cup_rt_new(CUP_TITLE_AUDIO_CLIP_HANDLE,12);
    if (!native_decoy || !cup_u_register(native_decoy,native_decoy)) return 34;
    native_decoy[8]=1;
    if (cup_title_audio_clip_bank_read(&clip_bank,native_decoy,&authored_fields) ||
        !cup_u_finalize_destroy(published) || !cup_u_equal(published,NULL) ||
        cup_title_audio_clip_bank_read(&clip_bank,published,&authored_fields) ||
        cup_title_audio_clip_bank_load(&clip_bank,&request,argv[3],&w,&prior) ||
        cup_title_music_open_bound_clip(&state,&native_binding,published,argv[4],3,scratch,
                                         sizeof scratch)!=CUP_NDSP_PCM16_INVALID) return 35;
    CupTitleMusicPrepared copied=prepared;
    if (cup_title_music_open_prepared(&state,&copied,argv[4],3,scratch,sizeof scratch)!=CUP_NDSP_PCM16_INVALID ||
        opens || state.owner) return 14;
    if (cup_title_music_play_open(&state,&wrong_request,original,catalog,argv[3],argv[4],&w,3,scratch,
            sizeof scratch)!=CUP_NDSP_PCM16_INVALID || state.owner ||
        cup_title_music_play_open(&state,&request,original,catalog,argv[3],argv[4],&w,3,work[4],
            sizeof work[4])!=CUP_NDSP_PCM16_INVALID || state.owner)
        return 8;
    if (cup_title_music_play_open(&state,&request,original,catalog,argv[3],argv[4],&w,3,scratch,
            sizeof scratch)!=CUP_NDSP_PCM16_OK ||
        cup_stage_pcm_file_pump(&state)!=CUP_NDSP_PCM16_OK || cup_stage_pcm_file_pump(&state)!=CUP_NDSP_PCM16_OK ||
        cup_stage_pcm_file_pump(&state)!=CUP_STAGE_PCM_EOF || calls!=2 ||
        cup_stage_pcm_file_close(&state)!=CUP_NDSP_PCM16_OK) return 9;
    FILE *bad=fopen(argv[2],"r+b");
    if (!bad || fputc(0,bad)==EOF || fclose(bad) ||
        cup_title_music_open_prepared(&state,&prepared,argv[4],3,scratch,sizeof scratch)!=CUP_NDSP_PCM16_OK ||
        cup_stage_pcm_file_pump(&state)!=CUP_NDSP_PCM16_BACKEND_ERROR ||
        calls!=2 || cup_stage_pcm_file_close(&state)!=CUP_NDSP_PCM16_OK) return 10;
    bad=fopen(argv[2],"r+b");
    if (!bad || fputc('E',bad)==EOF || fclose(bad)) return 15;
    char path[768];
    if (snprintf(path,sizeof path,"%s/music_clip_2",argv[3])<=0) return 11;
    bad=fopen(path,"r+b");
    if (!bad || fputc(0,bad)==EOF || fclose(bad) ||
        cup_title_music_pcm_authenticate(catalog,original,1,key,6,1,argv[3],&w) ||
        cup_title_music_play_open(&state,&request,original,catalog,argv[3],argv[4],&w,3,scratch,
            sizeof scratch)!=CUP_NDSP_PCM16_BACKEND_ERROR || state.owner || calls!=2) return 12;
    // Playback after preload uses admitted track metadata, not another
    // UnityFS read. PCM bytes remain authenticated per block.
    if (cup_title_music_open_prepared(&state,&prepared,argv[4],3,scratch,sizeof scratch)!=CUP_NDSP_PCM16_OK ||
        cup_stage_pcm_file_pump(&state)!=CUP_NDSP_PCM16_OK || calls!=3 || opens!=3 ||
        cup_stage_pcm_file_close(&state)!=CUP_NDSP_PCM16_OK) return 16;
    const unsigned char *clip=cup_rt_new(0x0200f123u,8u),*decoy=cup_rt_new(0x0200f123u,8u);
    ClipAuthority auth={clip,request.row,1,0};
    CupTitleMusicClipBinding bound={0};
    if (!clip || !decoy || cup_title_music_bind_clip(&bound,&prepared,decoy,attest,&auth) ||
        !cup_title_music_bind_clip(&bound,&prepared,clip,attest,&auth) || opens!=3 || auth.calls!=2) return 21;
    CupTitleMusicClipBinding copy=bound;
    if (cup_title_music_open_bound_clip(&state,&copy,clip,argv[4],3,scratch,sizeof scratch)!=CUP_NDSP_PCM16_INVALID ||
        cup_title_music_open_bound_clip(&state,&bound,decoy,argv[4],3,scratch,sizeof scratch)!=CUP_NDSP_PCM16_INVALID ||
        auth.calls!=2) return 22;
    if (cup_title_music_open_bound_clip(&state,&bound,clip,argv[4],3,&bound,sizeof bound)!=CUP_NDSP_PCM16_INVALID ||
        cup_title_music_open_prepared(&state,&prepared,argv[4],3,&prepared,sizeof prepared)!=CUP_NDSP_PCM16_INVALID ||
        opens!=3 || auth.calls!=2 || bound.owner!=&bound || prepared.owner!=&prepared) return 26;
    auth.live=0;
    if (cup_title_music_open_bound_clip(&state,&bound,clip,argv[4],3,scratch,sizeof scratch)!=CUP_NDSP_PCM16_INVALID ||
        opens!=3 || state.owner || auth.calls!=3) return 23;
    auth.live=1;
    prepared.source=original->banks[1].rows;
    if (cup_title_music_open_bound_clip(&state,&bound,clip,argv[4],3,scratch,sizeof scratch)!=CUP_NDSP_PCM16_INVALID ||
        opens!=3 || auth.calls!=3) return 24;
    prepared.source=request.row;
    if (cup_title_music_open_bound_clip(&state,&bound,clip,argv[4],3,scratch,sizeof scratch)!=CUP_NDSP_PCM16_OK ||
        opens!=4 || auth.calls!=4 || cup_stage_pcm_file_close(&state)!=CUP_NDSP_PCM16_OK) return 17;
    CupTitleMusicFrameStream playing={0};
    if (!cup_title_music_frame_service(&playing,1,2,1) ||
        cup_title_music_frame_service(&playing,1,0,1) ||
        cup_title_music_frame_service(&playing,2,2,1)) return 36;
    if (cup_title_music_frame_start(&playing,&bound,decoy,argv[4],3,scratch,sizeof scratch)!=CUP_NDSP_PCM16_INVALID ||
        cup_title_music_frame_start(&playing,&bound,clip,argv[4],3,&playing,sizeof playing)!=CUP_NDSP_PCM16_INVALID ||
        cup_title_music_frame_start(&playing,&bound,clip,argv[4],3,scratch,sizeof scratch)!=CUP_NDSP_PCM16_OK ||
        opens!=5 || auth.calls!=5 || calls!=3 ||
        cup_title_music_frame_start(&playing,&bound,clip,argv[4],3,scratch,sizeof scratch)!=CUP_NDSP_PCM16_INVALID)
        return 27;
    CupTitleMusicFrameStream moved=playing;
    if (cup_title_music_frame_tick(&moved,1,1)!=CUP_NDSP_PCM16_INVALID ||
        cup_title_music_frame_retire(&moved)!=CUP_NDSP_PCM16_INVALID) return 28;
    const unsigned attempts=submit_attempts;
    submit_busy=1;
    close_busy=1;
    if (cup_title_music_frame_tick(&playing,2,1)!=CUP_NDSP_PCM16_INVALID ||
        cup_title_music_frame_tick(&playing,1,1)!=CUP_NDSP_PCM16_BUSY ||
        cup_title_music_frame_tick(&playing,1,1)!=CUP_NDSP_PCM16_INVALID ||
        submit_attempts!=attempts+1 || calls!=3 || !playing.file.staged ||
        !cup_title_music_frame_service(&playing,1,2,2) ||
        !playing.draining || !playing.file.owner || calls!=5 || submit_attempts!=attempts+3 ||
        cup_title_music_frame_tick(&playing,1,2)!=CUP_NDSP_PCM16_INVALID ||
        cup_title_music_frame_tick(&playing,1,3)!=CUP_STAGE_PCM_EOF || playing.owner ||
        cup_title_music_frame_retire(&playing)!=CUP_NDSP_PCM16_OK) return 29;
    bad=fopen(argv[2],"r+b");
    if (!bad || fputc(0,bad)==EOF || fclose(bad) ||
        cup_title_music_frame_start(&playing,&bound,clip,argv[4],3,scratch,sizeof scratch)!=CUP_NDSP_PCM16_OK)
        return 33;
    close_busy=1;
    if (cup_title_music_frame_tick(&playing,1,1)!=CUP_NDSP_PCM16_BUSY ||
        !playing.draining || submit_attempts!=attempts+3) return 34;
    bad=fopen(argv[2],"r+b");
    if (!bad || fputc('E',bad)==EOF || fclose(bad) ||
        cup_title_music_frame_service(&playing,1,2,2) ||
        playing.owner || submit_attempts!=attempts+3) return 35;
    if (cup_title_music_frame_start(&playing,&bound,clip,argv[4],3,scratch,sizeof scratch)!=CUP_NDSP_PCM16_OK)
        return 30;
    submit_busy=1;
    if (cup_title_music_frame_tick(&playing,1,4)!=CUP_NDSP_PCM16_BUSY || !playing.file.staged ||
        !cup_rt_bind_arena(arena,sizeof arena)) return 31;
    close_busy=2;
    if (cup_title_music_frame_tick(&playing,1,5)!=CUP_NDSP_PCM16_BUSY ||
        cup_title_music_frame_release(&playing) ||
        !cup_title_music_frame_release(&playing) ||
        calls!=5 || submit_attempts!=attempts+4 || playing.owner ||
        cup_title_music_open_bound_clip(&state,&bound,clip,argv[4],3,scratch,sizeof scratch)!=CUP_NDSP_PCM16_INVALID ||
        cup_title_music_open_prepared(&state,&prepared,argv[4],3,scratch,sizeof scratch)!=CUP_NDSP_PCM16_INVALID ||
        opens!=7 || auth.calls!=7 || state.owner) return 32;
    return 0;
}
""",encoding="ascii")
            exe=tmp/"check"
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-fsanitize=undefined",
                "-fno-sanitize-recover=undefined","-I",str(native),"-I",str(platform),str(test),
                str(tmp/"bundle-sources.c"),str(directory/"music-catalog.c"),str(platform/"cuphead_title_music_pcm.c"),
                str(platform/"cuphead_title_bundle_file.c"),str(platform/"cuphead_title_music_play_3ds.c"),
                str(platform/"cuphead_title_audio_clip_bank.c"),
                *(["-no-pie",*extra] if extra else []),
                *(str(directory/f"music-{i:04}.c") for i in range(2)),
                *(str(native/name) for name in ("cuphead_stage_pcm_file_3ds.c","cuphead_sha256.c","cuphead_object_arena.c","cuphead_unity_objects.c")),
                "-o",str(exe)],check=True)
            verifier=tmp/"verify-bank"
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-I",str(native),"-I",str(platform),
                str(tmp/"bundle-sources.c"),str(directory/"music-catalog.c"),
                *(str(directory/f"music-{i:04}.c") for i in range(2)),
                *(str(platform/f"cuphead_{unit}.c") for unit in
                  ("title_music_pcm","title_music_pcm_check","title_bundle_file")),
                str(native/"cuphead_sha256.c"),"-o",str(verifier)],check=True)
            check=[str(verifier),str(tmp),str(directory)]
            lines=subprocess.check_output(check,text=True).splitlines()
            self.assertEqual(lines[0], "Original title music bank: tracks=2 authenticated=true playback=false")
            self.assertEqual(len(lines),2)
            self.assertRegex(lines[1],r"^Original title music CAB reusable scratch: bytes=[1-9][0-9]*$")
            track=directory/"music-0001.pcm16"
            correct=track.read_bytes()
            track.write_bytes((directory/"music-0000.pcm16").read_bytes())
            bad=subprocess.run(check,capture_output=True,text=True)
            self.assertEqual((bad.returncode,bad.stdout,bad.stderr),(4,"",""))
            track.write_bytes(correct)
            subprocess.run([str(exe),*(str(directory/f"music-{i:04}.pcm16") for i in range(2)),str(tmp),str(directory)],
                           check=True)
            track.write_bytes(correct)
            bad=subprocess.run(check,capture_output=True,text=True)
            self.assertEqual((bad.returncode,bad.stdout,bad.stderr),(3,"",""))

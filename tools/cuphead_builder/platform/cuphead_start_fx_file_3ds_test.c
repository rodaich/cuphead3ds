#include "cuphead_start_fx_file_3ds.h"
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
#include <3ds/services/fs.h>
#include <3ds/svc.h>
#include <assert.h>
#include <string.h>

#define FILE_TOKEN 12u
static _Alignas(8) unsigned char arena[4096];
static const char *digest="0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
static CupStartFxFile3ds state;
static unsigned fs,opened,closed,short_read,bad_digest,force_close,fallback,wrong_size;
Result fsInit(void)
{
    assert(!fs);
    ++fs;
    return 0;
}
void fsExit(void)
{
    assert(fs==1);
    --fs;
}
Result FSUSER_OpenFileDirectly(Handle *out, FS_ArchiveID id, FS_Path parent, FS_Path file,
                               u32 flags, u32 attributes)
{
    assert(fs && id==ARCHIVE_SDMC && parent.type==PATH_EMPTY && parent.size==1 && flags==FS_OPEN_READ && !attributes);
    assert(file.type==PATH_ASCII && file.size==sizeof "/3ds/cuphead/screen-fx.bin");
    assert(!strcmp(file.data,"/3ds/cuphead/screen-fx.bin"));
    *out=FILE_TOKEN;
    ++opened;
    return 0;
}
Result FSFILE_GetSize(Handle file,u64 *size)
{
    assert(fs && file==FILE_TOKEN);
    *size=wrong_size?4:3;
    return 0;
}
Result FSFILE_Read(Handle file,u32 *got,u64 offset,void *out,u32 size)
{
    assert(fs && file==FILE_TOKEN && offset==0 && size==3);
    assert(!cup_start_fx_file_3ds_close(&state));
    memcpy(out,bad_digest?"abd":"abc",3);
    *got=short_read?2u:3u;
    return 0;
}
Result FSFILE_Close(Handle file)
{
    assert(fs && file==FILE_TOKEN);
    ++closed;
    return force_close?-1:0;
}
Result svcCloseHandle(Handle file)
{
    assert(fs && file==FILE_TOKEN);
    ++fallback;
    return 0;
}
int main(void)
{
    assert(cup_rt_bind_arena(arena,sizeof arena));
    const uint32_t g=cup_rt_generation();
    const CupStartFxTextureId texture={"cab",17,4,4,1};
    const CupStartFxPayloadRow row={0,3,0,29,{0xba,0x78,0x16,0xbf,0x8f,0x01,0xcf,0xea,
        0x41,0x41,0x40,0xde,0x5d,0xae,0x22,0x23,0xb0,0x03,0x61,0xa3,0x96,0x17,0x7a,0x9c,
        0xb4,0x10,0xff,0x61,0xf2,0x00,0x15,0xad}};
    const CupStartFxTexturePlan plan={&texture,1,digest};
    const CupStartFxPayloadCatalog catalog={digest,&row,1,3};
    const char path[]="/3ds/cuphead/screen-fx.bin";
    const char *invalid[]={"sdmc:/3ds/a","/3ds/a/../f","/3ds/.hidden","/3ds/a.","/3ds//a","/3ds/a/","/3ds/a:b","/3ds/a\\x"};
    unsigned char *wrapper=0;
    CupStartFxTextureInput input={0};
    for (unsigned i=0;i<sizeof invalid/sizeof invalid[0];++i)
        assert(!cup_start_fx_file_3ds_open(&state,g,invalid[i],&plan,&catalog,&wrapper,1,&input));
    assert(!opened);
    wrong_size=1;
    assert(!cup_start_fx_file_3ds_open(&state,g,path,&plan,&catalog,&wrapper,1,&input));
    assert(closed==1 && !fs && !input.context);
    wrong_size=0;
    assert(cup_start_fx_file_3ds_open(&state,g,path,&plan,&catalog,&wrapper,1,&input));
    CupStartFxTextureCache cache={0}, unrelated={0};
    assert(!cup_start_fx_file_3ds_payload(&state,&cache));
    CupBootStartServices boot={0};
    CupOpeningFxViews views={.busy=1};
    assert(!cup_start_fx_file_3ds_mount_scene(&state,&cache,&views,&boot));
    assert(!cache.generation && !state.cache && !state.views && !boot.textures);
    views.busy=0;
    assert(cup_start_fx_file_3ds_mount_scene(&state,&cache,&views,&boot));
    assert(boot.textures==&cache);
    assert(!cup_start_fx_file_3ds_mount_scene(&state,&unrelated,&views,&boot));
    assert(!cup_start_fx_file_3ds_payload(&state,&cache));
    assert(views.borrow_payload && !views.borrow_payload(views.payload_context,g));
    const uint16_t units[]={'s','c','r','e','e','n','_','f','x'};
    unsigned char *key=cup_rt_intern_string(units,9),*array=0,*again=0;
    assert(key && cup_start_fx_load_retained(&cache,key,&array));
    assert(array && cup_start_fx_get_cached(&cache,key,&again) && array==again && wrapper);
    CupStartFxPayload *payload=cup_start_fx_file_3ds_payload(&state,&cache);
    assert(payload==&state.payload && !cup_start_fx_file_3ds_payload(&state,&unrelated));
    assert(views.borrow_payload(views.payload_context,g)==payload);
    assert(!views.borrow_payload(views.payload_context,g+1u));
    views.draw_payload=payload;
    assert(!cup_start_fx_file_3ds_close(&state));
    views.draw_payload=NULL;
    cache.busy=1;
    assert(!cup_start_fx_file_3ds_close(&state));
    cache.busy=0;
    unsigned char data[3];
    CupStartFxEncodedInfo info={0};
    short_read=1;
    assert(!cup_start_fx_payload_read(payload,wrapper,data,3,&info) && !info.bytes);
    short_read=0;
    bad_digest=1;
    assert(!cup_start_fx_payload_read(payload,wrapper,data,3,&info) && !info.bytes);
    bad_digest=0;
    assert(cup_start_fx_payload_read(payload,wrapper,data,3,&info));
    assert(!memcmp(data,"abc",3) && info.bytes==3 && info.format==29);
    assert(cup_rt_unbind_arena(arena,g));
    assert(!input.open(input.context,digest) && !cup_start_fx_file_3ds_payload(&state,&cache));
    force_close=1;
    assert(!cup_start_fx_file_3ds_close(&state) && fallback==1 && closed==2 && !fs);
    assert(!views.payload_context && !views.borrow_payload && !boot.textures);
    assert(!cache.generation && !cache.cached && !cup_start_fx_get_cached(&cache,key,&again));
    assert(!cup_start_fx_file_3ds_close(&state));
    assert(cup_rt_bind_arena(arena,sizeof arena));
    assert(!cup_start_fx_file_3ds_open(&state,cup_rt_generation(),path,&plan,&catalog,&wrapper,1,&input));
    assert(!input.open(input.context,digest) && opened==2);
    return 0;
}

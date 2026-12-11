#include "cuphead_settings_pref_store.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"

#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>

enum { EMPTY=0, VALID=1, INVALID=-1, IO_ERROR=-2 };
enum { HEADER_BYTES=16 };

static uint32_t get_word(const unsigned char *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}

static void put_word(unsigned char *p,uint32_t word)
{
    for (unsigned i=0;i<4u;++i) p[i]=(unsigned char)(word>>(8u*i));
}

static uint32_t checksum(uint32_t crc,unsigned char byte)
{
    crc^=byte;
    for (unsigned i=0;i<8u;++i) crc=(crc>>1)^((0u-(crc&1u))&UINT32_C(0xedb88320));
    return crc;
}

static uint32_t checksum_header(const unsigned char *header,uint32_t key_crc)
{
    uint32_t crc=key_crc;
    for (unsigned i=0;i<12u;++i) crc=checksum(crc,header[i]);
    return crc;
}

static int read_slot(const char *path,uint16_t *units,uint32_t *size,uint32_t *serial,uint32_t key_crc)
{
    FILE *file=fopen(path,"rb");
    if (!file) return errno==ENOENT ? EMPTY : IO_ERROR;
    unsigned char header[HEADER_BYTES];
    int status=INVALID;
    if (fread(header,1u,sizeof header,file)!=sizeof header ||
        memcmp(header,"CPR1",4u)!=0) goto done;
    const uint32_t revision=get_word(header+4),n=get_word(header+8);
    if (!revision || n>CUP_SETTINGS_PREF_MAX_UNITS) goto done;
    uint32_t crc=checksum_header(header,key_crc);
    for (uint32_t i=0;i<n;++i) {
        int low=fgetc(file),high=fgetc(file);
        if (low==EOF || high==EOF) goto done;
        crc=checksum(checksum(crc,(unsigned char)low),(unsigned char)high);
        units[i]=(uint16_t)((unsigned)low|((unsigned)high<<8));
    }
    if (fgetc(file)!=EOF || (crc^UINT32_MAX)!=get_word(header+12)) goto done;
    *size=n; *serial=revision; status=VALID;
done:
    if (ferror(file)) status=IO_ERROR;
    if (fclose(file)!=0) status=IO_ERROR;
    return status;
}

static int current(const CupSettingsPrefStore *state)
{
    return state && state->opened && state->generation==cup_rt_generation();
}

int cup_settings_pref_open(CupSettingsPrefStore *out,const char *directory,unsigned char *key)
{
    uint32_t units_count;
    struct stat info;
    if (!out || !directory || !*directory || !cup_rt_generation() ||
        !cup_rt_string_length(key,&units_count) || !units_count ||
        stat(directory,&info)!=0 || !S_ISDIR(info.st_mode)) return 0;
    CupSettingsPrefStore state={0};
    state.active=-1;
    state.generation=cup_rt_generation();
    state.key=key;
    state.key_crc=UINT32_MAX;
    for (uint32_t i=0;i<units_count;++i) {
        uint16_t ch;
        if (!cup_rt_string_char_at(key,i,&ch)) return 0;
        state.key_crc=checksum(checksum(state.key_crc,(unsigned char)ch),(unsigned char)(ch>>8));
    }
    uint16_t units[2][CUP_SETTINGS_PREF_MAX_UNITS];
    uint32_t size[2]={0},serial[2]={0};
    int status[2];
    const char *sep=directory[strlen(directory)-1]=='/' ? "" : "/";
    for (unsigned i=0;i<2u;++i) {
        int n=snprintf(state.paths[i],sizeof state.paths[i],"%s%scup-settings.%u",directory,sep,i);
        if (n<0 || (size_t)n>=sizeof state.paths[i]) return 0;
        status[i]=read_slot(state.paths[i],units[i],&size[i],&serial[i],state.key_crc);
        if (status[i]==IO_ERROR) return 0;
    }
    if (status[0]==VALID && status[1]==VALID && serial[0]==serial[1]) return 0;
    if (status[0]==VALID || status[1]==VALID) {
        const int best=status[0]==VALID && (status[1]!=VALID || serial[0]>serial[1]) ? 0 : 1;
        state.active=best;
        state.serial=serial[best];
        state.value=cup_rt_intern_string(units[best],size[best]);
        if (!state.value) return 0;
    } else if (status[0]!=EMPTY || status[1]!=EMPTY) return 0;
    state.opened=1;
    *out=state;
    return 1;
}

int cup_settings_pref_has_key(void *context,unsigned char *key,uint32_t *present)
{
    const CupSettingsPrefStore *state=context;
    if (!current(state) || key!=state->key || !present) return 0;
    *present=state->value!=NULL;
    return 1;
}

int cup_settings_pref_get_string(void *context,unsigned char *key,unsigned char **value)
{
    const CupSettingsPrefStore *state=context;
    if (!current(state) || key!=state->key || !value) return 0;
    unsigned char *result=state->value ? state->value : cup_rt_intern_string(NULL,0);
    if (!result) return 0;
    *value=result;
    return 1;
}

int cup_settings_pref_set_string(void *context,unsigned char *key,unsigned char *value)
{
    CupSettingsPrefStore *state=context;
    uint32_t count;
    if (!current(state) || key!=state->key || !cup_rt_string_length(value,&count) ||
        count>CUP_SETTINGS_PREF_MAX_UNITS) return 0;
    state->value=value;
    state->dirty=1;
    return 1;
}

int cup_settings_pref_flush(void *context)
{
    CupSettingsPrefStore *state=context;
    if (!current(state)) return 0;
    if (!state->dirty) return 1;
    uint32_t count;
    uint16_t units[CUP_SETTINGS_PREF_MAX_UNITS];
    if (state->serial==UINT32_MAX || !cup_rt_string_length(state->value,&count) ||
        count>CUP_SETTINGS_PREF_MAX_UNITS || !cup_rt_copy_string_units(state->value,units,count))
        return 0;
    unsigned char header[HEADER_BYTES]={'C','P','R','1'};
    put_word(header+4,state->serial+1u);
    put_word(header+8,count);
    uint32_t crc=checksum_header(header,state->key_crc);
    for (uint32_t i=0;i<count;++i)
        crc=checksum(checksum(crc,(unsigned char)units[i]),(unsigned char)(units[i]>>8));
    put_word(header+12,crc^UINT32_MAX);
    const int next=state->active==0 ? 1 : 0;
    FILE *file=fopen(state->paths[next],"wb");
    if (!file) return 0;
    int good=fwrite(header,1u,sizeof header,file)==sizeof header;
    for (uint32_t i=0;good && i<count;++i)
        good=fputc((unsigned char)units[i],file)!=EOF && fputc((unsigned char)(units[i]>>8),file)!=EOF;
    if (fclose(file)!=0) good=0;
    if (!good) return 0;
    state->active=next;
    ++state->serial;
    state->dirty=0;
    return 1;
}

#ifndef CUPHEAD_START_FX_PAYLOAD_STDIO_H
#define CUPHEAD_START_FX_PAYLOAD_STDIO_H
#include <stdio.h>
#include "cuphead_start_fx_payload.h"

typedef struct CupStartFxPayloadFile {
    const struct CupStartFxPayloadFile *owner;
    FILE *file;
} CupStartFxPayloadFile;

/* Open a builder-produced private mip archive on the platform filesystem.
   Keep the object stable until the last consumer has retired; close does
   not invalidate managed references, but all later byte reads fail. */
int cup_start_fx_payload_file_open(CupStartFxPayloadFile *,const char *,CupStartFxPayloadIO *);
int cup_start_fx_payload_file_close(CupStartFxPayloadFile *);
#endif

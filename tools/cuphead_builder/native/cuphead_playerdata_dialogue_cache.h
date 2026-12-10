#ifndef CUPHEAD_PLAYERDATA_DIALOGUE_CACHE_H
#define CUPHEAD_PLAYERDATA_DIALOGUE_CACHE_H

/* The lowered original .cctor owns the initial String.Empty store.
 * Cold arenas must never manufacture a Dialoguer result. */
int cup_u_dialogue_cache_publish_empty(unsigned char *empty);
int cup_u_dialogue_cache_read(unsigned char **result);
int cup_u_dialogue_cache_store(unsigned char *value);

#endif

#ifndef CUPHEAD_DEATH_EFFECT_NAME_H
#define CUPHEAD_DEATH_EFFECT_NAME_H

/* Exact checked Create operations: Object.name of a live death-effect owner,
 * ordinal removal of all "(Clone)" occurrences before writing the actual
 * owner's name. No general String.Replace or CLR exception dispatcher. */
int cup_u_read_death_effect_name(const unsigned char *effect,unsigned char **name);
int cup_u_replace_death_effect_clone_suffix(const unsigned char *name,const unsigned char *literal,
                                            const unsigned char *empty,unsigned char **result);
int cup_u_set_death_effect_name(const unsigned char *effect,const unsigned char *name);
#endif

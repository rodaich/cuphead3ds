#ifndef CUPHEAD_UNITY_NAME_INTERNAL_H
#define CUPHEAD_UNITY_NAME_INTERNAL_H

/* Internal registry update; caller has checked managed string provenance. */
int cup_u_commit_player_controller_object_name(const unsigned char *receiver, const unsigned char *name);

int cup_u_commit_death_effect_object_name(const unsigned char *receiver, const unsigned char *name);


int cup_u_commit_boot_gameobject_name(const unsigned char *,const unsigned char *);
int cup_u_read_boot_owner_name(const unsigned char *,unsigned char **);
int cup_u_set_boot_owner_name(const unsigned char *,const unsigned char *);

#endif

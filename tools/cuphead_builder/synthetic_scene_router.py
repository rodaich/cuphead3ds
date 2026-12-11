"""Generic scene routing, tested only with independently authored input."""
from synthetic_scene_runtime import scene_bytes

ROUTE_IDS=(10,20,30,40)
def route_files():
    return {**{f"synthetic-route-{i}.bin":scene_bytes([(i,1,0xffffffff,1,i*10)]) for i in ROUTE_IDS},
            "synthetic-route-fail.bin":scene_bytes([(99,1,0xffffffff,1,990)])}

ROUTER_RUNTIME=r"""
typedef struct { uint32_t id; const char *path; } SceneRoute;
typedef struct {
    Scene scene;
    const SceneRoute *routes;
    size_t count;
    const SceneType *types;
    size_t type_count;
    uint32_t current, generation, pending;
    int failed;
} SceneRouter;

static const char *route_path(const SceneRouter *r,uint32_t id) {
    for(size_t i=0;i<r->count;++i) if(r->routes[i].id==id) return r->routes[i].path;
    return NULL;
}
/* Validate and activate an independent scene at a frame boundary.
 * Once callbacks begin, failure is terminal: external effects cannot be rolled back. */
static int route_activate(SceneRouter *r,uint32_t id) {
    const char *path=route_path(r,id);
    if(!path || r->generation==UINT32_MAX) return 111;
    Scene next={0};
    int status=scene_load(&next,path);
    if(status) return status;
    if((status=scene_boot(&next,r->types,r->type_count))) {
        if(next.phase==3) r->failed=1;
        return status;
    }
    r->scene=next;
    r->current=id;
    ++r->generation;
    return 0;
}
static int route_open(SceneRouter *r,const SceneRoute *routes,size_t count,
                      const SceneType *types,size_t type_count,uint32_t first) {
    if(!routes || !count || count>SCENE_CAP || !types || !type_count) return 111;
    for(size_t i=0;i<count;++i) {
        if(!routes[i].id || !routes[i].path) return 111;
        for(size_t j=0;j<i;++j) if(routes[i].id==routes[j].id) return 111;
    }
    SceneRouter next={0};
    next.routes=routes;next.count=count;next.types=types;next.type_count=type_count;
    int status=route_activate(&next,first);
    if(status) return status;
    *r=next;
    return 0;
}
static int route_request(SceneRouter *r,uint32_t generation,uint32_t id) {
    if(r->failed || !r->generation || generation!=r->generation || r->pending ||
       !id || id==r->current || !route_path(r,id)) return 112;
    r->pending=id;
    return 0;
}
static int route_step(SceneRouter *r) {
    if(r->failed || !r->generation) return 112;
    if(r->pending) {
        uint32_t id=r->pending;r->pending=0;
        return route_activate(r,id);
    }
    int status=scene_tick(&r->scene);
    if(status) r->failed=1;
    return status;
}
"""

ROUTER_FIXTURE=r"""
static int router_awake(uint32_t id,uint32_t *state,uint32_t frame) {
    if(frame || id==99 || *state!=id*10) return 1;
    *state+=1;
    return 0;
}
static int router_start(uint32_t id,uint32_t *state,uint32_t frame) {
    if(frame || *state!=id*10+1) return 1;
    *state+=2;
    return 0;
}
static int router_update(uint32_t id,uint32_t *state,uint32_t frame) {
    if(*state!=id*10+3+frame) return 1;
    ++*state;
    return 0;
}
static int verify_router(const char *p1,const char *p2,const char *p3,const char *p4,const char *missing,const char *bad) {
    const SceneType types[]={{1,router_awake,router_start,router_update}};
    const SceneRoute routes[]={{10,p1},{20,p2},{30,p3},{40,p4},{99,missing},{50,bad}};
    SceneRouter r={0};
    if(route_open(&r,routes,6,types,1,10)) return 113;
    for(uint32_t i=1;i<=4;++i) {
        uint32_t id=i*10;
        if(r.current!=id || r.generation!=i || r.scene.objects[0].id!=id ||
           r.scene.frame || r.scene.objects[0].state!=id*10+3) return 114;
        if(route_request(&r,i-1,20)!=112 || route_request(&r,i,777)!=112) return 115;
        if(route_step(&r)||route_step(&r)||r.scene.frame!=2 ||
           r.scene.objects[0].state!=id*10+5) return 116;
        if(i==4) break;
        if(route_request(&r,i,id+10)||r.current!=id ||
           route_request(&r,i,id+10)!=112||route_step(&r)) return 117;
    }
    if(route_request(&r,4,99)||route_step(&r)!=40 || r.failed ||
       r.current!=40 || r.generation!=4 || r.scene.frame!=2 || route_step(&r)) return 118;
    if(route_request(&r,4,50)||route_step(&r)!=46||!r.failed||r.current!=40||
       r.generation!=4||route_step(&r)!=112||route_request(&r,4,10)!=112) return 120;
    return 0;
}
"""

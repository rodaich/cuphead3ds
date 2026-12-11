"""Create a tiny original serialized Unity v17 fixture (minimal type trees)."""
import struct

BASE=1<<40

def tree(nodes):
    strings=bytearray()
    offsets={}
    def offset(s):
        if s not in offsets:
            offsets[s]=len(strings)
            strings.extend(s.encode()+b"\0")
        return offsets[s]
    records=bytearray()
    for index,(level,typ,name,size) in enumerate(nodes):
        records.extend(struct.pack("<HBBIIiii",1,level,0,offset(typ),offset(name),size,index,0))
    return struct.pack("<ii",len(nodes),len(strings))+records+strings

def fixture():
    go_tree=[(0,"GameObject","Base",-1),(1,"bool","m_IsActive",1)]
    tr_tree=[(0,"Transform","Base",-1)]
    for typ,name in [("PPtr<GameObject>","m_GameObject"),("PPtr<Transform>","m_Father")]:
        tr_tree.extend([(1,typ,name,12),(2,"int","m_FileID",4),(2,"SInt64","m_PathID",8)])
    meta=bytearray(b"2017.4.9f1\0"+struct.pack("<i?i",5,True,2))
    for cid,nodes in [(1,go_tree),(4,tr_tree)]:
        meta.extend(struct.pack("<i?h",cid,False,-1)+bytes(16)+tree(nodes))
    data=bytearray()
    # Shuffled object IDs; transform path IDs are separate from GameObject IDs.
    objects=[]
    for i,parent,active in [(4,3,1),(2,1,1),(1,0,1),(3,1,0)]:
        objects.append((BASE+i,0,struct.pack("<?",bool(active))))
        objects.append((100+i,1,struct.pack("<iqiq",0,BASE+i,0,100+parent if parent else 0)))
    meta.extend(struct.pack("<i",len(objects)))
    for pid,typ,payload in objects:
        meta.extend(bytes((-len(meta)-20)%4))
        meta.extend(struct.pack("<qIIi",pid,len(data),len(payload),typ))
        data.extend(payload)
        data.extend(bytes((-len(data))%8))
    meta.extend(struct.pack("<ii",0,0)+b"\0")
    data_offset=(20+len(meta)+15)//16*16
    hdr=struct.pack(">IIII",len(meta),data_offset+len(data),17,data_offset)+bytes(4)
    return hdr+meta+bytes(data_offset-20-len(meta))+data

if __name__=="__main__":
    import argparse
    from pathlib import Path
    from unity_scene_bridge import import_scene
    parser=argparse.ArgumentParser()
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    asset=args.output/"generic-fixture.assets"
    asset.write_bytes(fixture())
    bindings={BASE+i:(1 if i%2 else 2,i*10) for i in range(1,5)}
    package,ids=import_scene(asset,bindings)
    from synthetic_scene_runtime import scene_bytes,FIXTURE_ROWS
    assert package==scene_bytes(FIXTURE_ROWS), "binary scene does not round-trip"
    (args.output/"synthetic-scene.bin").write_bytes(package)
    print("UNITY_SERIALIZED_V17_BRIDGE_PASS",ids)

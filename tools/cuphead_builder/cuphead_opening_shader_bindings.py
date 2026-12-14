"""Tie original managed Material writes to exact Unity 2017 shader binding rows.

The pass name table is the scope for serialized parameter IDs. The normalized
records preserve the encoded Unity values, not guessed PICA register numbers.
"""
# https://github.com/Perfare/AssetStudio/blob/master/AssetStudio/Classes/Shader.cs
KINDS=("vector","scalar","texture","vector","vector","vector","vector")


def require(ok,phase):
    if not ok:
        raise ValueError("opening_shader_binding_"+phase)


def text(value):
    require(type(value) is str and 0<len(value)<=512 and "\0" not in value,"names")
    return value


def integer(row,key,low=0,high=1<<20):
    value=row[key]
    require(type(value) is int and low<=value<=high,"row")
    return value


def rows(source,key):
    value=source[key]
    require(type(value) is list and len(value)<=2048 and
            all(isinstance(x,dict) for x in value),"row")
    return value


def names_for(authored):
    source=authored["m_NameIndices"]
    require(type(source) is list and len(source)<=4096,"names")
    result={}
    for entry in source:
        require(type(entry) in (list,tuple) and len(entry)==2,"names")
        name,index=entry
        require(type(index) is int and 0<=index<1<<31 and index not in result,"names")
        result[index]=text(name)
    require(len(set(result.values()))==len(result),"names")
    return result


def bindings(entry,names,expected):
    def name(row):
        n=integer(row,"m_NameIndex",high=(1<<31)-1)
        require(n in names,"scope")
        return names[n]
    out={}
    def assign(label,value):
        require(label not in out,"duplicate")
        out[label]=value
    def vectors(container,buffer):
        for row in rows(container,"m_VectorParams"):
            label=name(row)
            if label not in expected:
                continue
            dim=integer(row,"m_Dim",low=1,high=4)
            kind="scalar" if dim==1 else "vector"
            require(kind==expected[label] and integer(row,"m_ArraySize")==0,"type")
            assign(label,dict(kind=kind,index=integer(row,"m_Index"),dimension=dim,
                              unity_type=integer(row,"m_Type",high=127),buffer=buffer))
    vectors(entry,None)
    buffers={}
    for row in rows(entry,"m_ConstantBufferBindings"):
        label=name(row)
        require(label not in buffers,"duplicate")
        buffers[label]=integer(row,"m_Index")
    for group in rows(entry,"m_ConstantBuffers"):
        label=name(group)
        vectors(group,dict(name=label,slot=buffers.get(label),size=integer(group,"m_Size")))
    for row in rows(entry,"m_TextureParams"):
        label=name(row)
        if label not in expected:
            continue
        require(expected[label]=="texture","type")
        multi=row["m_MultiSampled"]
        require(type(multi) in (bool,int) and multi in (0,1),"row")
        assign(label,dict(kind="texture",index=integer(row,"m_Index"),
                          sampler=integer(row,"m_SamplerIndex",low=-1),
                          dimension=integer(row,"m_Dim",high=127),multisampled=bool(multi)))
    return out


def bind(tree,compiled,required):
    require(type(required) is tuple and len(required)==len(KINDS) and
            len(set(required))==len(KINDS),"properties")
    expected=dict(zip(map(text,required),KINDS,strict=True))
    authored=tree["m_ParsedForm"]["m_SubShaders"][0]["m_Passes"]
    require(len(authored)==len(compiled)==3,"passes")
    available=set()
    result=[]
    for original,shader_pass in zip(authored,compiled,strict=True):
        names=names_for(original)
        stage_outputs={}
        for stage,variants in shader_pass.items():
            entries=rows(original[stage],"m_SubPrograms")
            stages=[]
            for variant in variants:
                ordinal=integer(variant,"entry_index",high=len(entries)-1)
                entry=entries[ordinal]
                require((entry["m_BlobIndex"],entry["m_GpuProgramType"],entry["m_ShaderHardwareTier"])==
                        (variant["index"],variant["unity_type"],variant["tier"]),"variant")
                data=bindings(entry,names,expected)
                available.update(data)
                stages.append(dict(entry_index=ordinal,sha256=variant["sha256"],properties=data))
            stage_outputs[stage]=stages
        result.append(stage_outputs)
    return dict(passes=result,unresolved=tuple(n for n in required if n not in available))

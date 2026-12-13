"""Locate and strictly decode the original Resources-loaded Dialoguer wrapper.

The public result contains only counts and fixed diagnostics. Authored values
can be staged explicitly for the private builder, never for report artifacts.
This is input ingestion, not Dialoguer.Initialize or CLR XML serialization.
"""
import argparse
from collections import Counter
from contextlib import contextmanager, redirect_stderr, redirect_stdout
import io
import json
import re
from pathlib import Path

try:
    from .cuphead_collision_layout import Metadata, blob, identity, table_name, type_name
    from .cuphead_playerdata_dialogue_proof import DATA_MANAGER, prove_playerdata_dialogue
    from .cuphead_arm11_aot import read_methods
    from .cuphead_transform_list_proof import CLR, at, exact_body, same_assembly
    from .cuphead_stage_graph import LocalExternalResolver, generate_script_payload, resolve_reference, script_header
    from .cuphead_script_schema import ManagedScriptSchemas, SCHEMA_PHASES, ScriptSchemaError, VERSION
    from .cuphead_stage_index import data_directory
    from .cuphead_levels_private_data import exclusive_write
except ImportError:
    from cuphead_collision_layout import Metadata, blob, identity, table_name, type_name
    from cuphead_playerdata_dialogue_proof import DATA_MANAGER, prove_playerdata_dialogue
    from cuphead_arm11_aot import read_methods
    from cuphead_transform_list_proof import CLR, at, exact_body, same_assembly
    from cuphead_stage_graph import LocalExternalResolver, generate_script_payload, resolve_reference, script_header
    from cuphead_script_schema import ManagedScriptSchemas, SCHEMA_PHASES, ScriptSchemaError, VERSION
    from cuphead_stage_index import data_directory
    from cuphead_levels_private_data import exclusive_write

RESOURCE = "dialoguer_data_object"
GAME = "Assembly-CSharp.dll"
CORE = "UnityEngine.CoreModule.dll"
WRAPPER = ("DialoguerEditor", "DialogueEditorMasterObjectWrapper")
MANAGERS = ("globalgamemanagers", "globalgamemanagers.assets", "resources.assets")
BANKS = ("booleans","floats","strings")


class DialoguerResourceError(ValueError):
    pass


def need(ok,label):
    if not ok:
        raise DialoguerResourceError(label)


def verify_managed_resource(md, game, mono):
    prove_playerdata_dialogue(md,game,mono)
    body,_=exact_body(md.game,game,DATA_MANAGER,0x4686,"Initialize","000001")
    key=getattr(body[0].operand,"value",0)
    need(key>>24==0x70,"dialoguer_wrong_resource_key_token")
    item=md.game.net.user_strings.get(key & 0xffffff)
    need(item is not None and item.value==RESOURCE,"dialoguer_wrong_resource_key")
    gt=md.game.net.mdtables
    wrapper=at(gt,"TypeDef",0xb45)
    field=at(gt,"Field",0x4bf7)
    need(type_name(wrapper)==".".join(WRAPPER) and table_name(wrapper.Extends)=="TypeRef"
         and type_name(wrapper.Extends.row)=="UnityEngine.ScriptableObject"
         and any(e.row is field for e in wrapper.FieldList) and str(field.Name)=="data"
         and blob(field.Signature).hex()=="0612ad10" and not field.Flags.fdStatic,
         "dialoguer_wrong_authored_wrapper_layout")
    core_path=md.directory/CORE
    need(core_path.is_file() and not core_path.is_symlink(),"dialoguer_core_assembly_required")
    core=md.load(core_path).net.mdtables
    assembly=at(core,"Assembly",1)
    method=at(gt,"MemberRef",0x612)
    need(identity(assembly)[0]=="UnityEngine.CoreModule" and
         same_assembly(wrapper.Extends.row.ResolutionScope,assembly,"UnityEngine.CoreModule") and
         str(method.Name)=="Load" and blob(method.Signature).hex()=="00011282050e" and
         table_name(method.Class)=="TypeRef" and type_name(method.Class.row)=="UnityEngine.Resources"
         and same_assembly(method.Class.row.ResolutionScope,assembly,"UnityEngine.CoreModule"),
         "dialoguer_wrong_unity_resources_scope")
    return item.value


def container_rows(container):
    # UnityPy may expose maps as ordered pairs; reject collapsed dictionary
    # representations because they no longer prove absence of duplicate keys.
    need(isinstance(container,list) and len(container)<=1000000,"dialoguer_resource_table_shape")
    for entry in container:
        need(isinstance(entry,(list,tuple)) and len(entry)==2 and type(entry[0]) is str,
             "dialoguer_resource_entry_shape")
        yield entry[0],entry[1]


def lookup_resource(managers,key):
    candidates=[]
    for owner, tree in managers:
        need(isinstance(tree,dict),"dialoguer_resource_manager_shape")
        for name,pointer in container_rows(tree.get("m_Container")):
            if name.casefold()==key.casefold():
                need(name==key,"dialoguer_resource_key_case_unverified")
                candidates.append((owner,pointer))
    need(len(candidates)==1,"dialoguer_resource_key_not_unique")
    return candidates[0]


@contextmanager
def resource_phase(label):
    """Do not surface third-party/raw-data exception messages in CI."""
    try:
        yield
    except DialoguerResourceError:
        raise
    except Exception:
        raise DialoguerResourceError(label) from None


class Resources:
    def __init__(self,data,loader):
        self.resolver=LocalExternalResolver(data,loader,ManagedScriptSchemas(data))
        self.trees={}
        self.manager_paths=[]
        for name in MANAGERS:
            matches=self.resolver.entries.get(name,[])
            need(len(matches)<=1,"dialoguer_ambiguous_manager_file")
            if not matches:
                continue
            path=matches[0]
            need(path.is_file() and not path.is_symlink()
                 and path.resolve(strict=True).parent==self.resolver.data,
                 "dialoguer_unverified_manager_file")
            need(self.resolver._load(path) is not None,"dialoguer_unreadable_manager_file")
            self.resolver.paths_by_name[path.name]=path
            self.manager_paths.append(path)

    def manager_trees(self):
        for p in self.manager_paths:
            for pid,label in self.resolver.cache[p].items():
                if label=="ResourceManager":
                    node=(p.name,pid)
                    yield node,self.read(node)

    def reader(self,node):
        r=self.resolver
        p=r.paths_by_name[node[0]]
        return p,r.readers[p][node[1]]

    def read(self,node,generated=False):
        if node not in self.trees:
            r=self.resolver
            path,obj=self.reader(node)
            need(isinstance(obj.assets_file.unity_version,str) and VERSION.fullmatch(obj.assets_file.unity_version),
                 "dialoguer_unverified_unity_version")
            try:
                tree=obj.read_typetree(check_read=True)
                # A stripped script type tree can successfully decode only
                # engine metadata. It is not evidence of the authored fields.
                if generated and isinstance(tree,dict) and "data" not in tree:
                    raise DialoguerResourceError("dialoguer_stripped_script_tree")
            except Exception:
                need(generated and obj.type.name=="MonoBehaviour","dialoguer_unverified_typetree")
                with resource_phase("dialoguer_script_header_unverified"):
                    header=script_header(obj)
                with resource_phase("dialoguer_script_schema_decode_unverified"):
                    try:
                        tree,_=generate_script_payload(obj,header,r.cache[path],r.external_lists[path],
                                                       r.readers[path],r,r.schemas)
                    except ScriptSchemaError as exc:
                        label=str(exc)
                        if label in SCHEMA_PHASES or label in {"monoscript_reference_unverified","unity_2017_version_unverified",
                                     "managed_directory_unverified","monoscript_identity_missing",
                                     "monoscript_identity_invalid","managed_script_type_unverified",
                                     "ambiguous_managed_assembly","generator_header_mismatch",
                                     "missing_or_ambiguous_custom_schema","invalid_stock_header",
                                     "generated_payload_mismatch"}:
                            raise DialoguerResourceError("dialoguer_script_schema_"+label) from None
                        raise
                    except ValueError as exc:
                        if re.fullmatch(r"Expected to read [0-9]+ bytes, but only read [0-9]+ bytes",str(exc)):
                            raise DialoguerResourceError("dialoguer_script_schema_byte_extent_unverified") from None
                        raise
            need(isinstance(tree,dict),"dialoguer_unverified_typetree")
            self.trees[node]=tree
        return self.trees[node]

    def resolve_pointer(self,node,pointer):
        need(isinstance(pointer,dict),"dialoguer_unverified_pointer")
        fid,pid=pointer.get("m_FileID"),pointer.get("m_PathID")
        r=self.resolver
        p=r.paths_by_name[node[0]]
        return resolve_reference("",fid,pid,r.cache[p],r.external_lists[p],r)

    def follow(self,node,pointer,kind):
        ref=self.resolve_pointer(node,pointer)
        need(ref["status"] in ("resolved_local","resolved_external") and ref.get("target_type")==kind,
             "dialoguer_unresolved_scoped_pointer")
        return ref.get("target_file",node[0]),ref["path_id"]

    def wrapper(self,owner,pointer):
        wrapper=self.follow(owner,pointer,"MonoBehaviour")
        payload=self.read(wrapper,generated=True)
        script=self.follow(wrapper,payload.get("m_Script"),"MonoScript")
        scope=self.read(script)
        need(scope.get("m_AssemblyName") in ("Assembly-CSharp",GAME)
             and (scope.get("m_Namespace"),scope.get("m_ClassName"))==WRAPPER
             and payload.get("m_GameObject")=={"m_FileID":0,"m_PathID":0},
             "dialoguer_resource_wrapper_script_unverified")
        return payload.get("data")


def authored_payload(data):
    need(isinstance(data,dict) and all(k in data for k in ("globals","dialogues","themes")),
         "dialoguer_master_payload_shape")
    globals_=data["globals"]
    need(isinstance(globals_,dict),"dialoguer_globals_payload_shape")
    groups={}
    for key in BANKS:
        bank=globals_.get(key)
        raw=bank.get("variables") if isinstance(bank,dict) else None
        need(isinstance(raw,list) and len(raw)<=4096,"dialoguer_authored_values_shape")
        for v in raw:
            need(isinstance(v,dict) and type(v.get("id")) is int
                 and isinstance(v.get("name"),str) and isinstance(v.get("variable"),str),
                 "dialoguer_authored_variable_shape")
        groups[key]=len(raw)
    dialogues=data["dialogues"]
    theme_holder=data["themes"]
    themes=theme_holder.get("themes") if isinstance(theme_holder,dict) else None
    need(isinstance(dialogues,list) and len(dialogues)<=1024 and all(isinstance(d,dict) for d in dialogues)
         and isinstance(themes,list) and len(themes)<=1024 and all(isinstance(t,dict) for t in themes),
         "dialoguer_authored_graph_shape")
    return {"status":"verified_original_dialoguer_resource_input", "variables":groups,
            "dialogue_count":len(dialogues),"theme_count":len(themes),
            "covers_initialize_handlers":False,"covers_serialized_runtime_state":False}


def read_original(install, methods, loader=None):
    if loader is None:
        import UnityPy
        loader=UnityPy.load
    with resource_phase("dialoguer_install_layout_unverified"):
        data=data_directory(install)
    managed=data/"Managed"/GAME
    need(managed.is_file() and not managed.is_symlink(),"dialoguer_game_assembly_required")
    with resource_phase("dialoguer_managed_image_unverified"):
        md=Metadata(managed)
        try:
            with resource_phase("dialoguer_managed_audit_unverified"):
                game_methods,mono_methods=read_methods(methods,GAME),read_methods(methods,CLR)
            with resource_phase("dialoguer_managed_resource_scope_unverified"):
                key=verify_managed_resource(md,game_methods,mono_methods)
        finally:
            md.close()
    with resource_phase("dialoguer_resource_namespace_unverified"):
        resources=Resources(data,loader)
    with resource_phase("dialoguer_resource_manager_decode_unverified"):
        manager,pointer=lookup_resource(resources.manager_trees(),key)
    with resource_phase("dialoguer_script_payload_decode_unverified"):
        payload=resources.wrapper(manager,pointer)
    with resource_phase("dialoguer_authored_payload_unverified"):
        return authored_payload(payload),payload



def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("install",type=Path)
    p.add_argument("methods_audit",type=Path)
    p.add_argument("--private-output",type=Path)
    a=p.parse_args(argv)
    try:
        # Third-party schema exceptions may include original field contents.
        with redirect_stderr(io.StringIO()),redirect_stdout(io.StringIO()):
            report,payload=read_original(a.install,a.methods_audit)
            if a.private_output:
                private=json.dumps(payload,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
                need(len(private)<=64*1024**2,"dialoguer_private_payload_budget")
                exclusive_write(a.private_output,private)
    except DialoguerResourceError as exc:
        print(json.dumps({"status":"original_dialoguer_resource_unverified","reason":str(exc)}))
        return 1
    except Exception:
        print('{"status":"original_dialoguer_resource_unverified","reason":"dialoguer_original_metadata_or_data_unverified"}')
        return 1
    print(json.dumps(report,sort_keys=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())

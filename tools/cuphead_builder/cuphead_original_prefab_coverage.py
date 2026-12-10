"""Inventory proof gaps of the original private prefab, without printing identities."""
import argparse
from collections import Counter
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path

try:
    from . import cuphead_original_player_prefab_registry as registry
    from . import cuphead_prefab_binding as bind
except ImportError:
    import cuphead_original_player_prefab_registry as registry
    import cuphead_prefab_binding as bind


@dataclass(frozen=True)
class PrefabCoverage:
    total_rows: int
    managed_verified_rows: int
    native_verified_rows: int
    missing_managed: tuple = field(repr=False)
    missing_native: tuple = field(repr=False)

    def safe_summary(self):
        return dict(status="original_prefab_abi_inventory",
                    total_rows=self.total_rows,
                    managed_verified_rows=self.managed_verified_rows,
                    native_verified_rows=self.native_verified_rows,
                    missing_managed_rows=sum(count for _,count in self.missing_managed),
                    missing_managed_types=len(self.missing_managed),
                    missing_native_rows=sum(count for _,count in self.missing_native),
                    missing_native_types=len(self.missing_native),
                    covers_runtime_instantiation=False)


def inventory(plan, proof, *, engine_sizes=None):
    """Count existing proofs; returned missing scopes are private-only."""
    bind.need(isinstance(plan,dict) and plan.get("status")=="verified_original_player_template_structure"
              and plan.get("covers_runtime_instantiation") is False
              and plan.get("covers_reference_materialization") is False,"prefab_coverage_unverified_plan")
    engine_sizes = {} if engine_sizes is None else engine_sizes
    bind.need(isinstance(engine_sizes,dict) and set(engine_sizes)<=set(bind.ENGINE_TAGS)
              and all(bind.size_ok(size) for size in engine_sizes.values()),"prefab_coverage_bad_native_registry")
    managed=bind.managed_layout_index((proof.player_input,),proof.assembly_sha256)
    bind.register_authoritative_components(proof.capabilities,proof.assembly_sha256,managed)
    owners=plan.get("owners")
    bind.need(isinstance(owners,list) and 0<len(owners)<=bind.BATCH_LIMIT//2
              and all(isinstance(row,dict) and isinstance(row.get("components"),list) for row in owners)
              and len(owners)+sum(len(row["components"]) for row in owners)<=bind.BATCH_LIMIT,
              "prefab_coverage_bad_rows")
    missing_managed,missing_native=Counter(),Counter()
    verified_managed=verified_native=total=0
    seen=set()

    def take(identity, kinds=None):
        key=bind.scoped_identity(identity,kinds)
        bind.need(key[:2] not in seen,"prefab_coverage_duplicate_identity")
        seen.add(key[:2])
        return key

    for row in owners:
        take(row.get("owner"),{"GameObject"})
        total+=1
        if "GameObject" in engine_sizes:
            verified_native+=1
        else:
            missing_native["GameObject"]+=1
        for index,component in enumerate(row["components"]):
            bind.need(isinstance(component,dict) and type(component.get("ordinal")) is int
                      and component["ordinal"]==index,"prefab_coverage_bad_rows")
            kind=take(component.get("identity"))[2]
            total+=1
            script=component.get("script")
            if kind=="MonoBehaviour":
                bind.need(isinstance(script,(tuple,list)) and len(script)==4
                          and all(isinstance(value,str) for value in script[:3]),
                          "prefab_coverage_unverified_script")
                bind.scoped_identity(script[3],{"MonoScript"})
                assembly,namespace,name=script[:3]
                scope=(assembly+".dll" if assembly==registry.ASSEMBLY[:-4] else assembly,namespace,name)
                if scope in managed:
                    verified_managed+=1
                else:
                    missing_managed[scope]+=1
            else:
                bind.need(script is None and kind!="GameObject","prefab_coverage_bad_rows")
                if kind in engine_sizes:
                    verified_native+=1
                else:
                    missing_native[kind]+=1
    return PrefabCoverage(total,verified_managed,verified_native,
                          tuple(sorted(missing_managed.items())),tuple(sorted(missing_native.items())))


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_plan",type=Path)
    parser.add_argument("managed_index",type=Path)
    parser.add_argument("game_dll",type=Path)
    parser.add_argument("--probe-native",action="store_true")
    parser.add_argument("--verify-scalar-arm11",metavar="COMPILER")
    args=parser.parse_args(argv)
    stage="input"
    try:
        aud=json.loads(args.managed_index.read_text(encoding="utf-8"))
        private=json.loads(args.private_plan.read_text(encoding="utf-8"))
        bind.need(private.get("schema")==1,"prefab_coverage_bad_schema")
        with args.game_dll.open("rb") as handle:
            digest=hashlib.file_digest(handle,"sha256").hexdigest()
        bind.need([r.get("sha256") for r in aud["assemblies"] if r.get("file")==registry.ASSEMBLY]==[digest],
                  "prefab_coverage_unverified_digest")
        stage="managed_registry"
        proof=registry.compose_player_registry(args.game_dll,digest,plan=private["plan"])
        engine_sizes=None
        if args.probe_native:
            stage="native_abi"
            try:
                from .cuphead_prefab_engine_abi import probe_native_prefab_engine_sizes
            except ImportError:
                from cuphead_prefab_engine_abi import probe_native_prefab_engine_sizes
            engine_sizes=probe_native_prefab_engine_sizes()
        stage="coverage"
        summary=inventory(private["plan"],proof,engine_sizes=engine_sizes).safe_summary()
        summary["authenticated_extension_types"]=len(proof.extensions)
        # Separate import keeps the planner and public count report acyclic.
        try:
            from .cuphead_prefab_scalar_source import bind_scalar_rows, execute_scalar_writes_arm11
        except ImportError:
            from cuphead_prefab_scalar_source import bind_scalar_rows, execute_scalar_writes_arm11
        stage="scalar_binding"
        scalars=bind_scalar_rows(private["plan"],proof)
        summary.update(strict_scalar_components=scalars.captured_component_count,
                       bound_scalar_writes=len(scalars.writes),
                       unbound_scalar_words=scalars.unbound_word_count)
        if args.verify_scalar_arm11:
            stage="scalar_arm11"
            summary["arm11_verified_authored_scalar_writes"]=execute_scalar_writes_arm11(
                scalars,args.verify_scalar_arm11)
    except Exception:
        failure=dict(status="original_prefab_abi_inventory_unverified")
        if args.verify_scalar_arm11:
            # Both fields are fixed labels. Do not print exception messages,
            # compiler diagnostics, asset paths or player-prefab values.
            failure["stage"]=stage
        print(json.dumps(failure,separators=(",",":")))
        return 1
    print(json.dumps(summary,sort_keys=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())

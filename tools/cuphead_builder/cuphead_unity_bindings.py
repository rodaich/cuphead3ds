#!/usr/bin/env python3
"""Resolve Unity MonoBehaviour -> MonoScript -> managed C# class links."""
import argparse
import collections
import csv
import json
import pathlib
import sys

PRIORITY = {
    "LevelPlayerMotor", "LevelPlayerController", "LevelPlayerWeaponManager",
    "LevelPlayerParryController", "LevelPlayerAnimationController", "PlayerInput",
    "PlayerStatsManager", "PlayerCameraController", "MapPlayerMotor",
    "MapPlayerLadderManager", "LevelAudio", "LevelHUDPlayerHealth",
}

def analyze(audit_dir, output_dir):
    root = pathlib.Path(audit_dir)
    out = pathlib.Path(output_dir)
    typetrees = root / "CUPHEAD-UNITY-TYPETREES.jsonl"
    graph_path = root / "CUPHEAD-SCENE-GRAPH.json"
    type_index_path = root / "CUPHEAD-MANAGED-TYPE-INDEX.json"
    for path in (typetrees, graph_path):
        if not path.is_file():
            raise FileNotFoundError(str(path))

    script_by_path_id = {}
    typetree_lines = 0
    typetree_errors = 0
    with typetrees.open("r", encoding="utf-8") as stream:
        for line in stream:
            typetree_lines += 1
            try:
                obj = json.loads(line)
            except (ValueError, TypeError):
                typetree_errors += 1
                continue
            if obj.get("type") != "MonoScript":
                continue
            tree = obj.get("typetree") or {}
            class_name = tree.get("m_ClassName") or obj.get("name")
            path_id = obj.get("path_id")
            if class_name and path_id is not None:
                value = {
                    "class_name": class_name,
                    "namespace": tree.get("m_Namespace", ""),
                    "assembly": tree.get("m_AssemblyName", ""),
                    "mono_script_container": obj.get("container_path", ""),
                }
                existing = script_by_path_id.get(path_id)
                if existing and existing != value:
                    raise ValueError("Ambiguous MonoScript path_id %s: %r / %r" % (path_id, existing, value))
                script_by_path_id[path_id] = value

    graph = json.loads(graph_path.read_text(encoding="utf-8"))
    gameobjects = {
        (obj.get("container_path"), obj.get("path_id")): obj
        for obj in graph.get("gameobjects", [])
    }
    links = []
    unresolved = []
    by_class = collections.Counter()
    by_container = collections.Counter()
    for component in graph.get("script_components", []):
        container = component.get("container_path", "")
        component_path_id = component.get("path_id")
        script_path_id = component.get("script_path_id")
        script = script_by_path_id.get(script_path_id)
        if not script:
            unresolved.append({
                "container_path": container,
                "component_path_id": component_path_id,
                "script_file_id": component.get("script_file_id"),
                "script_path_id": script_path_id,
            })
            continue
        go_ref = next((ref for ref in component.get("references", [])
                       if ref.get("field") == "$.m_GameObject"), None)
        go = gameobjects.get((container, go_ref.get("path_id"))) if go_ref else None
        record = {
            "container_path": container,
            "component_path_id": component_path_id,
            "script_path_id": script_path_id,
            **script,
            "gameobject_path_id": go_ref.get("path_id") if go_ref else None,
            "gameobject_name": go.get("name", "") if go else "",
            "gameobject_active": go.get("active") if go else None,
        }
        links.append(record)
        by_class[script["class_name"]] += 1
        by_container[container] += 1

    managed_classes = {}
    if type_index_path.is_file():
        type_index = json.loads(type_index_path.read_text(encoding="utf-8"))
        for item in type_index.get("classes", []):
            full_name = item.get("full_name") or item.get("name")
            if full_name:
                managed_classes[full_name] = item

    linked_names = {x["class_name"] for x in links}
    class_details = []
    for name in sorted(linked_names | PRIORITY):
        item = managed_classes.get(name)
        if item:
            class_details.append({
                "full_name": item.get("full_name", name),
                "assembly": item.get("assembly", ""),
                "fields": item.get("fields", []),
                "methods": item.get("methods", []),
                "has_scene_instance": name in linked_names,
                "scene_instance_count": by_class.get(name, 0),
                "priority": name in PRIORITY,
            })

    summary = {
        "schema": 1,
        "typetree_jsonl_lines_read": typetree_lines,
        "typetree_jsonl_parse_errors": typetree_errors,
        "unique_monoscript_path_ids": len(script_by_path_id),
        "scene_graph_script_components": len(graph.get("script_components", [])),
        "resolved_script_bindings": len(links),
        "unresolved_script_components": len(unresolved),
        "distinct_bound_classes": len(linked_names),
        "classes_with_instance_counts": dict(by_class.most_common()),
        "resolved_bindings_by_container": dict(by_container.most_common()),
        "priority_classes_found_in_managed_index": [
            name for name in sorted(PRIORITY) if name in managed_classes
        ],
        "limitations": [
            "Only links with a script_path_id exposed by the scene graph can be resolved.",
            "Unresolved MonoBehaviour entries are retained with their path IDs; no class name is guessed.",
            "MonoScript path_id resolution is checked for collisions and fails rather than silently choosing an ambiguous class.",
            "The output is static evidence from serialized Unity data; it does not execute C# or prove native runtime compatibility.",
        ],
    }
    out.mkdir(parents=True, exist_ok=True)
    report = {
        "summary": summary,
        "script_bindings": sorted(links, key=lambda x: (
            x["container_path"], x.get("gameobject_name", ""), x["class_name"], x["component_path_id"]
        )),
        "unresolved_components": unresolved,
        "managed_class_details": class_details,
    }
    (out / "CUPHEAD-UNITY-SCRIPT-BINDINGS.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with (out / "CUPHEAD-UNITY-SCRIPT-BINDINGS.csv").open("w", encoding="utf-8", newline="") as stream:
        fields = ["container_path", "class_name", "namespace", "assembly", "gameobject_name",
                  "gameobject_active", "gameobject_path_id", "component_path_id", "script_path_id"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for item in report["script_bindings"]:
            writer.writerow({field: item.get(field) for field in fields})
    (out / "CUPHEAD-UNITY-UNRESOLVED-COMPONENTS.json").write_text(
        json.dumps(unresolved, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines = [
        "# Cuphead — Unity script binding report", "",
        "- MonoScript path IDs: **%s**" % summary["unique_monoscript_path_ids"],
        "- MonoBehaviour components in scene graph: **%s**" % summary["scene_graph_script_components"],
        "- Resolved MonoBehaviour → MonoScript links: **%s**" % summary["resolved_script_bindings"],
        "- Unresolved components: **%s**" % summary["unresolved_script_components"],
        "- Distinct bound managed classes: **%s**" % summary["distinct_bound_classes"],
        "", "## Bound script classes", "",
        "| Class | Instances | Assembly |",
        "|---|---:|---|",
    ]
    for name, count in by_class.most_common():
        assembly = next((x["assembly"] for x in links if x["class_name"] == name), "")
        lines.append("| %s | %s | %s |" % (name, count, assembly))
    lines += ["", "## Priority gameplay classes", ""]
    for item in class_details:
        if item["priority"]:
            lines.append("- %s: %s methods, %s fields; scene instances: %s" % (
                item["full_name"], len(item["methods"]), len(item["fields"]), item["scene_instance_count"]
            ))
    lines += ["", "## Limitations", ""] + ["- " + x for x in summary["limitations"]]
    (out / "CUPHEAD-UNITY-SCRIPT-BINDINGS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return report

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit_dir", help="Extracted Cuphead full audit directory")
    parser.add_argument("--output", default="output/CupheadUnityBindings")
    args = parser.parse_args(argv)
    analyze(args.audit_dir, args.output)
    return 0

if __name__ == "__main__":
    sys.exit(main())

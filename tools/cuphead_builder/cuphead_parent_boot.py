"""Choose an authoritative parent-first plan from exact local Unity references."""
from collections import Counter, deque


class ParentBootError(ValueError):
    pass


def require(ok, label):
    if not ok:
        raise ParentBootError(label)


def plan_parents(local_nodes):
    index = {node["path_id"]: node for node in local_nodes}
    require(len(index) == len(local_nodes), "duplicate_original_object_identity")
    pending, component_slots = {}, Counter()
    for node in local_nodes:
        if node["type"] == "GameObject":
            for ref in node.get("components", ()):
                if ref.get("status") == "resolved_local" and ref.get("target_type") in ("Transform", "RectTransform"):
                    component_slots[node["path_id"], ref["path_id"]] += 1
    owners, child_links = set(), {}
    for node in local_nodes:
        kind = node["type"]
        if kind not in ("Transform", "RectTransform"):
            continue
        require(kind == "Transform", "unsupported_transform_subclass")
        pid, tree = node["path_id"], node.get("hierarchy")
        require(node["status"] == "decoded" and isinstance(tree, dict), "unverified_original_transform")
        owner, father = tree.get("game_object"), tree.get("parent")
        require(owner is not None and owner.get("status") == "resolved_local"
                and owner.get("target_type") == "GameObject"
                and owner["path_id"] in index and index[owner["path_id"]]["type"] == "GameObject",
                "unverified_transform_owner")
        go = owner["path_id"]
        require(go not in owners and component_slots[go, pid] == 1, "ambiguous_transform_owner")
        owners.add(go)
        require(father is not None and father.get("status") in {"null", "resolved_local"},
                "unverified_transform_parent")
        parent = father["path_id"] if father["status"] == "resolved_local" else None
        children = []
        for child in tree.get("children", ()):
            require(child.get("status") == "resolved_local" and child.get("target_type") == "Transform",
                    "unverified_transform_child")
            children.append(child["path_id"])
        require(len(set(children)) == len(children), "duplicate_transform_child")
        pending[pid] = (go, parent)
        child_links[pid] = children
    require(bool(pending), "no_authoritative_transforms")

    counts = Counter()
    for pid, children in child_links.items():
        for child in children:
            require(child in pending and pending[child][1] == pid, "nonreciprocal_transform_child")
            counts[child] += 1
    roots = []
    for pid, (_, parent) in pending.items():
        if parent is None:
            require(counts[pid] == 0, "root_listed_as_child")
            roots.append(pid)
        else:
            require(parent in pending and counts[pid] == 1, "nonreciprocal_transform_parent")
    queue, ordered, position = deque(sorted(roots)), [], {}
    while queue:
        pid = queue.popleft()
        go, parent = pending[pid]
        position[pid] = len(ordered)
        ordered.append({"transform_path_id": pid, "owner_path_id": go,
                        "parent_index": position[parent] if parent is not None else None})
        queue.extend(child_links[pid])
    require(len(ordered) == len(pending), "transform_cycle_or_unreachable_root")
    return ordered


def plan_active_self(rows, local_nodes):
    owners = {node["path_id"]: node for node in local_nodes if node["type"] == "GameObject"}
    flags = []
    for row in rows:
        node = owners.get(row["owner_path_id"], {})
        fields = node.get("fields")
        raw = fields.get("m_IsActive") if isinstance(fields, dict) else None
        require(node.get("status") == "decoded" and
                (type(raw) is bool or (type(raw) is int and raw in (0, 1))),
                "unverified_original_gameobject_active_self")
        flags.append(int(raw))
    return flags

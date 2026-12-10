"""Bounded traversal of verified file-scoped Unity stage references."""
from collections import Counter, deque


def expand_stage_closure(seeds, load_node, *, max_nodes=4096, max_edges=65536,
                         include_target=None):
    if any(type(x) is not int or x <= 0 for x in (max_nodes, max_edges)):
        raise ValueError("closure budgets must be positive integers")
    queued, queue, nodes, issues = {}, deque(), [], Counter()
    excluded = Counter()
    edges = 0
    truncated = False

    def follow(ref, source):
        nonlocal edges, truncated
        if edges >= max_edges:
            truncated = True
            issues["edge_budget"] += 1
            return False
        edges += 1
        status = ref.get("status")
        if status == "null":
            return True
        if status not in {"resolved_local", "resolved_external"}:
            issues[ref.get("reason") or status or "invalid_reference"] += 1
            return True
        file = source if status == "resolved_local" else ref.get("target_file")
        pid, kind = ref.get("path_id"), ref.get("target_type")
        if (not isinstance(file, str) or not file or any(c in file for c in "/\\:")
                or file in (".", "..") or type(pid) is not int or not pid
                or not isinstance(kind, str) or not kind):
            issues["invalid_target_identity"] += 1
            return True
        if include_target is not None and not include_target(kind):
            excluded[kind] += 1
            return True
        key = (file, pid)
        if key in queued:
            if queued[key] != kind:
                issues["conflicting_target_type"] += 1
        elif len(queued) >= max_nodes:
            if not truncated:
                issues["node_budget"] += 1
            truncated = True
        else:
            queued[key] = kind
            queue.append(key)
        return True

    for ref in seeds:
        if not follow(ref, None):
            break
    while queue and edges < max_edges:
        file, pid = queue.popleft()
        try:
            node = load_node(file, pid)
            if node.get("type") != queued[(file, pid)]:
                issues["decoded_type_mismatch"] += 1
                continue
            status = node.get("status")
            if status not in {"decoded", "script_generated"}:
                issues[status or "missing_decode_status"] += 1
            row = {"file": file, "path_id": pid, "type": node["type"], "status": status, "references": []}
            if "fields" in node:
                row["fields"] = node["fields"]
            nodes.append(row)
            for ref in node["references"]:
                if not follow(ref, file):
                    break
                row["references"].append(ref)
        except Exception as exc:
            issues["object_load_error:" + type(exc).__name__] += 1
    if queue and not issues["edge_budget"]:
        truncated = True
        issues["edge_budget"] += 1
    result = {"complete": not issues and not queue and not truncated, "truncated": truncated,
              "nodes": nodes, "edges_examined": edges, "queued_unexpanded": len(queue),
              "issue_counts": dict(sorted(issues.items()))}
    if include_target is not None:
        result["selected_frontier_complete"] = result["complete"]
        result["complete"] = False  # This is never evidence of full-stage closure.
        result["excluded_reference_types"] = dict(sorted(excluded.items()))
    return result

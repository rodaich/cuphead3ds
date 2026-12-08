#!/usr/bin/env python3
"""Generate a Cuphead managed-code and Unity dependency map from a full audit."""
import argparse, collections, csv, json, pathlib, re, sys, zipfile

RULES = {
 "player_core":[r"^LevelPlayerMotor$",r"^LevelPlayerController$",r"^LevelPlayerAnimationController$",r"^LevelPlayerWeaponManager$",r"^LevelPlayerParryController$",r"^PlayerInput$",r"^PlayerDamageReceiver$",r"^PlayerStatsManager$"],
 "world_map":[r"^MapPlayerController$",r"^MapLevelLoader$",r"^Map.*(Controller|Loader|Manager)$"],
 "save_progression":[r"^PlayerData$",r"^.*Save.*(Manager|Data|File)$",r"^.*Progress.*(Manager|Data)$"],
 "pause_ui":[r"^LevelPauseGUI$",r"^.*Pause.*(GUI|Menu|Controller)$"],
 "level_flow":[r"^.*Level.*(Manager|Loader|Controller|State)$",r"^.*Scene.*(Loader|Manager)$"],
 "enemy_logic":[r"^Enemy$",r"^.*Enemy.*",r"^.*Projectile$",r"^.*Minion.*"],
 "boss_logic":[r"^Boss$",r"^.*Boss.*"],
 "input":[r"^PlayerInput$",r"^.*Input.*(Manager|Controller|Handler)$"],
 "audio":[r"^.*(Audio|Sound|Music).*(Manager|Controller|Player|Handler)$"],
 "animation_vfx":[r"^.*(Animation|Animator|Particle|Effect|VFX).*(Manager|Controller|Handler)$"],
 "physics_collision":[r"^.*(Collider|Collision|Physics|Hitbox|DamageReceiver).*$"],
}
PRIORITY=["LevelPlayerMotor","LevelPlayerController","LevelPlayerWeaponManager","LevelPlayerParryController","LevelPlayerAnimationController","PlayerInput","PlayerDamageReceiver","PlayerStatsManager","MapPlayerController","MapLevelLoader","PlayerData","LevelPauseGUI"]
CALLS={"call","callvirt","newobj","ldftn","ldvirtftn","jmp"}

def load(path):
 with open(path,encoding="utf-8") as f: return json.load(f)

def classify(name):
 simple=name.rsplit(".",1)[-1]
 return [s for s,patterns in RULES.items() if any(re.match(p,simple,re.I) for p in patterns)]

def symbol_target(symbol):
 if not isinstance(symbol,str) or "::" not in symbol: return None
 typ,method=symbol.rsplit("::",1)
 return (typ.strip(),method.strip()) if typ.strip() and method.strip() else None

def analyze(root,out):
 root=pathlib.Path(root); out=pathlib.Path(out)
 required=["CUPHEAD-MANAGED-TYPE-INDEX.json","CUPHEAD-MANAGED-METHODS.jsonl"]
 missing=[n for n in required if not (root/n).is_file()]
 if missing: raise RuntimeError("Arquivos obrigatórios ausentes: "+", ".join(missing))
 summary=load(root/"CUPHEAD-AUDIT-SUMMARY.json") if (root/"CUPHEAD-AUDIT-SUMMARY.json").is_file() else {}
 ti=load(root/required[0]); classes=ti.get("classes",[])
 class_methods={}; class_fields={}; assemblies={}; system_classes=collections.defaultdict(set); class_lookup=collections.defaultdict(list)
 for c in classes:
  full=c.get("full_name") or ".".join(x for x in (c.get("namespace"),c.get("name")) if x)
  if not full: continue
  class_methods[full]=set(c.get("methods") or []); class_fields[full]=c.get("fields") or []; assemblies[full]=c.get("assembly","")
  class_lookup[full].append(c); class_lookup[full.rsplit(".",1)[-1]].append(c)
  for system in classify(full): system_classes[system].add(full)
 priority_records=collections.defaultdict(list); edges=collections.Counter(); incoming=collections.Counter(); outgoing=collections.Counter(); system_il=collections.Counter(); status=collections.Counter(); per_assembly=collections.Counter(); records=0
 with open(root/"CUPHEAD-MANAGED-METHODS.jsonl",encoding="utf-8") as f:
  for line in f:
   if not line.strip(): continue
   try: m=json.loads(line)
   except Exception: continue
   records+=1; asm=m.get("assembly",""); typ=m.get("type",""); method=m.get("name","")
   per_assembly[asm]+=1; status[m.get("body_status","unknown")]+=1
   if not typ: continue
   simple=typ.rsplit(".",1)[-1]; is_priority=simple in PRIORITY
   matched=[s for s,members in system_classes.items() if typ in members]
   if not is_priority and not matched: continue
   instructions=m.get("instructions") or []; calls=[]
   for ins in instructions:
    if ins.get("opcode") not in CALLS: continue
    operand=ins.get("operand") or {}; target=symbol_target(operand.get("symbol"))
    if not target: continue
    target_type,target_method=target
    edges[(typ,target_type)]+=1; outgoing[typ]+=1; incoming[target_type]+=1
    if is_priority and len(calls)<100: calls.append({"opcode":ins.get("opcode"),"target_type":target_type,"target_method":target_method})
   if is_priority:
    priority_records[typ].append({"assembly":asm,"type":typ,"name":method,"rva":m.get("rva"),"body_status":m.get("body_status"),"instruction_count":len(instructions),"calls":calls})
   for system in matched: system_il[system]+=1
 scene=load(root/"CUPHEAD-SCENE-GRAPH.json") if (root/"CUPHEAD-SCENE-GRAPH.json").is_file() else {}
 object_counts=collections.Counter(); mono=[]
 csv_path=root/"CUPHEAD-OBJECT-INDEX.csv"
 if csv_path.is_file():
  with open(csv_path,encoding="utf-8-sig",newline="") as f:
   for row in csv.DictReader(f):
    object_counts[(row.get("category") or "unknown",row.get("type") or "unknown")]+=1
    if row.get("type")=="MonoScript" and row.get("name"): mono.append(row.get("name").strip())
 matches=[]
 for name,n in collections.Counter(mono).items():
  found=class_lookup.get(name,[])
  if found: matches.append({"script_name":name,"object_count":n,"managed_types":sorted({x.get("full_name","") for x in found})})
 systems={}
 for system,members in system_classes.items():
  systems[system]={"managed_class_count":len(members),"methods_with_il_in_system_classes":system_il[system],"classes":sorted(members)[:500]}
 priority=[]
 for simple in PRIORITY:
  for full in class_methods:
   if full.rsplit(".",1)[-1]!=simple: continue
   priority.append({"type":full,"assembly":assemblies.get(full,""),"fields":class_fields.get(full,[]),"declared_method_count":len(class_methods[full]),"methods_with_il":priority_records.get(full,[]),"incoming_call_count":incoming[full],"outgoing_call_count":outgoing[full],"direct_dependencies":sorted({t for (s,t),n in edges.items() if s==full and n}),"referencing_types":sorted({s for (s,t),n in edges.items() if t==full and n})})
 edge_rows=[{"source_type":s,"target_type":t,"call_count":n} for (s,t),n in edges.most_common()]
 priority_edge_rows=[e for e in edge_rows if e["source_type"].rsplit(".",1)[-1] in PRIORITY]
 object_evidence={f"{c}/{t}":n for (c,t),n in object_counts.most_common()}
 report={"schema":1,"source_summary":summary,"managed_scan":{"method_records_read":records,"body_status_counts":dict(status),"methods_by_assembly":dict(per_assembly)},"unity_scene_graph":{"gameobjects":len(scene.get("gameobjects",[])),"transforms":len(scene.get("transforms",[])),"script_components":len(scene.get("script_components",[])),"prefabs":len(scene.get("prefabs",[]))},"unity_object_evidence":object_evidence,"mono_script_name_matches":sorted(matches,key=lambda x:(-x["object_count"],x["script_name"])),"systems":systems,"priority_classes":priority,"system_call_edges":edge_rows,"priority_call_edges":priority_edge_rows,"limitations":["As chamadas são reconstruídas de operandos CIL decodificados; tokens não resolvidos, reflexão e despacho dinâmico podem faltar.","Correspondências MonoScript por nome são evidência, não prova de vínculo de cada instância MonoBehaviour.","Este relatório mapeia dependências; não converte CIL em código nativo nem comprova comportamento em execução.","Prefabs e referências de cena continuam limitados por erros de parsing e PPtr externos não resolvidos na auditoria de origem."]}
 out.mkdir(parents=True,exist_ok=True)
 (out/"CUPHEAD-DEPENDENCY-MAP.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
 lines=["# Cuphead 3DS — mapa de dependências","",f"- Registros de métodos lidos: **{records:,}**",f"- GameObjects: **{len(scene.get('gameobjects',[])):,}**",f"- MonoBehaviours: **{len(scene.get('script_components',[])):,}**",f"- Nomes MonoScript relacionados a classes gerenciadas: **{len(matches):,}**","","## Classes prioritárias","","| Classe | Assembly | Métodos declarados | IL extraído | Chamadas recebidas | Chamadas emitidas |","|---|---|---:|---:|---:|---:|"]
 for x in priority: lines.append(f"| {x['type']} | {x['assembly']} | {x['declared_method_count']} | {len(x['methods_with_il'])} | {x['incoming_call_count']} | {x['outgoing_call_count']} |")
 lines += ["","## Sistemas identificados",""]
 for system,data in sorted(systems.items(),key=lambda kv:(kv[0] not in ("player_core","world_map","level_flow","enemy_logic","boss_logic"),kv[0])):
  lines += [f"### {system}",f"- Classes gerenciadas: {data['managed_class_count']}",f"- Métodos com IL: {data['methods_with_il_in_system_classes']}"]
  lines += [f"  - {c}" for c in data["classes"][:60]]+[""]
 lines += ["## Dependências diretas das classes prioritárias","","| Origem | Destino | Chamadas IL |","|---|---|---:|"]
 lines += [f"| {e['source_type']} | {e['target_type']} | {e['call_count']} |" for e in priority_edge_rows[:300]]
 lines += ["","## Limitações"]+["- "+x for x in report["limitations"]]
 lines += ["","## Ordem recomendada de implementação","","1. Ligar o grafo real do jogador: controller, motor, animação, armas, parry, input, dano e stats.","2. Implementar simulação determinística do jogador e contratos de colisão antes dos efeitos visuais.","3. Implementar projéteis, armas, super meter, dano, morte e respawn.","4. Reconstruir carregamento de fases, hierarquia de objetos e PPtr externos.","5. Implementar estados de inimigos e chefes após estabilizar jogador/física.","6. Implementar mapa, salvamento, pausa, menus, áudio, animações e VFX.","7. Integrar runtime nativo 3DS e validar no Azahar e hardware; relatórios de assets não provam jogabilidade."]
 (out/"CUPHEAD-IMPLEMENTATION-TASKS.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
 print(json.dumps({"ok":True,"output":str(out),"method_records_read":records,"priority_classes":len(priority),"systems":len(systems),"dependency_edges":len(edge_rows),"mono_script_name_matches":len(matches)},indent=2))
 return report

def extract_zip(src,dest):
 dest.mkdir(parents=True,exist_ok=True)
 with zipfile.ZipFile(src) as z:
  for info in z.infolist():
   target=(dest/info.filename).resolve()
   if dest.resolve() not in target.parents and target!=dest.resolve(): continue
   if info.is_dir(): target.mkdir(parents=True,exist_ok=True); continue
   target.parent.mkdir(parents=True,exist_ok=True)
   with z.open(info) as a,open(target,"wb") as b:
    while True:
     chunk=a.read(1024*1024)
     if not chunk: break
     b.write(chunk)

def main(argv=None):
 ap=argparse.ArgumentParser(description=__doc__); ap.add_argument("audit",help="Pasta de auditoria ou CUPHEAD-FULL-RUNTIME-AUDIT.zip"); ap.add_argument("--output",default="output/CupheadDependencyMap"); a=ap.parse_args(argv)
 src=pathlib.Path(a.audit).expanduser().resolve(); out=pathlib.Path(a.output).expanduser().resolve()
 if src.is_file() and src.suffix.lower()==".zip":
  inp=out/"_audit_input"; extract_zip(src,inp)
  if not (inp/"CUPHEAD-MANAGED-METHODS.jsonl").is_file():
   found=list(inp.rglob("CUPHEAD-MANAGED-METHODS.jsonl"))
   if not found: raise RuntimeError("O ZIP não contém CUPHEAD-MANAGED-METHODS.jsonl")
   inp=found[0].parent
 elif src.is_file(): inp=src.parent
 else: inp=src
 analyze(inp,out); return 0

if __name__=="__main__": sys.exit(main())

#!/usr/bin/env python3
"""Portable Windows GUI for preparing Cuphead assets and staging the Azahar SD card."""
import contextlib
import io
import os
import pathlib
import queue
import shutil
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

def resource_root():
    return pathlib.Path(getattr(sys, "_MEIPASS", pathlib.Path(__file__).resolve().parents[2]))

ROOT = resource_root()
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TOOLS / "cuphead_builder"))
import steam
from cuphead_pipeline import run as run_pipeline
from cuphead_player_builder import main as run_player_builder
from cuphead_diagnostic import main as run_diagnostic
from cuphead_full_audit import main as run_full_audit
from cuphead_dependency_map import main as run_dependency_map
from cuphead_unity_bindings import main as run_unity_bindings

class QueueWriter(io.TextIOBase):
    def __init__(self, q): self.q=q
    def write(self, value):
        if value: self.q.put(("log", value))
        return len(value)
    def flush(self): pass

class ConverterApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Cuphead 3DS • Conversor para Azahar")
        self.geometry("760x620")
        self.minsize(680, 560)
        self.q=queue.Queue()
        self.busy=False
        self.game_var=tk.StringVar(value=steam.find_cuphead() or "")
        self.output_var=tk.StringVar(value=str(pathlib.Path.home()/"Documents"/"Cuphead3DS-Azahar"))
        self.tex_var=tk.StringVar(value=shutil.which("tex3ds") or "")
        self.preview_var=tk.StringVar()
        self.sd_var=tk.StringVar(value=str(pathlib.Path(os.environ.get("APPDATA",str(pathlib.Path.home())))/"Azahar"/"sdmc"))
        self.azahar_var=tk.StringVar(value=self.find_azahar() or "")
        self.make_ui()
        self.after(100,self.poll_queue)

    @staticmethod
    def find_azahar():
        roots=[os.environ.get("LOCALAPPDATA",""),os.environ.get("ProgramFiles",""),os.environ.get("ProgramFiles(x86)","")]
        for root in roots:
            for name in ("Azahar/Azahar.exe","Azahar/azahar.exe","Programs/Azahar/Azahar.exe"):
                p=pathlib.Path(root)/name
                if p.is_file(): return str(p)
        return ""

    def row(self,parent,label,var,browse=None):
        frame=ttk.Frame(parent); frame.pack(fill="x",pady=5)
        ttk.Label(frame,text=label,width=22).pack(side="left")
        ttk.Entry(frame,textvariable=var).pack(side="left",fill="x",expand=True,padx=6)
        if browse: ttk.Button(frame,text="Selecionar",command=browse).pack(side="right")
        return frame

    def make_ui(self):
        style=ttk.Style(self)
        try: style.theme_use("vista")
        except tk.TclError: pass
        outer=ttk.Frame(self,padding=18); outer.pack(fill="both",expand=True)
        ttk.Label(outer,text="CUPHEAD 3DS",font=("Segoe UI",20,"bold")).pack(anchor="w")
        ttk.Label(outer,text="Conversor de assets Unity → T3X + preparação da SD virtual do Azahar",foreground="#555").pack(anchor="w",pady=(0,14))
        source=ttk.LabelFrame(outer,text="Origem e ferramentas",padding=10); source.pack(fill="x")
        self.row(source,"Instalação do Cuphead",self.game_var,lambda:self.pick_dir(self.game_var))
        self.row(source,"Saída do conversor",self.output_var,lambda:self.pick_dir(self.output_var,save=True))
        self.row(source,"tex3ds.exe (opcional)",self.tex_var,lambda:self.pick_file(self.tex_var,("Executável","tex3ds.exe")))
        self.row(source,"Preview cuphead_preview.3dsx",self.preview_var,lambda:self.pick_file(self.preview_var,("Homebrew 3DSX","*.3dsx")))
        target=ttk.LabelFrame(outer,text="Azahar no Windows",padding=10); target.pack(fill="x",pady=10)
        self.row(target,"Pasta SD virtual",self.sd_var,lambda:self.pick_dir(self.sd_var))
        self.row(target,"Azahar.exe",self.azahar_var,lambda:self.pick_file(self.azahar_var,("Aplicativo","*.exe")))
        actions=ttk.Frame(outer); actions.pack(fill="x",pady=8)
        self.run_btn=ttk.Button(actions,text="CONVERTER E PREPARAR AZAHAR",command=self.start); self.run_btn.pack(side="left")
        self.diagnose_btn=ttk.Button(actions,text="DIAGNOSTICAR JOGO",command=self.start_diagnostic); self.diagnose_btn.pack(side="left",padx=(8,0))
        self.audit_btn=ttk.Button(actions,text="AUDITORIA COMPLETA DO PORT",command=self.start_full_audit); self.audit_btn.pack(side="left",padx=(8,0))
        ttk.Button(actions,text="Abrir pasta de saída",command=self.open_output).pack(side="right")
        dependency_actions=ttk.Frame(outer); dependency_actions.pack(fill="x",pady=(0,6))
        self.dependencies_btn=ttk.Button(dependency_actions,text="GERAR MAPA DE DEPENDÊNCIAS (A PARTIR DA AUDITORIA)",command=self.start_dependency_map)
        self.dependencies_btn.pack(side="left")
        self.unity_bindings_btn=ttk.Button(dependency_actions,text="RESOLVER VÍNCULOS UNITY (TYPETREES)",command=self.start_unity_bindings)
        self.unity_bindings_btn.pack(side="left",padx=(8,0))
        self.progress=ttk.Progressbar(outer,mode="indeterminate"); self.progress.pack(fill="x",pady=(4,8))
        self.status=tk.StringVar(value="Pronto. Selecione o 3DSX do preview e clique em converter.")
        ttk.Label(outer,textvariable=self.status).pack(anchor="w")
        logframe=ttk.LabelFrame(outer,text="Log de conversão",padding=8); logframe.pack(fill="both",expand=True,pady=(8,0))
        self.log=tk.Text(logframe,height=12,wrap="word",state="disabled",font=("Consolas",9))
        scroll=ttk.Scrollbar(logframe,command=self.log.yview); self.log.configure(yscrollcommand=scroll.set)
        self.log.pack(side="left",fill="both",expand=True); scroll.pack(side="right",fill="y")
        ttk.Label(outer,text="Os arquivos do jogo permanecem no seu computador. Este protótipo ainda não é o jogo completo.",foreground="#666").pack(anchor="w",pady=(8,0))

    def pick_dir(self,var,save=False):
        value=filedialog.askdirectory()
        if value: var.set(value)
    def pick_file(self,var,filetype):
        value=filedialog.askopenfilename(filetypes=[filetype,("Todos os arquivos","*.*")])
        if value: var.set(value)
    def append(self,s):
        self.log.configure(state="normal"); self.log.insert("end",s); self.log.see("end"); self.log.configure(state="disabled")
    def start(self):
        if self.busy: return
        game=self.game_var.get().strip()
        preview=self.preview_var.get().strip()
        if not game or not (pathlib.Path(game)/"Cuphead_Data").is_dir():
            messagebox.showerror("Cuphead não encontrado","Selecione a pasta que contém Cuphead_Data."); return
        if not preview or not pathlib.Path(preview).is_file():
            messagebox.showerror("Preview ausente","Selecione cuphead_preview.3dsx. Baixe-o no GitHub Actions do projeto."); return
        if not shutil.which(self.tex_var.get()) and not pathlib.Path(self.tex_var.get()).is_file():
            messagebox.showerror("tex3ds não encontrado","Para gerar os .t3x, instale o tex3ds do devkitPro e selecione tex3ds.exe ou adicione-o ao PATH."); return
        if not self.sd_var.get().strip():
            messagebox.showerror("SD virtual","Informe a pasta sdmc do Azahar."); return
        self.busy=True; self.run_btn.configure(state="disabled"); self.progress.start(12)
        self.status.set("Convertendo sprites e preparando o Azahar…")
        threading.Thread(target=self.worker,daemon=True).start()

    def start_diagnostic(self):
        if self.busy: return
        game=self.game_var.get().strip()
        if not game or not ((pathlib.Path(game)/"Cuphead_Data").is_dir() or pathlib.Path(game).name.lower()=="cuphead_data"):
            messagebox.showerror("Cuphead não encontrado","Selecione a pasta do jogo ou diretamente Cuphead_Data."); return
        self.busy=True
        self.run_btn.configure(state="disabled"); self.diagnose_btn.configure(state="disabled")
        self.progress.start(12); self.status.set("Analisando todos os arquivos e objetos Unity do Cuphead…")
        threading.Thread(target=self.diagnostic_worker,daemon=True).start()

    def start_full_audit(self):
        if self.busy: return
        game=self.game_var.get().strip()
        if not game or not ((pathlib.Path(game)/"Cuphead_Data").is_dir() or pathlib.Path(game).name.lower()=="cuphead_data"):
            messagebox.showerror("Cuphead não encontrado","Selecione a pasta do jogo ou diretamente Cuphead_Data."); return
        self.busy=True
        self.run_btn.configure(state="disabled"); self.diagnose_btn.configure(state="disabled"); self.audit_btn.configure(state="disabled")
        self.progress.start(12); self.status.set("Auditando menu, mapa, fases, inimigos, chefes, scripts, animações e áudio…")
        threading.Thread(target=self.full_audit_worker,daemon=True).start()

    def full_audit_worker(self):
        try:
            output=pathlib.Path(self.output_var.get()).expanduser().resolve()/"CupheadFullRuntimeAudit"
            writer=QueueWriter(self.q)
            with contextlib.redirect_stdout(writer),contextlib.redirect_stderr(writer):
                code=run_full_audit([self.game_var.get().strip(),"--output",str(output)])
            archive=output/"CUPHEAD-FULL-RUNTIME-AUDIT.zip"
            if code!=0 or not archive.is_file(): raise RuntimeError("A auditoria completa falhou. Consulte o log.")
            self.q.put(("full_audited",{"folder":str(output),"archive":str(archive),"roadmap":str(output/"CUPHEAD-IMPLEMENTATION-ROADMAP.md")}))
        except Exception as e: self.q.put(("error",str(e)))

    def start_dependency_map(self):
        if self.busy: return
        source=filedialog.askdirectory(title="Selecione a pasta extraída CUPHEAD-FULL-RUNTIME-AUDIT")
        if not source: return
        source_path=pathlib.Path(source)
        if not (source_path/"CUPHEAD-MANAGED-METHODS.jsonl").is_file() or not (source_path/"CUPHEAD-MANAGED-TYPE-INDEX.json").is_file():
            messagebox.showerror("Auditoria incompleta","A pasta selecionada precisa conter CUPHEAD-MANAGED-METHODS.jsonl e CUPHEAD-MANAGED-TYPE-INDEX.json.")
            return
        self.busy=True
        self.run_btn.configure(state="disabled"); self.diagnose_btn.configure(state="disabled"); self.audit_btn.configure(state="disabled"); self.dependencies_btn.configure(state="disabled")
        self.progress.start(12); self.status.set("Construindo o mapa de chamadas CIL e dependências Unity…")
        threading.Thread(target=self.dependency_worker,args=(source,),daemon=True).start()

    def start_unity_bindings(self):
        if self.busy: return
        source=filedialog.askdirectory(title="Selecione a pasta extraída com CUPHEAD-UNITY-TYPETREES.jsonl")
        if not source: return
        source_path=pathlib.Path(source)
        required=("CUPHEAD-UNITY-TYPETREES.jsonl","CUPHEAD-SCENE-GRAPH.json")
        missing=[name for name in required if not (source_path/name).is_file()]
        if missing:
            messagebox.showerror("Auditoria incompleta","Arquivos ausentes: "+", ".join(missing))
            return
        self.busy=True
        self.run_btn.configure(state="disabled"); self.diagnose_btn.configure(state="disabled")
        self.audit_btn.configure(state="disabled"); self.dependencies_btn.configure(state="disabled")
        self.unity_bindings_btn.configure(state="disabled")
        self.progress.start(12); self.status.set("Resolvendo MonoBehaviour → MonoScript → classes C#; lendo o dump Unity completo…")
        threading.Thread(target=self.unity_bindings_worker,args=(source,),daemon=True).start()

    def unity_bindings_worker(self,source):
        try:
            output=pathlib.Path(self.output_var.get()).expanduser().resolve()/"CupheadUnityBindings"
            writer=QueueWriter(self.q)
            with contextlib.redirect_stdout(writer),contextlib.redirect_stderr(writer):
                code=run_unity_bindings([source,"--output",str(output)])
            if code!=0: raise RuntimeError("A resolução dos vínculos Unity falhou.")
            self.q.put(("unity_bindings_done",{"folder":str(output),
                "json":str(output/"CUPHEAD-UNITY-SCRIPT-BINDINGS.json"),
                "csv":str(output/"CUPHEAD-UNITY-SCRIPT-BINDINGS.csv"),
                "unresolved":str(output/"CUPHEAD-UNITY-UNRESOLVED-COMPONENTS.json")}))
        except Exception as e: self.q.put(("error",str(e)))

    def dependency_worker(self,source):
        try:
            output=pathlib.Path(self.output_var.get()).expanduser().resolve()/"CupheadDependencyMap"
            writer=QueueWriter(self.q)
            with contextlib.redirect_stdout(writer),contextlib.redirect_stderr(writer):
                code=run_dependency_map([source,"--output",str(output)])
            if code!=0: raise RuntimeError("A geração do mapa de dependências falhou.")
            self.q.put(("dependencies_done",{"folder":str(output),"json":str(output/"CUPHEAD-DEPENDENCY-MAP.json"),"tasks":str(output/"CUPHEAD-IMPLEMENTATION-TASKS.md")}))
        except Exception as e: self.q.put(("error",str(e)))

    def diagnostic_worker(self):
        try:
            output=pathlib.Path(self.output_var.get()).expanduser().resolve()/"CupheadDiagnostic"
            writer=QueueWriter(self.q)
            with contextlib.redirect_stdout(writer),contextlib.redirect_stderr(writer):
                code=run_diagnostic([self.game_var.get().strip(),"--output",str(output)])
            report=output/"CUPHEAD-MASTER-DIAGNOSTIC.json"
            if not report.is_file(): raise RuntimeError("O diagnóstico não gerou CUPHEAD-MASTER-DIAGNOSTIC.json.")
            self.q.put(("diagnosed",{"report":str(report),"folder":str(output),"code":code}))
        except Exception as e: self.q.put(("error",str(e)))

    def worker(self):
        try:
            output=pathlib.Path(self.output_var.get()).expanduser().resolve()
            args=[self.game_var.get().strip(),"--output",str(output),"--tex3ds",self.tex_var.get().strip(),"--preview-3dsx",self.preview_var.get().strip()]
            writer=QueueWriter(self.q)
            with contextlib.redirect_stdout(writer),contextlib.redirect_stderr(writer):
                code=run_player_builder(args)
            if code!=0: raise RuntimeError("Pipeline terminou com código {}. Consulte o log.".format(code))
            package=output/"sdcard"/"3ds"/"Cuphead3DS"
            if not package.is_dir(): raise RuntimeError("A pasta de pacote SD não foi criada.")
            shutil.copy2(self.preview_var.get().strip(),package/"cuphead_preview.3dsx")
            manifest=package/"cuphead-preview-animations.txt"
            frames=[x for x in manifest.read_text(encoding="utf-8").splitlines() if x.strip()] if manifest.exists() else []
            textures=list(package.glob("*.t3x"))
            if not frames or not textures: raise RuntimeError("Nenhum frame T3X foi convertido. Verifique o AssetBundle atlas_player e o relatório.")
            sdmc=pathlib.Path(self.sd_var.get()).expanduser().resolve()
            dest=sdmc/"3ds"/"Cuphead3DS"; dest.mkdir(parents=True,exist_ok=True)
            shutil.copytree(package,dest,dirs_exist_ok=True)
            report=output/"cuphead-build-report.json"
            self.q.put(("done",{"dest":str(dest),"report":str(report),"frames":len(frames),"textures":len(textures),"azahar":self.azahar_var.get().strip()}))
        except Exception as e: self.q.put(("error",str(e)))

    def poll_queue(self):
        try:
            while True:
                kind,value=self.q.get_nowait()
                if kind=="log": self.append(value)
                elif kind=="error":
                    self.finish(); self.status.set("Conversão interrompida."); messagebox.showerror("Falha na conversão",value)
                elif kind=="diagnosed":
                    self.finish(); self.status.set("Diagnóstico concluído. Relatórios completos gerados.")
                    self.append("\nDiagnóstico: "+value["report"]+"\nPacote ZIP: "+str(pathlib.Path(value["folder"])/"CUPHEAD-DIAGNOSTIC-PACKAGE.zip")+"\nInventário completo na pasta: "+value["folder"]+"\n")
                    messagebox.showinfo("Diagnóstico concluído","Relatório principal:\n{report}\n\nPacote ZIP:\n{folder}\\CUPHEAD-DIAGNOSTIC-PACKAGE.zip\n\nEnvie esse ZIP para análise.".format(**value))
                elif kind=="dependencies_done":
                    self.finish(); self.status.set("Mapa de dependências gerado.")
                    self.append("\nMapa JSON: "+value["json"]+"\nPlano de implementação: "+value["tasks"]+"\n")
                    messagebox.showinfo("Mapa de dependências concluído","Relatório:\n{json}\n\nPlano de implementação:\n{tasks}".format(**value))
                elif kind=="unity_bindings_done":
                    self.finish(); self.status.set("Vínculos Unity resolvidos. Relatórios gerados.")
                    self.append("\\nVínculos JSON: "+value["json"]+"\\nPlanilha CSV: "+value["csv"]+"\\nComponentes não resolvidos: "+value["unresolved"]+"\\n")
                    messagebox.showinfo("Vínculos Unity concluídos","Relatório JSON:\\n{json}\\n\\nCSV:\\n{csv}\\n\\nComponentes não resolvidos:\\n{unresolved}".format(**value))
                elif kind=="full_audited":
                    self.finish(); self.status.set("Auditoria completa concluída. Pacote pronto para enviar.")
                    self.append("\nAuditoria completa: "+value["archive"]+"\nRoadmap: "+value["roadmap"]+"\n")
                    messagebox.showinfo("Auditoria completa concluída","Pacote para enviar:\n{archive}\n\nRoadmap:\n{roadmap}".format(**value))
                elif kind=="done":
                    self.finish(); self.status.set("Conversão concluída. Arquivos copiados para a SD virtual do Azahar.")
                    self.append("\nPacote Azahar: "+value["dest"]+"\nRelatório: "+value["report"]+"\n")
                    messagebox.showinfo("Pronto para testar","Sprites T3X: {textures}\nFrames no manifesto: {frames}\n\nSD virtual preparada em:\n{dest}".format(**value))
                    if value["azahar"] and pathlib.Path(value["azahar"]).is_file():
                        try: os.startfile(value["azahar"])
                        except OSError: pass
        except queue.Empty: pass
        self.after(100,self.poll_queue)

    def finish(self):
        self.busy=False; self.progress.stop(); self.run_btn.configure(state="normal"); self.diagnose_btn.configure(state="normal"); self.audit_btn.configure(state="normal"); self.dependencies_btn.configure(state="normal"); self.unity_bindings_btn.configure(state="normal")
    def open_output(self):
        p=pathlib.Path(self.output_var.get())
        p.mkdir(parents=True,exist_ok=True)
        try: os.startfile(str(p))
        except OSError: pass

if __name__=="__main__":
    ConverterApp().mainloop()

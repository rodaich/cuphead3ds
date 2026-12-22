using System;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using Mono.Cecil;
using Mono.Cecil.Cil;

static class Program
{
    // Source analyzed by the private original startup layouts. Refuse newer
    // or replaced assemblies until their own scoped metadata is verified.
    const string GameSha = "d0eafb33fedb0eedcd5eda6d2423cc7b9fcb2e60c40e92814a0ff785e2d9cbed";

    static void Require(bool condition)
    {
        if (!condition) throw new InvalidOperationException();
    }

    // Cecil can renumber TypeDef and Field rows. Verify the original
    // physical tokens, then admit the rewritten metadata by identity and shape
    // rather than assuming the original row numbers survived.
    static string[] ObserverScope(ModuleDefinition game, bool original)
    {
        var manager=game.Types.Single(t=>t.FullName=="AudioManagerComponent");
        var noise=game.Types.Single(t=>t.FullName=="AudioNoiseHandler");
        var group=manager.NestedTypes.Single(t=>t.Name=="SoundGroup");
        var source=manager.NestedTypes.Concat(group.NestedTypes).Single(t=>t.Name=="Source");
        if (original)
            Require(manager.MetadataToken.ToUInt32()==0x020003c9 && noise.MetadataToken.ToUInt32()==0x020003ce &&
                    group.MetadataToken.ToUInt32()==0x020003ca && source.MetadataToken.ToUInt32()==0x020003cb);
        var keys=new System.Collections.Generic.List<string>{manager.FullName,noise.FullName,group.FullName,source.FullName};
        void Field(TypeDefinition owner,string name,uint token) {
            var field=owner.Fields.Single(f=>f.Name==name && !f.IsStatic);
            if (original) Require(field.MetadataToken.ToUInt32()==token);
            keys.Add(owner.FullName+"::"+name+":"+field.FieldType.FullName);
        }
        Field(manager,"channel",0x0400160e);
        Field(manager,"bgmSources",0x0400160f);
        Field(manager,"bgmAlternates",0x04001610);
        Field(manager,"sounds",0x04001611);
        Field(manager,"bgmPlaylist",0x04001612);
        Field(manager,"autoplayBGM",0x04001613);
        Field(manager,"autoplayBGMPlaylist",0x04001614);
        Field(group,"sources",0x04001619);
        Field(group,"trigger",0x0400161a);
        Field(group,"key",0x0400161b);
        Field(group,"isPlaying",0x0400161c);
        Field(group,"emissionTransform",0x0400161d);
        Field(group,"activatedManually",0x0400161e);
        Field(group,"isFadedOut",0x0400161f);
        Field(group,"volume",0x04001620);
        Field(source,"audio",0x04001621);
        Field(source,"originalVolume",0x04001622);
        Field(source,"wasJustPlayed",0x04001623);
        Field(source,"isFadedOut",0x04001624);
        Field(source,"noLoop",0x04001625);
        return keys.ToArray();
    }

    static void Prefix(ModuleDefinition target, TypeDefinition observer, string callback,
                       string type, uint typeToken, uint methodToken, OpCode? originalFirst=null)
    {
        var host=target.Types.Single(t=>t.FullName==type && t.MetadataToken.ToUInt32()==typeToken);
        var awake=host.Methods.Single(m=>m.Name=="Awake" && m.MetadataToken.ToUInt32()==methodToken);
        Require(awake.HasBody && awake.Body.Instructions.Count>0 && !awake.IsStatic && awake.Parameters.Count==0 &&
                awake.ReturnType.FullName=="System.Void" && awake.Body.Instructions[0].OpCode==(originalFirst??OpCodes.Ldarg_0));
        var probe=observer.Methods.Single(m=>m.Name==callback && m.IsStatic && m.IsPublic &&
            m.Parameters.Count==1 && m.Parameters[0].ParameterType.FullName=="UnityEngine.Component" &&
            m.ReturnType.FullName=="System.Void");
        var first=awake.Body.Instructions[0];
        var il=awake.Body.GetILProcessor();
        il.InsertBefore(first,il.Create(OpCodes.Ldarg_0));
        il.InsertBefore(first,il.Create(OpCodes.Call,target.ImportReference(probe)));
    }

    static void CheckPrefix(ModuleDefinition module, string owner, string callback, string assembly, OpCode? originalFirst=null)
    {
        var code=module.Types.Single(t=>t.FullName==owner).Methods.Single(m=>m.Name=="Awake").Body.Instructions;
        Require(code.Count>3 && code[0].OpCode==OpCodes.Ldarg_0 && code[1].OpCode==OpCodes.Call &&
                code[2].OpCode==(originalFirst??OpCodes.Ldarg_0) && code[1].Operand is MethodReference call &&
                call.Name==callback && call.DeclaringType.FullName=="CupheadUnityBootAudioObservation" &&
                call.DeclaringType.Scope is AssemblyNameReference scope && scope.Name==assembly &&
                !call.HasThis && call.Parameters.Count==1 &&
                call.Parameters[0].ParameterType.FullName=="UnityEngine.Component" &&
                call.ReturnType.FullName=="System.Void");
    }

    sealed class EventScopeError : Exception
    {
        public readonly string Phase;
        public EventScopeError(string phase) { Phase=phase; }
    }

    static void EventRequire(bool condition,string phase)
    {
        if (!condition) throw new EventScopeError(phase);
    }

    static string[] EventScope(ModuleDefinition game, bool original)
    {
        var manager=game.Types.Single(t=>t.FullName=="AudioManagerComponent");
        var setup=manager.Methods.Single(m=>m.Name=="AddEvents" && m.HasBody && !m.IsStatic &&
                                           m.ReturnType.FullName=="System.Void" && m.Parameters.Count==0);
        EventRequire(!setup.Body.HasExceptionHandlers &&
                (!original || (setup.MetadataToken.ToUInt32()==0x06000c51 && setup.Body.Instructions.Count==116)),
                "weave_events_body_refused");
        var code=setup.Body.Instructions;
        var keys=new System.Collections.Generic.List<string>();
        var targets=code.Where(i=>i.OpCode==OpCodes.Ldftn).ToArray();
        EventRequire(targets.Length==27,"weave_events_body_refused");
        foreach (var target in targets) {
            var method=target.Operand as MethodDefinition;
            EventRequire(method!=null && method.DeclaringType==manager && !method.IsStatic,"weave_events_target_refused");
            var ctor=target.Next.Operand as MethodReference;
            EventRequire(target.Next.OpCode==OpCodes.Newobj && ctor!=null && ctor.Name==".ctor" &&
                    ctor.Parameters.Count==2 && ctor.Parameters[0].ParameterType.FullName=="System.Object" &&
                    ctor.Parameters[1].ParameterType.FullName=="System.IntPtr","weave_events_ctor_refused");
            var addition=target.Next.Next;
            FieldReference slot;
            if (addition.OpCode==OpCodes.Callvirt && addition.Operand is MethodReference append && append.Name=="Add") {
                var check=code.Single(i=>i.OpCode==OpCodes.Ldsfld && i.Operand is FieldReference f && f.Name=="OnCheckEvent");
                slot=(FieldReference)check.Operand;
                var queue=append.DeclaringType as GenericInstanceType;
                var pred=ctor.DeclaringType as GenericInstanceType;
                EventRequire(slot.DeclaringType.FullName=="AudioManager" && queue!=null && pred!=null &&
                        queue.ElementType.FullName=="GCFreeUtils.GCFreePredicateList`1" &&
                        queue.GenericArguments.Count==1 && queue.GenericArguments[0].FullName=="System.String" &&
                        pred.ElementType.FullName=="System.Predicate`1" &&
                        pred.GenericArguments.Count==1 && pred.GenericArguments[0].FullName=="System.String" &&
                        slot.FieldType.FullName==queue.FullName && target.Previous.Previous==check &&
                        append.Parameters.Count==1 && append.Parameters[0].ParameterType is GenericInstanceType open &&
                        open.ElementType.FullName==pred.ElementType.FullName &&
                        open.GenericArguments.Count==1 && open.GenericArguments[0].MetadataType==MetadataType.Var &&
                        (!original || slot.MetadataToken.ToUInt32()==0x04001574),
                        "weave_events_predicate_list_refused");
            } else {
                var add=addition.Operand as MethodDefinition;
                EventRequire(addition.OpCode==OpCodes.Call && add!=null && add.IsStatic && add.HasBody &&
                        add.Name.StartsWith("add_",StringComparison.Ordinal) && add.Parameters.Count==1 &&
                        add.Parameters[0].ParameterType.FullName==ctor.DeclaringType.FullName &&
                        (add.DeclaringType.FullName=="AudioManager" || add.DeclaringType.FullName=="SceneLoader"),
                        "weave_events_accessor_refused");
                var body=add.Body.Instructions;
                slot=(FieldReference)body.Single(i=>i.OpCode==OpCodes.Ldsfld).Operand;
                var pointer=(FieldReference)body.Single(i=>i.OpCode==OpCodes.Ldsflda).Operand;
                EventRequire(pointer.FullName==slot.FullName && slot.DeclaringType==add.DeclaringType &&
                        slot.FieldType.FullName==ctor.DeclaringType.FullName &&
                        slot.Name==add.Name.Substring(4),"weave_events_slot_refused");
            }
            keys.Add(slot.FullName+" => "+method.FullName+":"+ctor.DeclaringType.FullName);
        }
        EventRequire(keys.Distinct(StringComparer.Ordinal).Count()==27 && targets.Take(25).All(i=>
                    ((MethodReference)i.Next.Next.Operand).DeclaringType.FullName!="SceneLoader") &&
                targets.Skip(25).All(i=>((MethodReference)i.Next.Next.Operand).DeclaringType.FullName=="SceneLoader"),
                "weave_events_order_refused");
        return keys.ToArray();
    }

    static void AppendEventsObserver(ModuleDefinition game,TypeDefinition observer)
    {
        var code=game.Types.Single(t=>t.FullName=="AudioManagerComponent").Methods
            .Single(m=>m.Name=="AddEvents").Body;
        var ret=code.Instructions.Single(i=>i.OpCode==OpCodes.Ret);
        var probe=observer.Methods.Single(m=>m.Name=="CaptureEvents" && m.IsPublic && m.IsStatic &&
            m.Parameters.Count==1 && m.Parameters[0].ParameterType.FullName=="UnityEngine.Component" &&
            m.ReturnType.FullName=="System.Void");
        var il=code.GetILProcessor();
        // Preserve original branch labels targeting return: their existing
        // instruction now loads the receiver for the read-only epilogue.
        ret.OpCode=OpCodes.Ldarg_0;
        var call=il.Create(OpCodes.Call,game.ImportReference(probe));
        il.InsertAfter(ret,call);
        il.InsertAfter(call,il.Create(OpCodes.Ret));
    }

    static void CheckEventsObserver(ModuleDefinition game,string assembly)
    {
        var code=game.Types.Single(t=>t.FullName=="AudioManagerComponent").Methods
            .Single(m=>m.Name=="AddEvents").Body.Instructions;
        Require(code.Count==118 && code[code.Count-3].OpCode==OpCodes.Ldarg_0 &&
                code[code.Count-2].OpCode==OpCodes.Call && code[code.Count-1].OpCode==OpCodes.Ret &&
                code[code.Count-2].Operand is MethodReference hook && hook.Name=="CaptureEvents" &&
                hook.DeclaringType.FullName=="CupheadUnityBootAudioObservation" &&
                hook.DeclaringType.Scope is AssemblyNameReference scope && scope.Name==assembly &&
                !hook.HasThis && hook.Parameters.Count==1 &&
                hook.Parameters[0].ParameterType.FullName=="UnityEngine.Component" &&
                hook.ReturnType.FullName=="System.Void");
    }

    static MethodDefinition FxBoundary(ModuleDefinition game,bool original)
    {
        var fx=game.Types.Single(t=>t.FullName=="ChromaticAberrationFilmGrain");
        var init=fx.Methods.Single(m=>m.Name=="Initialize" && m.HasBody && !m.IsStatic &&
            m.ReturnType.FullName=="System.Void" && m.Parameters.Count==1 &&
            m.Parameters[0].ParameterType.FullName=="UnityEngine.Texture2D[]");
        Require(!init.Body.HasExceptionHandlers && init.Parameters[0].ParameterType is ArrayType array &&
                array.IsVector && array.ElementType.Scope is AssemblyNameReference unity &&
                unity.Name=="UnityEngine.CoreModule" &&
                (!original || (fx.MetadataToken.ToUInt32()==0x020003e2 &&
                               init.MetadataToken.ToUInt32()==0x06000d54 && init.Body.Instructions.Count==30)));
        return init;
    }

    static void PrefixFxObserver(ModuleDefinition game,TypeDefinition observer)
    {
        var init=FxBoundary(game,true);
        var hook=observer.Methods.Single(m=>m.Name=="CaptureFxTextures" && m.IsPublic && m.IsStatic &&
            m.Parameters.Count==1 && m.Parameters[0].ParameterType.FullName=="UnityEngine.Texture2D[]" &&
            m.ReturnType.FullName=="System.Void");
        var first=init.Body.Instructions[0];
        Require(first.OpCode==OpCodes.Ldarg_0);
        var il=init.Body.GetILProcessor();
        il.InsertBefore(first,il.Create(OpCodes.Ldarg_1));
        il.InsertBefore(first,il.Create(OpCodes.Call,game.ImportReference(hook)));
    }

    static void CheckFxObserver(ModuleDefinition game,string assembly)
    {
        var code=FxBoundary(game,false).Body.Instructions;
        Require(code.Count==32 && code[0].OpCode==OpCodes.Ldarg_1 && code[1].OpCode==OpCodes.Call &&
                code[2].OpCode==OpCodes.Ldarg_0 && code[1].Operand is MethodReference hook &&
                hook.Name=="CaptureFxTextures" && hook.DeclaringType.FullName=="CupheadUnityBootAudioObservation" &&
                hook.DeclaringType.Scope is AssemblyNameReference scope && scope.Name==assembly &&
                !hook.HasThis && hook.Parameters.Count==1 &&
                hook.Parameters[0].ParameterType.FullName=="UnityEngine.Texture2D[]" &&
                hook.ReturnType.FullName=="System.Void");
    }

    static readonly int[] TitleSites={11,14,15,16};
    static readonly string[] TitleHooks={"CaptureTitleAudioBranch","CaptureTitleAudioLoad",
        "CaptureTitleAudioClone","CaptureTitleAudioCast"};

    static MethodDefinition TitleStart(ModuleDefinition game,bool original)
    {
        var title=game.Types.Single(t=>t.FullName=="StartScreen");
        var start=title.Methods.Single(m=>m.Name=="Start" && m.HasBody && !m.IsStatic &&
            !m.IsVirtual && m.Parameters.Count==0 && m.ReturnType.FullName=="System.Void");
        Require(!start.Body.HasExceptionHandlers && start.Body.Variables.Count==1 &&
                start.Body.Variables[0].VariableType.FullName=="StartScreenAudio" &&
                (!original || (title.MetadataToken.ToUInt32()==0x020009b2 &&
                               start.MetadataToken.ToUInt32()==0x06003a39)));
        return start;
    }

    static void CheckTitleOriginalShape(Instruction[] c,AssemblyNameReference unity,bool original)
    {
        Require(c.Length==36 && c[12].OpCode==OpCodes.Brfalse && c[12].Operand==c[21] &&
                c[13].OpCode==OpCodes.Ldstr && c[16].OpCode==OpCodes.Isinst &&
                c[16].Operand is TypeDefinition cast && cast.FullName=="StartScreenAudio" &&
                (!original || cast.MetadataToken.ToUInt32()==0x020009b5));
        void CheckMember(int at,uint token,string owner,string member,string result,params string[] inputs) {
            Require(c[at].OpCode==OpCodes.Call && c[at].Operand is MethodReference call && !call.HasThis &&
                    call.Name==member && call.DeclaringType.FullName==owner &&
                    call.DeclaringType.Scope is AssemblyNameReference scope && scope.FullName==unity.FullName &&
                    (!original || call.MetadataToken.ToUInt32()==token) && call.ReturnType.FullName==result &&
                    call.Parameters.Select(p=>p.ParameterType.FullName).SequenceEqual(inputs,StringComparer.Ordinal));
        }
        CheckMember(11,0x0a000003,"UnityEngine.Object","op_Equality","System.Boolean","UnityEngine.Object","UnityEngine.Object");
        CheckMember(14,0x0a000612,"UnityEngine.Resources","Load","UnityEngine.Object","System.String");
        CheckMember(15,0x0a000613,"UnityEngine.Object","Instantiate","UnityEngine.Object","UnityEngine.Object");
    }

    static void PrefixTitleObserver(ModuleDefinition game, TypeDefinition observer)
    {
        var start=TitleStart(game,true);
        var code=start.Body.Instructions.ToArray();
        var unity=game.AssemblyReferences.Single(r=>r.Name=="UnityEngine.CoreModule");
        CheckTitleOriginalShape(code,unity,true);
        var il=start.Body.GetILProcessor();
        MethodReference Probe(string name,string parameter)
        {
            var hook=observer.Methods.Single(m=>m.Name==name && m.IsPublic && m.IsStatic &&
                m.ReturnType.FullName=="System.Void" && m.Parameters.Count==(parameter==null?0:1) &&
                (parameter==null || m.Parameters[0].ParameterType.FullName==parameter));
            if (parameter=="UnityEngine.Object")
                Require(hook.Parameters[0].ParameterType.Scope is AssemblyNameReference u && u.FullName==unity.FullName);
            return game.ImportReference(hook);
        }
        il.InsertBefore(code[0],il.Create(OpCodes.Call,Probe("CaptureTitleEntered",null)));
        for (int i=0;i<TitleSites.Length;++i) {
            var anchor=code[TitleSites[i]];
            var duplicate=il.Create(OpCodes.Dup);
            il.InsertAfter(anchor,duplicate);
            il.InsertAfter(duplicate,il.Create(OpCodes.Call,Probe(TitleHooks[i],
                                              i==0?"System.Boolean":"UnityEngine.Object")));
        }
    }

    static void CheckTitleObserver(ModuleDefinition game,string assembly)
    {
        var code=TitleStart(game,false).Body.Instructions.ToArray();
        Require(code.Length==45);
        var unity=game.AssemblyReferences.Single(r=>r.Name=="UnityEngine.CoreModule");
        void CheckHook(int index,string name,string parameter)
        {
            Require(code[index].OpCode==OpCodes.Call && code[index].Operand is MethodReference hook &&
                    hook.Name==name && hook.DeclaringType.FullName=="CupheadUnityBootAudioObservation" &&
                    hook.DeclaringType.Scope is AssemblyNameReference scope && scope.Name==assembly &&
                    !hook.HasThis && hook.ReturnType.FullName=="System.Void" &&
                    hook.Parameters.Count==(parameter==null?0:1) &&
                    (parameter==null || hook.Parameters[0].ParameterType.FullName==parameter));
        }
        CheckHook(0,"CaptureTitleEntered",null);
        var remove=new System.Collections.Generic.HashSet<int>{0};
        for (int i=0;i<TitleSites.Length;++i) {
            int anchor=TitleSites[i]+1+i*2;
            Require(code[anchor+1].OpCode==OpCodes.Dup);
            CheckHook(anchor+2,TitleHooks[i],i==0?"System.Boolean":"UnityEngine.Object");
            remove.Add(anchor+1); remove.Add(anchor+2);
        }
        CheckTitleOriginalShape(code.Where((_,i)=>!remove.Contains(i)).ToArray(),unity,false);
    }

    static void ObserveStartupHandoff(ModuleDefinition game,TypeDefinition observer,string assembly,bool original)
    {
        var boot=game.Types.Single(t=>t.FullName=="CupheadStartScene");
        var title=game.Types.Single(t=>t.FullName=="StartScreen");
        var iterator=boot.NestedTypes.Single(t=>t.Name=="<start_cr>c__Iterator0");
        if (original) Require(boot.MetadataToken.ToUInt32()==0x020003ee &&
            iterator.MetadataToken.ToUInt32()==0x02000e8e && title.MetadataToken.ToUInt32()==0x020009b2);
        var unity=game.AssemblyReferences.Single(r=>r.Name=="UnityEngine.CoreModule");
        MethodDefinition Method(TypeDefinition owner,string method,string result,int count,uint token,int added) {
            var found=owner.Methods.Single(m=>m.Name==method && m.HasBody && !m.IsStatic &&
                m.Parameters.Count==0 && m.ReturnType.FullName==result);
            Require(!found.Body.HasExceptionHandlers && found.Body.Instructions.Count==count+(original?0:added) &&
                    (!original || found.MetadataToken.ToUInt32()==token));
            return found;
        }
        void HookShape(MethodReference call,string name,string parameter) {
            Require(call!=null && !call.HasThis && call.Name==name && call.ReturnType.FullName=="System.Void" &&
                call.DeclaringType.FullName=="CupheadUnityBootAudioObservation" &&
                call.Parameters.Count==(parameter==null?0:1));
            if (parameter!=null)
                Require(call.Parameters[0].ParameterType.FullName==parameter &&
                    call.Parameters[0].ParameterType.Scope is AssemblyNameReference dep && dep.FullName==unity.FullName);
        }
        MethodReference Import(string name,string parameter) {
            var hook=observer.Methods.Single(m=>m.Name==name && m.IsPublic && m.IsStatic);
            HookShape(hook,name,parameter);
            return game.ImportReference(hook);
        }
        void Check(Instruction inst,string name,string parameter) {
            Require(inst.OpCode==OpCodes.Call && inst.Operand is MethodReference call &&
                call.DeclaringType.Scope is AssemblyNameReference dep && dep.Name==assembly);
            HookShape((MethodReference)inst.Operand,name,parameter);
        }
        void PrefixMarker(MethodDefinition method,string name) {
            var code=method.Body.Instructions;
            Require(code[original?0:1].OpCode==OpCodes.Ldarg_0);
            if (original) {
                var il=method.Body.GetILProcessor();
                il.InsertBefore(code[0],il.Create(OpCodes.Call,Import(name,null)));
            } else Check(code[0],name,null);
        }
        PrefixMarker(Method(boot,"Start","System.Void",6,0x06000d9c,1),"CaptureBootStart");
        PrefixMarker(Method(title,"Awake","System.Void",17,0x06003a38,1),"CaptureTitleAwake");
        var move=Method(iterator,"MoveNext","System.Boolean",412,0x06005b5a,15);
        var ins=move.Body.Instructions;
        int shift=original?0:13;
        var anchor=ins[403+shift];
        Require(ins[402+shift].OpCode==OpCodes.Ldc_I4_1 && anchor.OpCode==OpCodes.Call &&
                anchor.Operand is MethodReference load && !load.HasThis &&
                load.Name=="LoadSceneAsync" && load.DeclaringType.FullName=="UnityEngine.SceneManagement.SceneManager" &&
                load.DeclaringType.Scope is AssemblyNameReference scope && scope.FullName==unity.FullName &&
                load.ReturnType.FullName=="UnityEngine.AsyncOperation" && load.Parameters.Count==1 &&
                load.Parameters[0].ParameterType.FullName=="System.Int32" &&
                (!original || load.MetadataToken.ToUInt32()==0x0a000668) &&
                ins[original?404:406+shift].OpCode==OpCodes.Pop);
        if (original) {
            var il=move.Body.GetILProcessor();
            var copy=il.Create(OpCodes.Dup);
            il.InsertAfter(anchor,copy);
            il.InsertAfter(copy,il.Create(OpCodes.Call,Import("CaptureTitleRequest","UnityEngine.AsyncOperation")));
        } else {
            Require(ins[404+shift].OpCode==OpCodes.Dup);
            Check(ins[405+shift],"CaptureTitleRequest","UnityEngine.AsyncOperation");
        }
    }

    // Below the title handoff at original index 403. Call only passive,
    // stack-neutral observers and never modify a condition or jump target.
    static void ObserveStartupProgress(ModuleDefinition game,TypeDefinition observer,string assembly,bool original)
    {
        var boot=game.Types.Single(t=>t.FullName=="CupheadStartScene");
        var iterator=boot.NestedTypes.Single(t=>t.Name=="<start_cr>c__Iterator0");
        var move=iterator.Methods.Single(m=>m.Name=="MoveNext" && !m.IsStatic &&
            m.HasBody && m.Parameters.Count==0 && m.ReturnType.FullName=="System.Boolean");
        var instructions=move.Body.Instructions.ToArray();
        var sites=new (int Index,uint Token,string Target,string Hook,string Parameter)[] {
            (117,0x06000b96,"Initialize","CaptureStartupFonts",null),
            (169,0x06000b6b,"get_loadCounter","CaptureStartupBundleCounter","System.Int32"),
            (172,0x0a000661,"get_persistentAssetsLoaded","CaptureStartupAtlas","System.Boolean"),
            (174,0x0a000662,"get_persistentAssetsLoaded","CaptureStartupMusic","System.Boolean"),
            (176,0x0a000663,"get_persistentAssetsLoaded","CaptureStartupTextures","System.Boolean"),
            (188,0,null,"CaptureStartupBeforeInit",null),
            (189,0x06000d92,"Init","CaptureStartupInit",null),
            (201,0x06003a4a,"RefreshDLC","CaptureStartupDlc",null),
            (223,0x06003a53,"LoadPersistentAssets","CaptureStartupDlcPersistent",null),
        };
        Require(!move.Body.HasExceptionHandlers &&
            (original ? iterator.MetadataToken.ToUInt32()==0x02000e8e && move.MetadataToken.ToUInt32()==0x06005b5a
                && instructions.Length==414 : instructions.Length==427));
        int added=0;
        foreach(var site in sites) {
            int index=site.Index+added;
            var anchor=instructions[index];
            if (site.Token==0) Require(anchor.OpCode==OpCodes.Ldc_I4_0);
            else Require(anchor.OpCode==OpCodes.Call && anchor.Operand is MethodReference call && !call.HasThis &&
                call.Name==site.Target && (!original || call.MetadataToken.ToUInt32()==site.Token) &&
                (site.Parameter==null || call.ReturnType.FullName==site.Parameter));
            void CheckHook(MethodReference hook) {
                Require(hook!=null && hook.Name==site.Hook && !hook.HasThis &&
                    hook.DeclaringType.FullName=="CupheadUnityBootAudioObservation" &&
                    hook.ReturnType.FullName=="System.Void" &&
                    hook.Parameters.Count==(site.Parameter==null?0:1) &&
                    (site.Parameter==null || hook.Parameters[0].ParameterType.FullName==site.Parameter));
            }
            if (original) {
                var helper=observer.Methods.Single(m=>m.Name==site.Hook && m.IsPublic && m.IsStatic);
                CheckHook(helper);
                var il=move.Body.GetILProcessor();
                if (site.Parameter!=null) {
                    var dup=il.Create(OpCodes.Dup);
                    il.InsertAfter(anchor,dup);
                    anchor=dup;
                }
                il.InsertAfter(anchor,il.Create(OpCodes.Call,game.ImportReference(helper)));
            } else {
                int next=index+1;
                if (site.Parameter!=null) Require(instructions[next++].OpCode==OpCodes.Dup);
                Require(instructions[next].OpCode==OpCodes.Call && instructions[next].Operand is MethodReference hook &&
                    hook.DeclaringType.Scope is AssemblyNameReference scope && scope.Name==assembly);
                CheckHook((MethodReference)instructions[next].Operand);
                added+=site.Parameter==null?1:2;
            }
        }
        if (!original) {
            // Original branches still target original instructions, never any
            // introduced observation. Preserve the accepted title load hook.
            var emitted=new System.Collections.Generic.HashSet<Instruction>();
            int shift=0;
            foreach(var site in sites) {
                int width=site.Parameter==null?1:2;
                for(int n=1;n<=width;++n) emitted.Add(instructions[site.Index+shift+n]);
                shift+=width;
            }
            Require(!instructions.Any(x=>x.Operand is Instruction one && emitted.Contains(one) ||
                    x.Operand is Instruction[] many && many.Any(emitted.Contains)));
            Require(instructions[403+added].OpCode==OpCodes.Call && instructions[404+added].OpCode==OpCodes.Dup &&
                    instructions[405+added].Operand is MethodReference title && title.Name=="CaptureTitleRequest");
        }
    }

    // Only the exact four-argument stock material Blit. The observation
    // trampoline forwards unchanged arguments and calls Graphics.Blit once.
    static void WriteOpeningKeys(ModuleDefinition game,string path)
    {
        var method=game.Types.Single(t=>t.FullName=="ChromaticAberrationFilmGrain")
            .Methods.Single(m=>m.Name=="OnRenderImage" && m.MetadataToken.ToUInt32()==0x06000d57);
        var indices=new[]{9,15,39,114,126,132,138};
        var keys=indices.Select(i=>{
            var op=method.Body.Instructions[i];
            Require(op.OpCode==OpCodes.Ldstr && op.Operand is string);
            var key=(string)op.Operand;
            Require(System.Text.RegularExpressions.Regex.IsMatch(key,@"\A[A-Za-z_][A-Za-z0-9_]{0,63}\z"));
            return key;
        }).ToArray();
        Require(keys.Distinct(StringComparer.Ordinal).Count()==7);
        using var stream=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None);
        using var writer=new StreamWriter(stream,System.Text.Encoding.ASCII);
        foreach(var key in keys) writer.WriteLine(key);
    }

    static void ObserveOpeningMaterialBlit(ModuleDefinition game,TypeDefinition observer,string assembly,bool original)
    {
        string[] args={"UnityEngine.Texture","UnityEngine.RenderTexture","UnityEngine.Material","System.Int32"};
        var type=game.Types.Single(t=>t.FullName=="ChromaticAberrationFilmGrain");
        var method=type.Methods.Single(m=>m.Name=="OnRenderImage" && !m.IsStatic && m.HasBody);
        var code=method.Body.Instructions;
        Require(code.Count==171+(original?0:EffectPrefixLength) && !method.Body.HasExceptionHandlers &&
                method.ReturnType.FullName=="System.Void" &&
                method.Parameters.Select(p=>p.ParameterType.FullName)
                    .SequenceEqual(new[]{"UnityEngine.RenderTexture","UnityEngine.RenderTexture"}));
        bool Signature(MethodReference m) => !m.HasThis && m.ReturnType.FullName=="System.Void" &&
            m.Parameters.Select(p=>p.ParameterType.FullName).SequenceEqual(args);
        int shift=original?0:EffectPrefixLength;
        var site=code[169+shift];
        Require(site.OpCode==OpCodes.Call && site.Operand is MethodReference && code[170+shift].OpCode==OpCodes.Ret);
        var call=(MethodReference)site.Operand;
        Require(Signature(call));
        if (original) {
            Require(type.MetadataToken.ToUInt32()==0x020003e2 && method.MetadataToken.ToUInt32()==0x06000d57 &&
                    call.MetadataToken.ToUInt32()==0x0a00063c && call.Name=="Blit" &&
                    call.DeclaringType.FullName=="UnityEngine.Graphics" &&
                    call.DeclaringType.Scope.Name=="UnityEngine.CoreModule");
            var hook=observer.Methods.Single(m=>m.Name=="ObserveOpeningMaterialBlit" && m.IsPublic && m.IsStatic);
            Require(Signature(hook) && hook.HasBody &&
                    hook.Body.Instructions.Count(ins=>ins.OpCode==OpCodes.Call && ins.Operand is MethodReference m &&
                        m.Name=="Blit" && m.DeclaringType.FullName=="UnityEngine.Graphics" &&
                        m.DeclaringType.Scope.Name=="UnityEngine.CoreModule" && Signature(m))==1);
            site.Operand=game.ImportReference(hook);
        } else {
            Require(call.Name=="ObserveOpeningMaterialBlit" &&
                    call.DeclaringType.FullName=="CupheadUnityBootAudioObservation" &&
                    call.DeclaringType.Scope is AssemblyNameReference scope && scope.Name==assembly);
        }
    }

    // Exact two-argument no-material branch, independently from the material hook.
    static void ObserveOpeningPlainBlit(ModuleDefinition game,TypeDefinition observer,string assembly,bool original)
    {
        string[] args={"UnityEngine.Texture","UnityEngine.RenderTexture"};
        bool Signature(MethodReference m) => !m.HasThis && m.ReturnType.FullName=="System.Void" &&
            m.Parameters.Select(p=>p.ParameterType.FullName).SequenceEqual(args);
        bool Stock(MethodReference m) => Signature(m) && m.MetadataToken.ToUInt32()==0x0a000635 &&
            m.Name=="Blit" && m.DeclaringType.FullName=="UnityEngine.Graphics" &&
            m.DeclaringType.Scope.Name=="UnityEngine.CoreModule";
        var type=game.Types.Single(t=>t.FullName=="ChromaticAberrationFilmGrain");
        var method=type.Methods.Single(m=>m.Name=="OnRenderImage" && !m.IsStatic && m.HasBody);
        var code=method.Body.Instructions;
        Require(code.Count==171+(original?0:EffectPrefixLength) && !method.Body.HasExceptionHandlers);
        var entry=code.Single(i=>i.OpCode==OpCodes.Call && i.Operand is MethodReference m &&
            (original ? Stock(m) : m.Name=="ObserveOpeningPlainBlit" && Signature(m) &&
             m.DeclaringType.FullName=="CupheadUnityBootAudioObservation" &&
             m.DeclaringType.Scope is AssemblyNameReference scope && scope.Name==assembly));
        if (!original) return;
        Require(type.MetadataToken.ToUInt32()==0x020003e2 && method.MetadataToken.ToUInt32()==0x06000d57);
        var hook=observer.Methods.Single(m=>m.Name=="ObserveOpeningPlainBlit" && m.IsPublic && m.IsStatic);
        Require(Signature(hook) && hook.HasBody &&
                hook.Body.Instructions.Count(i=>i.OpCode==OpCodes.Call && i.Operand is MethodReference m &&
                    Signature(m) && m.Name=="Blit" && m.DeclaringType.FullName=="UnityEngine.Graphics" &&
                    m.DeclaringType.Scope.Name=="UnityEngine.CoreModule")==1);
        entry.Operand=game.ImportReference(hook);
    }

    // Observe the host's actual callback entry order; do not replace a
    // callback, insert an image effect, or change its order or target pair.
    const int EffectPrefixLength=5;
    static void ObserveOpeningEffectOrder(ModuleDefinition game,TypeDefinition observer,string assembly,bool original)
    {
        var shapeArgs=new[]{"UnityEngine.RenderTexture","UnityEngine.RenderTexture"};
        var probeArgs=new[]{"UnityEngine.Component",shapeArgs[0],shapeArgs[1],"System.Int32"};
        bool HookSignature(MethodReference m) => !m.HasThis && m.ReturnType.FullName=="System.Void" &&
            m.Parameters.Select(p=>p.ParameterType.FullName).SequenceEqual(probeArgs);
        void Observe(string name,uint typeToken,uint methodToken,int size,OpCode kind) {
            var type=game.Types.Single(t=>t.FullName==name);
            var method=type.Methods.Single(m=>m.Name=="OnRenderImage" && !m.IsStatic && m.HasBody);
            var code=method.Body.Instructions;
            Require(method.ReturnType.FullName=="System.Void" && !method.Body.HasExceptionHandlers &&
                method.Parameters.Select(p=>p.ParameterType.FullName).SequenceEqual(shapeArgs) &&
                code.Count==size+(original?0:EffectPrefixLength) && code[code.Count-1].OpCode==OpCodes.Ret &&
                code[original?0:EffectPrefixLength].OpCode==OpCodes.Ldarg_0);
            if (original) {
                Require(type.MetadataToken.ToUInt32()==typeToken && method.MetadataToken.ToUInt32()==methodToken);
                var hook=observer.Methods.Single(m=>m.Name=="ObserveOpeningEffectEntry" &&
                    m.IsPublic && m.IsStatic && m.HasBody && HookSignature(m));
                var first=code[0];
                var il=method.Body.GetILProcessor();
                foreach (var op in new[]{OpCodes.Ldarg_0,OpCodes.Ldarg_1,OpCodes.Ldarg_2,kind})
                    il.InsertBefore(first,il.Create(op));
                il.InsertBefore(first,il.Create(OpCodes.Call,game.ImportReference(hook)));
            } else {
                Require(code[0].OpCode==OpCodes.Ldarg_0 && code[1].OpCode==OpCodes.Ldarg_1 &&
                    code[2].OpCode==OpCodes.Ldarg_2 && code[3].OpCode==kind &&
                    code[4].OpCode==OpCodes.Call && code[4].Operand is MethodReference call &&
                    call.Name=="ObserveOpeningEffectEntry" && HookSignature(call) &&
                    call.DeclaringType.FullName=="CupheadUnityBootAudioObservation" &&
                    call.DeclaringType.Scope is AssemblyNameReference scope && scope.Name==assembly);
            }
        }
        Observe("ChromaticAberrationFilmGrain",0x020003e2,0x06000d57,171,OpCodes.Ldc_I4_1);
        Observe("BlurGamma",0x020003df,0x06000d4d,120,OpCodes.Ldc_I4_2);
    }

    // Both opening effects inherit this exact Start entry. Observe the
    // receiver before the original virtual CheckResources; never call or
    // change that virtual dispatch in the observer.
    static void ObserveOpeningEffectStart(ModuleDefinition game,TypeDefinition observer,string assembly,bool original)
    {
        const string owner="UnityStandardAssets.ImageEffects.PostEffectsBase";
        const string hookName="ObserveOpeningEffectStart";
        bool Signature(MethodReference m) => !m.HasThis && m.ReturnType.FullName=="System.Void" &&
            m.Parameters.Count==1 && m.Parameters[0].ParameterType.FullName=="UnityEngine.Component";
        var type=game.Types.Single(t=>t.FullName==owner);
        foreach (var effect in new[]{"ChromaticAberrationFilmGrain","BlurGamma"}) {
            var derived=game.Types.Single(t=>t.FullName==effect);
            Require(derived.BaseType!=null && derived.BaseType.Resolve()==type &&
                !derived.Methods.Any(m=>m.Name=="Start" && m.HasThis && m.Parameters.Count==0));
        }
        var method=type.Methods.Single(m=>m.Name=="Start" && m.HasThis && m.Parameters.Count==0);
        var body=method.Body;
        var code=body.Instructions;
        int offset=original?0:2;
        Require(method.ReturnType.FullName=="System.Void" && !body.HasExceptionHandlers &&
            code.Count==offset+4 && code[offset].OpCode==OpCodes.Ldarg_0 &&
            code[offset+1].OpCode==OpCodes.Callvirt && code[offset+1].Operand is MethodReference stock &&
            stock.DeclaringType.FullName==owner && stock.Name=="CheckResources" && stock.HasThis &&
            stock.Parameters.Count==0 && stock.ReturnType.FullName=="System.Boolean" &&
            code[offset+2].OpCode==OpCodes.Pop && code[offset+3].OpCode==OpCodes.Ret);
        if (original) {
            Require(type.MetadataToken.ToUInt32()==0x02000ce1 && method.MetadataToken.ToUInt32()==0x0600523d &&
                ((MethodReference)code[1].Operand).MetadataToken.ToUInt32()==0x0600523c);
            var hook=observer.Methods.Single(m=>m.Name==hookName && m.IsPublic && m.HasBody && Signature(m));
            var first=code[0];
            var il=body.GetILProcessor();
            il.InsertBefore(first,il.Create(OpCodes.Ldarg_0));
            il.InsertBefore(first,il.Create(OpCodes.Call,game.ImportReference(hook)));
        } else {
            Require(code[0].OpCode==OpCodes.Ldarg_0 && code[1].OpCode==OpCodes.Call &&
                code[1].Operand is MethodReference call && call.Name==hookName && Signature(call) &&
                call.DeclaringType.FullName=="CupheadUnityBootAudioObservation" &&
                call.DeclaringType.Scope is AssemblyNameReference scope && scope.Name==assembly);
        }
    }

    // Exact original film-grain MoveNext consumes the stock Time.deltaTime.
    // Observe a duplicate of the returned value, never substitute a clock.
    static string ObserveOpeningTime(ModuleDefinition game,TypeDefinition observer,string assembly,string scope)
    {
        bool original=scope==null;
        var move=original?(MethodDefinition)game.LookupToken(0x06005b42):
            game.GetType(scope).Methods.Single(m=>m.Name=="MoveNext" && !m.IsStatic);
        Require(move.Name=="MoveNext" && move.HasThis && move.HasBody && !move.Body.HasExceptionHandlers &&
                move.Parameters.Count==0 && move.ReturnType.FullName=="System.Boolean");
        if (original)
            Require(move.DeclaringType.MetadataToken.ToUInt32()==0x02000e8a);
        var getter=move.Body.Instructions.Single(i=>i.OpCode==OpCodes.Call && i.Operand is MethodReference m &&
            m.Name=="get_deltaTime" && m.DeclaringType.FullName=="UnityEngine.Time" &&
            m.DeclaringType.Scope.Name=="UnityEngine.CoreModule" && !m.HasThis &&
            m.Parameters.Count==0 && m.ReturnType.FullName=="System.Single");
        bool Hook(MethodReference m) => m.Name=="CaptureOpeningDeltaTime" && !m.HasThis &&
            m.Parameters.Count==1 && m.Parameters[0].ParameterType.FullName=="System.Single" &&
            m.ReturnType.FullName=="System.Void" &&
            m.DeclaringType.FullName=="CupheadUnityBootAudioObservation";
        if (original) {
            Require(((MethodReference)getter.Operand).MetadataToken.ToUInt32()==0x0a000182);
            var method=observer.Methods.Single(m=>Hook(m) && m.IsPublic && m.IsStatic && m.HasBody);
            var il=move.Body.GetILProcessor();
            var copy=il.Create(OpCodes.Dup);
            il.InsertAfter(getter,copy);
            il.InsertAfter(copy,il.Create(OpCodes.Call,game.ImportReference(method)));
        } else {
            Require(getter.Next!=null && getter.Next.OpCode==OpCodes.Dup &&
                    getter.Next.Next!=null && getter.Next.Next.OpCode==OpCodes.Call &&
                    getter.Next.Next.Operand is MethodReference m && Hook(m) &&
                    m.DeclaringType.Scope is AssemblyNameReference a && a.Name==assembly);
        }
        return move.DeclaringType.FullName;
    }

    static void ObserveFullInit(ModuleDefinition game,TypeDefinition observer,string assembly,bool original)
    {
        var cup=game.Types.Single(t=>t.FullName=="Cuphead");
        var init=cup.Methods.Single(m=>m.Name=="Init" && m.HasBody && m.IsStatic &&
            m.ReturnType.FullName=="System.Void" && m.Parameters.Count==1 &&
            m.Parameters[0].ParameterType.FullName=="System.Boolean");
        // Observe returned operations in the original full and light calls
        // separately. Null-derefs before a particular operation cannot appear
        // as successful completion of that operation.
        var sites=new (int Index,uint Token,string Name,OpCode Opcode)[] {
            (5,0x2b000070,"Load",OpCodes.Call),
            (6,0x2b000071,"Instantiate",OpCodes.Call),
            (24,0x0a00015d,"SetActive",OpCodes.Callvirt),
            (29,0x0a00015d,"SetActive",OpCodes.Callvirt),
            (34,0x0a00015d,"SetActive",OpCodes.Callvirt),
            (35,0x06004255,"Awake",OpCodes.Call),
            (39,0x06003ad9,"Init",OpCodes.Callvirt),
            (41,0x06004338,"Init",OpCodes.Callvirt),
            (42,0x06004256,"Init",OpCodes.Call),
        };
        var code=init.Body.Instructions.ToArray();
        Require(!init.Body.HasExceptionHandlers && (original ? cup.MetadataToken.ToUInt32()==0x020003ed &&
                init.MetadataToken.ToUInt32()==0x06000d92 && code.Length==46 :
                code.Length==46+3*(sites.Length+1)+2));
        void Signature(MethodReference hook) {
            Require(hook.Name=="CaptureCupheadInit" && !hook.HasThis &&
                hook.DeclaringType.FullName=="CupheadUnityBootAudioObservation" &&
                hook.ReturnType.FullName=="System.Void" && hook.Parameters.Count==2 &&
                hook.Parameters[0].ParameterType.FullName=="System.Boolean" &&
                hook.Parameters[1].ParameterType.FullName=="System.Int32");
        }
        bool CoreCloneHook(MethodReference m) => m.Name=="CaptureCoreClone" && !m.HasThis &&
            m.DeclaringType.FullName=="CupheadUnityBootAudioObservation" &&
            m.ReturnType.FullName=="System.Void" && m.Parameters.Count==1 &&
            m.Parameters[0].ParameterType.FullName=="UnityEngine.Object";
        MethodReference reference=null,cloneHook=null;
        ILProcessor il=null;
        if (original) {
            cloneHook=game.ImportReference(observer.Methods.Single(m=>m.IsStatic && m.IsPublic && CoreCloneHook(m)));
            var helper=observer.Methods.Single(m=>m.Name=="CaptureCupheadInit" && m.IsStatic && m.IsPublic);
            Signature(helper);
            reference=game.ImportReference(helper);
            il=init.Body.GetILProcessor();
        }
        var added=new System.Collections.Generic.HashSet<Instruction>();
        void Read(int start,int site) {
            Require(code[start].OpCode==OpCodes.Ldarg_0 && code[start+1].OpCode==OpCodes.Ldc_I4 &&
                code[start+1].Operand is int id && id==site &&
                code[start+2].OpCode==OpCodes.Call && code[start+2].Operand is MethodReference hook &&
                hook.DeclaringType.Scope is AssemblyNameReference dep && dep.Name==assembly);
            Signature((MethodReference)code[start+2].Operand);
            for(int j=0;j<3;++j) added.Add(code[start+j]);
        }
        if (original) {
            il.InsertBefore(code[0],il.Create(OpCodes.Ldarg_0));
            il.InsertBefore(code[0],il.Create(OpCodes.Ldc_I4,0));
            il.InsertBefore(code[0],il.Create(OpCodes.Call,reference));
        } else Read(0,0);
        for (int n=0;n<sites.Length;++n) {
            var site=sites[n];
            int index=site.Index+(original?0:3*(n+1)+(n>1?2:0));
            var ins=code[index];
            Require(ins.OpCode==site.Opcode && ins.Operand is MethodReference call &&
                call.Name==site.Name && (!original || call.MetadataToken.ToUInt32()==site.Token));
            if (original) {
                var flag=il.Create(OpCodes.Ldarg_0);
                var id=il.Create(OpCodes.Ldc_I4,n+1);
                il.InsertAfter(ins,flag);
                il.InsertAfter(flag,id);
                il.InsertAfter(id,il.Create(OpCodes.Call,reference));
                if (n==1) {
                    var copy=il.Create(OpCodes.Dup);
                    il.InsertAfter(ins,copy);
                    il.InsertAfter(copy,il.Create(OpCodes.Call,cloneHook));
                }
            } else if (n==1) {
                Require(code[index+1].OpCode==OpCodes.Dup && code[index+2].OpCode==OpCodes.Call &&
                    code[index+2].Operand is MethodReference hook && CoreCloneHook(hook) &&
                    hook.DeclaringType.Scope is AssemblyNameReference dep && dep.Name==assembly);
                added.Add(code[index+1]);
                added.Add(code[index+2]);
                Read(index+3,n+1);
            } else Read(index+1,n+1);
        }
        if (!original)
            Require(!code.Any(x=>x.Operand is Instruction one && added.Contains(one)));
    }

    static void ObserveOnlineBoundary(ModuleDefinition game,TypeDefinition observer,string assembly,bool original)
    {
        var sites=new (string Type,uint Owner,string Method,uint Token,int Count,(int Index,OpCode Op,uint Edge,string Name,string Hook,string Reply)[] Sites)[] {
            ("OnlineManager",0x020009c7,"Init",0x06003ad9,7,new[] {
                (2,OpCodes.Call,0x06003ad8u,"set_Interface","CaptureOnlineAssigned",(string)null),
            }),
            ("OnlineInterfaceSteam",0x020009c6,"Init",0x06003abb,17,new[] {
                (2,OpCodes.Newobj,0x0a00042eu,".ctor","CaptureOnlineGameObject",(string)null),
                (3,OpCodes.Call,0x2b00027du,"AddComponent","CaptureOnlineComponent",(string)null),
                (10,OpCodes.Callvirt,0x0a00041eu,"SetParent","CaptureOnlineParent",(string)null),
                (11,OpCodes.Call,0x06004ecdu,"get_Initialized","CaptureOnlineSteamReady","System.Boolean"),
                (14,OpCodes.Call,0x0a000a92u,"RequestCurrentStats","CaptureOnlineStats","System.Boolean"),
            }),
            ("SteamManager",0x02000c5f,".ctor",0x06004ecb,3,new[] {
                (1,OpCodes.Call,0x0a00042du,".ctor","CaptureSteamConstructed",(string)null),
            }),
            ("SteamManager",0x02000c5f,"Awake",0x06004ecf,53,new[] {
                (0,OpCodes.Ldsfld,0u,"","CaptureSteamAwake",(string)null),
                (15,OpCodes.Call,0x0a000f6du,"Test","CaptureSteamPacksize","System.Boolean"),
                (20,OpCodes.Call,0x0a000f6eu,"Test","CaptureSteamDllCheck","System.Boolean"),
                (27,OpCodes.Call,0x0a000f70u,"RestartAppIfNecessary","CaptureSteamRestart","System.Boolean"),
                (29,OpCodes.Call,0x0a0007bfu,"Quit","CaptureSteamRestartQuit",(string)null),
                (38,OpCodes.Call,0x0a0007bfu,"Quit","CaptureSteamErrorQuit",(string)null),
                (41,OpCodes.Call,0x0a000f71u,"Init","CaptureSteamInit","System.Boolean"),
            }),
            ("SteamManager",0x02000c5f,"OnEnable",0x06004ed0,22,new[] {
                (0,OpCodes.Ldsfld,0u,"","CaptureSteamOnEnable",(string)null),
            }),
        };
        foreach(var host in sites) {
            var type=game.Types.Single(t=>t.FullName==host.Type);
            var method=type.Methods.Single(m=>m.Name==host.Method && !m.IsStatic && m.HasBody &&
                m.ReturnType.FullName=="System.Void" && m.Parameters.Count==0);
            var code=method.Body.Instructions.ToArray();
            Require(method.Body.HasExceptionHandlers==(host.Type=="SteamManager" && host.Method=="Awake") && (original ?
                type.MetadataToken.ToUInt32()==host.Owner && method.MetadataToken.ToUInt32()==host.Token &&
                code.Length==host.Count : code.Length==host.Count+host.Sites.Sum(s=>s.Reply==null?1:2)));
            int shift=0;
            foreach(var site in host.Sites) {
                var anchor=code[site.Index+shift+(!original && site.Edge==0?1:0)];
                Require(anchor.OpCode==site.Op);
                if (site.Edge!=0)
                    Require(anchor.Operand is MethodReference call && call.Name==site.Name &&
                        (!original || call.MetadataToken.ToUInt32()==site.Edge) &&
                        (site.Reply==null || call.ReturnType.FullName==site.Reply));
                void Shape(MethodReference hook) {
                    Require(hook.Name==site.Hook && !hook.HasThis && hook.ReturnType.FullName=="System.Void" &&
                        hook.DeclaringType.FullName=="CupheadUnityBootAudioObservation" &&
                        hook.Parameters.Count==(site.Reply==null?0:1) &&
                        (site.Reply==null || hook.Parameters[0].ParameterType.FullName==site.Reply));
                }
                if (original) {
                    var hook=observer.Methods.Single(m=>m.Name==site.Hook && m.IsPublic && m.IsStatic);
                    Shape(hook);
                    var il=method.Body.GetILProcessor();
                    if(site.Reply!=null) {
                        var dup=il.Create(OpCodes.Dup);
                        il.InsertAfter(anchor,dup);
                        anchor=dup;
                    }
                    if (site.Edge==0)
                        il.InsertBefore(anchor,il.Create(OpCodes.Call,game.ImportReference(hook)));
                    else
                        il.InsertAfter(anchor,il.Create(OpCodes.Call,game.ImportReference(hook)));
                } else {
                    int next=site.Index+shift+(site.Edge==0?0:1);
                    if (site.Reply!=null) Require(code[next++].OpCode==OpCodes.Dup);
                    Require(code[next].OpCode==OpCodes.Call && code[next].Operand is MethodReference hook &&
                        hook.DeclaringType.Scope is AssemblyNameReference scope && scope.Name==assembly);
                    Shape((MethodReference)code[next].Operand);
                    shift+=site.Reply==null?1:2;
                }
            }
        }
    }

    static int Main(string[] args)
    {
        string phase="weave_configuration_refused";
        string temporary=null;
        bool created=false;
        try {
            Require(args.Length==2 || args.Length==3);
            string managed=Path.GetFullPath(args[0]),games=Path.Combine(managed,"Assembly-CSharp.dll");
            string helper=Path.GetFullPath(args[1]);
            Require(string.Equals(managed,Path.GetDirectoryName(helper),StringComparison.OrdinalIgnoreCase));
            temporary=games+".probe-next";
            phase="weave_game_digest_refused";
            Require(Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(games))).Equals(GameSha,
                                                                                       StringComparison.OrdinalIgnoreCase));
            phase="weave_module_read_refused";
            using var resolver=new DefaultAssemblyResolver();
            // Resolve Unity/Mono assembly metadata from the matched staged
            // installation first, not the observer's modern dotnet runtime.
            foreach (string directory in resolver.GetSearchDirectories())
                resolver.RemoveSearchDirectory(directory);
            resolver.AddSearchDirectory(managed);
            var parameters=new ReaderParameters { InMemory=true, AssemblyResolver=resolver };
            string assembly,openingClockOwner;
            string[] scope,eventScope;
            using(var game=ModuleDefinition.ReadModule(games,parameters))
            using(var module=ModuleDefinition.ReadModule(helper,parameters)) {
                phase="weave_assembly_scope_refused";
                assembly=module.Assembly.Name.Name;
                Require(game.Assembly.Name.Name=="Assembly-CSharp" && !game.Assembly.Name.HasPublicKey &&
                        assembly=="CupheadBootAudioObserver" &&
                        !game.AssemblyReferences.Any(r=>r.Name==assembly));
                phase="weave_observer_scope_refused";
                var gameCore=game.AssemblyReferences.Single(r=>r.Name=="mscorlib");
                var helperCore=module.AssemblyReferences.Single(r=>r.Name=="mscorlib");
                using (var playerCore=ModuleDefinition.ReadModule(Path.Combine(managed,"mscorlib.dll"),parameters)) {
                    Require(helperCore.FullName==playerCore.Assembly.Name.FullName &&
                            gameCore.FullName==playerCore.Assembly.Name.FullName);
                }
                scope=ObserverScope(game,true);
                phase="weave_event_scope_refused";
                eventScope=EventScope(game,true);
                var observer=module.Types.Single(t=>t.FullName=="CupheadUnityBootAudioObservation");
                phase="weave_manager_prefix_refused";
                Prefix(game,observer,"CaptureManager","AudioManagerComponent",0x020003c9,0x06000c4e);
                phase="weave_selection_prefix_refused";
                Prefix(game,observer,"CaptureSelection","AudioNoiseHandler",0x020003ce,0x06000cad);
                phase="weave_event_epilogue_refused";
                AppendEventsObserver(game,observer);
                phase="weave_fx_prefix_refused";
                PrefixFxObserver(game,observer);
                phase="weave_title_prefix_refused";
                PrefixTitleObserver(game,observer);
                phase="weave_startup_handoff_prefix_refused";
                ObserveStartupHandoff(game,observer,assembly,true);
                phase="weave_startup_progress_prefix_refused";
                ObserveStartupProgress(game,observer,assembly,true);
                phase="weave_cuphead_init_prefix_refused";
                ObserveFullInit(game,observer,assembly,true);
                phase="weave_startup_prefab_awake_refused";
                Prefix(game,observer,"CaptureBootCupheadAwake","Cuphead",0x020003ed,0x06000d96);
                Prefix(game,observer,"CaptureBootRendererAwake","CupheadRenderer",0x02000af9,0x06004411);
                Prefix(game,observer,"CaptureCoreLoaderAwake","AssetLoader`1",0x020003a4,0x06000b70,OpCodes.Ldsfld);
                phase="weave_online_boundary_prefix_refused";
                ObserveOnlineBoundary(game,observer,assembly,true);
                phase="weave_opening_blit_refused";
                ObserveOpeningMaterialBlit(game,observer,assembly,true);
                phase="weave_opening_plain_blit_refused";
                ObserveOpeningPlainBlit(game,observer,assembly,true);
                phase="weave_opening_time_refused";
                openingClockOwner=ObserveOpeningTime(game,observer,assembly,null);
                if (args.Length==3) {
                    phase="weave_opening_keys_refused";
                    string keyFile=Path.GetFullPath(args[2]);
                    Require(Path.GetFileName(keyFile)=="opening-keys.private.txt");
                    WriteOpeningKeys(game,keyFile);
                }
                phase="weave_opening_order_refused";
                ObserveOpeningEffectOrder(game,observer,assembly,true);
                ObserveOpeningEffectStart(game,observer,assembly,true);
                phase="weave_write_refused";
                using var output=new FileStream(temporary,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None);
                created=true;
                game.Write(output);
            }
            phase="weave_readback_refused";
            using(var check=ModuleDefinition.ReadModule(temporary,parameters)) {
                Require(ObserverScope(check,false).SequenceEqual(scope,StringComparer.Ordinal));
                CheckPrefix(check,"AudioManagerComponent","CaptureManager",assembly);
                CheckPrefix(check,"AudioNoiseHandler","CaptureSelection",assembly);
                phase="weave_event_readback_refused";
                Require(EventScope(check,false).SequenceEqual(eventScope,StringComparer.Ordinal));
                CheckEventsObserver(check,assembly);
                phase="weave_fx_readback_refused";
                CheckFxObserver(check,assembly);
                phase="weave_title_readback_refused";
                CheckTitleObserver(check,assembly);
                phase="weave_startup_handoff_readback_refused";
                ObserveStartupHandoff(check,null,assembly,false);
                phase="weave_startup_progress_readback_refused";
                ObserveStartupProgress(check,null,assembly,false);
                phase="weave_cuphead_init_readback_refused";
                ObserveFullInit(check,null,assembly,false);
                phase="weave_startup_prefab_awake_readback_refused";
                CheckPrefix(check,"Cuphead","CaptureBootCupheadAwake",assembly);
                CheckPrefix(check,"CupheadRenderer","CaptureBootRendererAwake",assembly);
                CheckPrefix(check,"AssetLoader`1","CaptureCoreLoaderAwake",assembly,OpCodes.Ldsfld);
                phase="weave_online_boundary_readback_refused";
                ObserveOnlineBoundary(check,null,assembly,false);
                phase="weave_opening_blit_readback_refused";
                ObserveOpeningMaterialBlit(check,null,assembly,false);
                phase="weave_opening_plain_blit_readback_refused";
                ObserveOpeningPlainBlit(check,null,assembly,false);
                phase="weave_opening_time_readback_refused";
                ObserveOpeningTime(check,null,assembly,openingClockOwner);
                phase="weave_opening_order_readback_refused";
                ObserveOpeningEffectOrder(check,null,assembly,false);
                ObserveOpeningEffectStart(check,null,assembly,false);
            }
            phase="weave_replace_refused";
            File.Move(temporary,games,true);
            created=false;
            Console.WriteLine("weave_complete");
            return 0;
        } catch(EventScopeError error) {
            Console.WriteLine(error.Phase);
            return 1;
        } catch(AssemblyResolutionException) {
            Console.WriteLine(phase=="weave_write_refused" ? "weave_write_resolution_refused" : phase);
            return 1;
        } catch(Exception) {
            // No exception, hash, metadata or source path in workflow logs.
            Console.WriteLine(phase);
            return 1;
        } finally {
            if (created) {
                try { File.Delete(temporary); } catch(IOException) { } catch(UnauthorizedAccessException) { }
            }
        }
    }
}

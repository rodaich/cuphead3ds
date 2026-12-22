// Private, read-only pre-Awake observation. Exact source/engine authentication
// and the callback boundary are the responsibility of the isolated runner.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Reflection;
using UnityEngine;

public static class CupheadUnityBootAudioObservation
{
    private const BindingFlags Own = BindingFlags.Instance | BindingFlags.Public |
                                     BindingFlags.NonPublic | BindingFlags.DeclaredOnly;

    private sealed class Refusal : Exception
    {
        public readonly string Phase;
        public Refusal(string phase) { Phase=phase; }
    }

    private static void Check(bool condition, string phase="shape")
    {
        if (!condition) throw new Refusal(phase);
    }

    private static FieldInfo Field(Type host, string name)
    {
        // The private weaver authenticated source tokens and compared their
        // rewritten field schema before replacing the disposable assembly.
        FieldInfo f = host.GetField(name, Own);
        Check(f != null && f.DeclaringType == host && !f.IsStatic,"field");
        return f;
    }

    private static int Identity(List<object> identities, object value)
    {
        for (int i=0; i<identities.Count; ++i)
            if (ObjectReference(identities[i], value)) return i;
        Check(identities.Count < 256);
        identities.Add(value);
        return identities.Count-1;
    }

    private static bool ObjectReference(object a, object b)
    {
        return System.Object.ReferenceEquals(a,b);
    }

    private static void Word(TextWriter output, int value)
    {
        output.Write(' ');
        output.Write(value.ToString(CultureInfo.InvariantCulture));
    }

    private static Array ListStorage(TextWriter output, object value, Type element, List<object> lists,
                                     List<object> backings, out int count)
    {
        count=0;
        output.Write("L");
        if (ObjectReference(value,null)) {
            Word(output,-1); output.WriteLine();
            return null;
        }
        Type t=value.GetType();
        Check(t.IsGenericType && t.GetGenericTypeDefinition()==typeof(List<>) &&
              t.GetGenericArguments()[0]==element);
        Array items=Field(t,"_items").GetValue(value) as Array;
        count=(int)Field(t,"_size").GetValue(value);
        int version=(int)Field(t,"_version").GetValue(value);
        Check(items!=null && items.GetType()==element.MakeArrayType() &&
              count>=0 && count<=64 && items.Length>=count && items.Length<=256);
        for (int i=count; i<items.Length; ++i)
            Check(ObjectReference(items.GetValue(i),null));
        Word(output,Identity(lists,value));
        Word(output,Identity(backings,items));
        Word(output,count);
        Word(output,items.Length);
        Word(output,version);
        FieldInfo empty=t.GetField("EmptyArray",BindingFlags.Static|BindingFlags.Public|
                                                BindingFlags.NonPublic|BindingFlags.DeclaredOnly);
        Check(empty!=null && empty.FieldType==items.GetType() && empty.IsInitOnly,"empty_backing");
        Word(output,ObjectReference(items,empty.GetValue(null))?1:0);
        output.WriteLine();
        return items;
    }

    private static void WriteSourceList(TextWriter output, object value, Type source, List<object> lists,
                                        List<object> backings, List<object> nodes)
    {
        int count;
        Array items=ListStorage(output,value,source,lists,backings,out count);
        for (int i=0; i<count; ++i) {
            object row=items.GetValue(i);
            Check(!ObjectReference(row,null) && row.GetType()==source);
            int node=Identity(nodes,row);
            output.Write("S");
            Word(output,node);
            Word(output,(bool)Field(source,"noLoop").GetValue(row)?1:0);
            Word(output,FloatWord((float)Field(source,"originalVolume").GetValue(row)));
            Word(output,(bool)Field(source,"wasJustPlayed").GetValue(row)?1:0);
            Word(output,(bool)Field(source,"isFadedOut").GetValue(row)?1:0);
            output.WriteLine();
        }
    }

    private static void WriteSoundList(TextWriter output, object value, Type group, Type source,
                                       List<object> lists, List<object> backings, List<object> nodes,List<object> keys)
    {
        int count;
        Array rows=ListStorage(output,value,group,lists,backings,out count);
        for (int i=0; i<count; ++i) {
            object row=rows.GetValue(i);
            Check(!ObjectReference(row,null) && row.GetType()==group);
            int node=Identity(nodes,row);
            string key=(string)Field(group,"key").GetValue(row);
            Check(key!=null && key.Length<=2048);
            output.Write("G");
            Word(output,node);
            Word(output,Convert.ToInt32(Field(group,"trigger").GetValue(row),
                                       CultureInfo.InvariantCulture));
            Word(output,key.Length);
            for (int j=0; j<key.Length; ++j) Word(output,key[j]);
            Word(output,(bool)Field(group,"isPlaying").GetValue(row)?1:0);
            Word(output,(bool)Field(group,"activatedManually").GetValue(row)?1:0);
            Word(output,(bool)Field(group,"isFadedOut").GetValue(row)?1:0);
            Word(output,FloatWord((float)Field(group,"volume").GetValue(row)));
            var emit=(Transform)Field(group,"emissionTransform").GetValue(row);
            Check(ObjectReference(emit,null) || emit!=null,"owner_route");
            Word(output,ObjectReference(emit,null)?0:1);
            Word(output,Identity(keys,key));
            output.WriteLine();
            WriteSourceList(output,Field(group,"sources").GetValue(row),
                            source,lists,backings,nodes);
        }
    }

    private static string ExceptionClass(Exception error)
    {
        // Do not force the original Mono profile to resolve extra exception
        // types just to load the instrumentation.
        switch (error.GetType().FullName) {
            case "System.InvalidCastException": return "invalid_cast";
            case "System.Reflection.TargetException":
            case "System.Reflection.TargetInvocationException":
            case "System.MemberAccessException": return "reflection";
            case "System.ArgumentException": return "argument";
            case "System.NotSupportedException": return "unsupported";
            case "System.NotImplementedException": return "not_implemented";
            case "System.ExecutionEngineException": return "execution_engine";
            case "System.InvalidProgramException": return "invalid_program";
            case "System.Security.VerificationException": return "verification";
            case "System.Security.SecurityException": return "security";
            case "System.MissingMethodException":
            case "System.MissingFieldException":
            case "System.MissingMemberException": return "runtime_missing_member";
            case "System.Runtime.Serialization.SerializationException": return "serialization";
            case "System.Reflection.AmbiguousMatchException": return "ambiguous_match";
            case "System.TypeLoadException":
            case "System.TypeInitializationException": return "type_runtime";
            case "System.IO.IOException":
            case "System.UnauthorizedAccessException": return "io";
            default: return "other";
        }
    }

    // Call synchronously at the first instruction of the exact original
    // AudioManagerComponent.Awake. Output stays in the caller's private workspace.
    public static void WriteManager(object manager, TextWriter output)
    {
        string phase="manager_scope";
        try {
            Check(!ObjectReference(manager,null) && output!=null,"scope");
            Type t=manager.GetType();
            Module m=t.Module;
            Check(t.FullName=="AudioManagerComponent" && m.Assembly.GetName().Name=="Assembly-CSharp","scope");
            const BindingFlags Nested=BindingFlags.Public|BindingFlags.NonPublic;
            Type group=t.GetNestedType("SoundGroup",Nested);
            Check(group!=null && group.DeclaringType==t && group.Module==m,"scope");
            Type beside=t.GetNestedType("Source",Nested), under=group.GetNestedType("Source",Nested);
            Check((beside==null)!=(under==null),"scope");
            Type source=beside??under;
            Check(source.Module==m && source.DeclaringType==(beside==null?group:t),"scope");
            var lists=new List<object>();
            var backings=new List<object>();
            var nodes=new List<object>();
            var keys=new List<object>();
            phase="manager_channel";
            output.Write("cuphead-boot-audio-preawake-v2");
            Word(output,Convert.ToInt32(Field(t,"channel").GetValue(manager),CultureInfo.InvariantCulture));
            phase="manager_flags";
            Word(output,(bool)Field(t,"autoplayBGM").GetValue(manager)?1:0);
            Word(output,(bool)Field(t,"autoplayBGMPlaylist").GetValue(manager)?1:0);
            output.WriteLine();
            phase="manager_bgm_sources";
            WriteSourceList(output,Field(t,"bgmSources").GetValue(manager),source,lists,backings,nodes);
            phase="manager_bgm_alternates";
            WriteSourceList(output,Field(t,"bgmAlternates").GetValue(manager),source,lists,backings,nodes);
            phase="manager_sounds";
            WriteSoundList(output,Field(t,"sounds").GetValue(manager),group,source,lists,backings,nodes,keys);
            phase="manager_playlist";
            WriteSoundList(output,Field(t,"bgmPlaylist").GetValue(manager),group,source,lists,backings,nodes,keys);
            output.WriteLine("end");
        } catch(Refusal) { throw; }
        catch(Exception error) { throw new Refusal(phase+"_"+ExceptionClass(error)); }
    }

    private static void Mark(string path)
    {
        // Diagnostic files are empty and remain in the disposable session.
        using (new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.Read)) {}
    }

    private static void Capture(string leaf, Action<TextWriter> observe)
    {
        string path=null;
        try {
            string dir=Environment.GetEnvironmentVariable("CUPHEAD_AUDIO_PROBE_PRIVATE");
            if (String.IsNullOrEmpty(dir) || !Path.IsPathRooted(dir) || !Directory.Exists(dir)) return;
            path=Path.Combine(dir,leaf);
            try {
                Mark(path+".entered");
            } catch(IOException) {
                if (!File.Exists(path+".entered")) throw;
                // Even an earlier refused observation makes this ambiguous.
                Mark(path+".duplicate");
                return;
            }
            using(var content=new StringWriter(CultureInfo.InvariantCulture)) {
                observe(content);
                using(var file=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                using(var writer=new StreamWriter(file)) writer.Write(content.ToString());
            }
        } catch(Exception error) {
            // Never retain or surface exception text or fields.
            if (path!=null) {
                try { Mark(path+".refused"); } catch(Exception) {}
                var refusal=error as Refusal;
                try { Mark(path+".refused_"+(refusal==null?"exception":refusal.Phase)); } catch(Exception) {}
                if (refusal==null) {
                    try { Mark(path+".refused_capture_"+ExceptionClass(error)); } catch(Exception) {}
                }
            }
        }
    }

    private static System.Collections.IList RoleList(object value,Type element)
    {
        if (ObjectReference(value,null)) return null;
        Type list=value.GetType();
        var view=value as System.Collections.IList;
        Check(view!=null && list.IsGenericType && list.GetGenericTypeDefinition()==typeof(List<>) &&
              list.GetGenericArguments()[0]==element && view.Count>=0 && view.Count<=64,"shape");
        return view;
    }

    private static void WriteOwnerRoute(TextWriter output,Transform target,Transform expectedRoot)
    {
        var path=new List<int>();
        while (target!=expectedRoot) {
            Check(target!=null && path.Count<15,"owner_route");
            int sibling=target.GetSiblingIndex();
            Check(sibling>=0 && sibling<16,"owner_route");
            path.Add(sibling);
            target=target.parent;
        }
        Word(output,path.Count);
        for (int i=path.Count-1;i>=0;--i) Word(output,path[i]);
    }

    private static void WriteRoleSources(TextWriter output,object value,Type source,Transform root,Type deferred)
    {
        var rows=RoleList(value,source);
        int count=rows==null?0:rows.Count;
        output.Write("V");
        Word(output,count);
        output.WriteLine();
        for (int i=0;i<count;++i) {
            object row=rows[i];
            Check(!ObjectReference(row,null) && row.GetType()==source,"shape");
            var refField=Field(source,"audio");
            Check(refField.FieldType==typeof(AudioSource),"field");
            var audio=(AudioSource)refField.GetValue(row);
            int id=0;
            if (!ObjectReference(audio,null)) {
                Check(audio!=null,"shape"); // Refuse a destroyed Unity wrapper.
                id=audio.GetInstanceID();
                Check(id!=0,"shape");
            }
            output.Write("S");
            Word(output,id);
            Word(output,(bool)Field(source,"noLoop").GetValue(row)?1:0);
            if (!ObjectReference(root,null) && id!=0) {
                WriteOwnerRoute(output,audio.transform,root);
                var candidates=audio.GetComponents(deferred);
                Check(candidates!=null && candidates.Length<=48,"deferred_inventory");
                Word(output,candidates.Length);
                AssetName(output,audio.clip);
                AssetName(output,audio.outputAudioMixerGroup);
            }
            output.WriteLine();
        }
    }

    private static void WriteRoleGroups(TextWriter output,object value,Type group,Type source,Transform root,Type deferred)
    {
        var rows=RoleList(value,group);
        int count=rows==null?0:rows.Count;
        output.Write("G");
        Word(output,count);
        output.WriteLine();
        for (int i=0;i<count;++i) {
            object row=rows[i];
            Check(!ObjectReference(row,null) && row.GetType()==group,"shape");
            string key=(string)Field(group,"key").GetValue(row);
            Check(key!=null && key.Length<=2048,"shape");
            output.Write("K");
            Word(output,Convert.ToInt32(Field(group,"trigger").GetValue(row),CultureInfo.InvariantCulture));
            Word(output,key.Length);
            for (int j=0;j<key.Length;++j) Word(output,key[j]);
            output.WriteLine();
            WriteRoleSources(output,Field(group,"sources").GetValue(row),source,root,deferred);
        }
    }

    private static void WriteRoles(Component manager,TextWriter output,bool qualified)
    {
        Check(!ObjectReference(manager,null),"scope");
        Type t=manager.GetType();
        Check(t.FullName=="AudioManagerComponent" && t.Assembly.GetName().Name=="Assembly-CSharp","scope");
        const BindingFlags Nested=BindingFlags.Public|BindingFlags.NonPublic;
        Type group=t.GetNestedType("SoundGroup",Nested);
        Check(group!=null && group.DeclaringType==t,"scope");
        Type beside=t.GetNestedType("Source",Nested),under=group.GetNestedType("Source",Nested);
        Check((beside==null)!=(under==null),"scope");
        Type source=beside??under;
        Check(source.Assembly==t.Assembly && source.DeclaringType==(beside==null?group:t),"scope");
        Transform root=null;
        Type deferred=null;
        if (qualified) {
            deferred=t.Assembly.GetType("DeferredAudioSource",true);
            Check(deferred.Assembly==t.Assembly && typeof(Component).IsAssignableFrom(deferred),"scope");
            root=manager.transform.root;
            Check(root!=null,"owner_route");
            output.WriteLine("cuphead-noise-source-roles-v3");
            output.Write("M");
            WriteOwnerRoute(output,manager.transform,root);
            output.WriteLine();
        } else {
            output.WriteLine("cuphead-noise-source-roles-v1");
        }
        WriteRoleSources(output,Field(t,"bgmSources").GetValue(manager),source,root,deferred);
        WriteRoleSources(output,Field(t,"bgmAlternates").GetValue(manager),source,root,deferred);
        WriteRoleGroups(output,Field(t,"sounds").GetValue(manager),group,source,root,deferred);
        WriteRoleGroups(output,Field(t,"bgmPlaylist").GetValue(manager),group,source,root,deferred);
        output.WriteLine("end");
    }

    public static void CaptureManager(Component manager)
    {
        Capture("roles.private.txt",writer=>WriteRoles(manager,writer,false));
        Capture("qualified-roles.private.txt",writer=>WriteRoles(manager,writer,true));
        Capture("manager.private.txt",writer=>WriteManager(manager,writer));
    }

    // Only observe the actual event invocation lists after the original
    // AddEvents returns. Never invoke delegates or touch scene statics when
    // neither original branch ran.
    private static readonly string[,] EventSlots = {
        {"OnPlayBGMEvent","StartBGM"}, {"OnPlayBGMPlaylistEvent","StartBGMPlaylist"},
        {"OnSnapshotEvent","SnapshotTransition"}, {"OnCheckEvent","OnIsPlaying"},
        {"OnPlayEvent","OnPlay"}, {"OnPlayLoopEvent","OnPlayLoop"}, {"OnStopEvent","OnStop"},
        {"OnPauseEvent","OnPause"}, {"OnUnpauseEvent","OnUnpause"}, {"OnFollowObject","OnFollowOject"},
        {"OnPanEvent","OnPan"}, {"OnStopAllEvent","OnStopAll"}, {"OnStopBGMEvent","OnStopBGM"},
        {"OnPauseAllSFXEvent","OnPauseAllSFX"}, {"OnUnpauseAllSFXEvent","OnUnpauseAllSFX"},
        {"OnBGMSlowdown","OnBGMSlowdown"}, {"OnSFXSlowDown","OnSFXSlowDown"},
        {"OnSFXFadeVolume","OnSFXVolume"}, {"OnSFXFadeVolumeLinear","OnSFXVolumeLinear"},
        {"OnBGMPitchWarble","OnBGMWarblePitch"}, {"OnAttenuation","OnAttenuation"},
        {"OnPlayManualBGM","PlayManualBGMTrack"}, {"OnStopManualBGMTrackEvent","StopManualBGMTrack"},
        {"OnBGMFadeVolume","OnBGMVolumeFade"}, {"OnStartBGMAlternate","StartBGMAlternate"},
    };
    private const BindingFlags OwnStatic=BindingFlags.Static | BindingFlags.Public |
                                         BindingFlags.NonPublic | BindingFlags.DeclaredOnly;

    private static FieldInfo EventField(Type owner,string name)
    {
        FieldInfo field=owner.GetField(name,OwnStatic);
        Check(field!=null && field.DeclaringType==owner && field.IsStatic,"events_field");
        return field;
    }

    private static void WriteEventSlot(TextWriter output, int index, object manager, Type owner, string name,
                                       string[] handlers, bool list)
    {
        FieldInfo field=EventField(owner,name);
        object value=field.GetValue(null);
        Check(!ObjectReference(value,null) && value.GetType()==field.FieldType,"events_slot_type");
        var records=new List<Delegate>();
        if (list) {
            Type type=field.FieldType;
            var generic=type.IsGenericType?type.GetGenericTypeDefinition():null;
            Check(generic!=null && generic.FullName=="GCFreeUtils.GCFreePredicateList`1" &&
                  generic.Assembly==owner.Assembly && type.GetGenericArguments()[0]==typeof(string),
                  "events_list_type");
            var expected=typeof(Predicate<string>[]);
            FieldInfo backing=Field(type,"actionList");
            FieldInfo count=Field(type,"<Count>k__BackingField");
            FieldInfo resize=Field(type,"autoResizeable");
            Check(backing.FieldType==expected && count.FieldType==typeof(int) &&
                  resize.FieldType==typeof(bool) && (bool)resize.GetValue(value),"events_list_type");
            var measured=backing.GetValue(value) as Predicate<string>[];
            int size=(int)count.GetValue(value);
            Check(measured!=null && measured.GetType()==expected && size>=0 && size<=128 &&
                  size<=measured.Length && measured.Length>=10 && measured.Length<=160,"events_list_bounds");
            int capacity=measured.Length;
            while (capacity>10 && capacity%2==0) capacity/=2;
            Check(capacity==10,"events_list_bounds");
            for (int i=0;i<size;++i) {
                var entry=measured[i];
                Check(entry!=null && entry.GetInvocationList().Length==1,"events_list_entry");
                records.Add(entry);
            }
            for (int i=size;i<measured.Length;++i)
                Check(measured[i]==null,"events_list_tail");
        } else {
            var combined=value as Delegate;
            Check(combined!=null,"events_delegate");
            records.AddRange(combined.GetInvocationList());
        }
        int prior=records.Count-handlers.Length;
        Check(prior>=0 && records.Count<=128,"events_delegate_bounds");
        for (int i=0;i<prior;++i)
            Check(!ObjectReference(records[i].Target,manager),"events_duplicate_manager");
        var host=manager.GetType();
        for (int i=0;i<handlers.Length;++i) {
            Delegate actual=records[prior+i];
            MethodInfo method=host.GetMethod(handlers[i],Own);
            Check(method!=null && !method.IsStatic && actual.Method.Equals(method) &&
                  ObjectReference(actual.Target,manager),"events_tail");
        }
        output.Write("E");
        Word(output,index); Word(output,prior); Word(output,handlers.Length);
        output.WriteLine();
    }

    private static void WriteEvents(Component manager,TextWriter output)
    {
        Type type=manager.GetType();
        Check(type.FullName=="AudioManagerComponent" && type.Assembly.GetName().Name=="Assembly-CSharp",
              "events_manager");
        var audio=type.Assembly.GetType("AudioManager",false);
        Check(audio!=null && EventSlots.GetLength(0)==25,"events_owner");
        bool music=(bool)Field(type,"autoplayBGM").GetValue(manager);
        bool playlist=(bool)Field(type,"autoplayBGMPlaylist").GetValue(manager);
        output.Write("cuphead-boot-audio-add-events-v1");
        Word(output,music?1:0); Word(output,playlist?1:0); output.WriteLine();
        for (int i=0;i<25;++i)
            WriteEventSlot(output,i,manager,audio,EventSlots[i,0],new string[]{EventSlots[i,1]},i==3);
        if (music || playlist) {
            var scene=type.Assembly.GetType("SceneLoader",false);
            Check(scene!=null,"events_scene_owner");
            var handlers=new List<string>();
            if (music) handlers.Add("StartBGM");
            if (playlist) handlers.Add("StartBGMPlaylist");
            WriteEventSlot(output,25,manager,scene,"OnLoaderCompleteEvent",handlers.ToArray(),false);
        }
        output.WriteLine("end");
    }

    public static void CaptureEvents(Component manager)
    {
        Capture("events.private.txt",writer=>WriteEvents(manager,writer));
    }

    private static void StartupMilestone(string name)
    {
        // Original short-circuit conditions may be evaluated every frame.
        // Emit at most one bounded empty marker per actually observed outcome.
        try {
            string dir=Environment.GetEnvironmentVariable("CUPHEAD_AUDIO_PROBE_PRIVATE");
            if (String.IsNullOrEmpty(dir) || !Path.IsPathRooted(dir) || !Directory.Exists(dir)) return;
            string path=Path.Combine(dir,"startup-"+name+".private.mark");
            if (!File.Exists(path)) Mark(path);
        } catch(Exception) {}
    }

    public static void CaptureOnlineAssigned() { StartupMilestone("online-assigned"); }
    public static void CaptureOnlineGameObject() { StartupMilestone("online-owner"); }
    public static void CaptureOnlineComponent() { StartupMilestone("online-component"); }
    public static void CaptureOnlineParent() { StartupMilestone("online-parent"); }
    public static void CaptureOnlineSteamReady(bool value)
    { StartupMilestone(value?"online-steam-ready":"online-steam-not-ready"); }
    public static void CaptureOnlineStats(bool value)
    { StartupMilestone(value?"online-stats-accepted":"online-stats-refused"); }
    public static void CaptureSteamConstructed() { StartupMilestone("steam-constructed"); }
    public static void CaptureSteamAwake() { StartupMilestone("steam-awake-entered"); }
    public static void CaptureSteamOnEnable() { StartupMilestone("steam-enable-entered"); }
    public static void CaptureSteamPacksize(bool value)
    { StartupMilestone(value?"steam-packsize-match":"steam-packsize-mismatch"); }
    public static void CaptureSteamDllCheck(bool value)
    { StartupMilestone(value?"steam-dllcheck-match":"steam-dllcheck-mismatch"); }
    public static void CaptureSteamRestart(bool value)
    { StartupMilestone(value?"steam-restart-requested":"steam-restart-not-requested"); }
    public static void CaptureSteamRestartQuit() { StartupMilestone("steam-restart-quit"); }
    public static void CaptureSteamErrorQuit() { StartupMilestone("steam-error-quit"); }
    public static void CaptureSteamInit(bool value)
    { StartupMilestone(value?"steam-init-true":"steam-init-false"); }

    // The original IL has adjacent Load and Instantiate calls (sites 1 and 2).
    // This observes just two entry points in that synchronous window. It is not
    // a receipt for every component or for the interleaving of OnEnable.
    [ThreadStatic] private static int bootPrefabAwakeWindow;
    [ThreadStatic] private static int bootPrefabAwakeOrder;
    [ThreadStatic] private static Component[] coreAwakeReceivers;
    [ThreadStatic] private static int coreAwakeOrder,coreAwakeMask;
    [ThreadStatic] private static bool coreAwakeFault;

    private static void ObserveCoreAwake(Component receiver,int role)
    {
        if (bootPrefabAwakeWindow!=1 || coreAwakeFault) return;
        try {
            if (coreAwakeReceivers==null) coreAwakeReceivers=new Component[5];
            int bit=1<<(role-1);
            Check(role>=1 && role<=5 && (coreAwakeMask&bit)==0 && !ObjectReference(receiver,null));
            coreAwakeReceivers[role-1]=receiver;
            coreAwakeMask|=bit;
            coreAwakeOrder=10*coreAwakeOrder+role;
        } catch(Exception) { coreAwakeFault=true; }
    }

    public static void CaptureCoreLoaderAwake(Component receiver)
    {
        if (bootPrefabAwakeWindow!=1) return;
        try {
            string type=receiver.GetType().FullName;
            if (type=="SpriteAtlasLoader") ObserveCoreAwake(receiver,3);
            else if (type=="MusicLoader") ObserveCoreAwake(receiver,4);
            else if (type=="TextureLoader") ObserveCoreAwake(receiver,5);
        } catch(Exception) { coreAwakeFault=true; }
    }

    // Called on a duplicate of the actual result that the original Init
    // consumes. Match the borrowed observers to this exact clone hierarchy.
    // This is intentionally a five-entry Awake slice, not an activation plan.
    public static void CaptureCoreClone(UnityEngine.Object result)
    {
        if (bootPrefabAwakeWindow!=1) return;
        Capture("boot-core-awake-slice.private.txt",writer=> {
            Check(!coreAwakeFault && coreAwakeMask==31 && coreAwakeReceivers!=null,"incomplete");
            Check(ObjectReference(result,coreAwakeReceivers[0]),"clone");
            var owner=coreAwakeReceivers[0].transform;
            var loader=coreAwakeReceivers[2].gameObject;
            for (int n=1;n<5;++n) {
                Component component=coreAwakeReceivers[n];
                Check(component.GetType().Assembly==coreAwakeReceivers[0].GetType().Assembly &&
                      component.transform.IsChildOf(owner),"hierarchy");
                if (n>=2) Check(component.gameObject==loader,"hierarchy");
            }
            writer.Write("cuphead-boot-core-awake-slice-v1");
            Word(writer,coreAwakeOrder);
            writer.WriteLine("\nend");
        });
    }

    private static void CaptureBootPrefabAwake(int role)
    {
        if (bootPrefabAwakeWindow!=1) return;
        int previous=bootPrefabAwakeOrder;
        if (previous==0) bootPrefabAwakeOrder=role;
        else if (previous==3-role) bootPrefabAwakeOrder=10*previous+role;
        else bootPrefabAwakeOrder=-1;
    }

    public static void CaptureBootCupheadAwake(Component unused)
    {
        CaptureBootPrefabAwake(1);
        ObserveCoreAwake(unused,1);
    }

    public static void CaptureBootRendererAwake(Component unused)
    {
        CaptureBootPrefabAwake(2);
        ObserveCoreAwake(unused,2);
    }

    private static void ObserveBootPrefabWindow(int site)
    {
        if (site==1) {
            if (bootPrefabAwakeWindow!=0) return;
            bootPrefabAwakeWindow=1;
            bootPrefabAwakeOrder=0;
            coreAwakeReceivers=null;
            coreAwakeMask=coreAwakeOrder=0;
            coreAwakeFault=false;
        } else if (site==2 && bootPrefabAwakeWindow==1) {
            int order=bootPrefabAwakeOrder;
            // Close before publishing. No marker can be written if Instantiate
            // did not return or a nested Init invalidated the window.
            bootPrefabAwakeWindow=0;
            bootPrefabAwakeOrder=0;
            coreAwakeReceivers=null;
            string result=order==12?"cuphead_then_renderer":
                          order==21?"renderer_then_cuphead":"incomplete";
            Capture("boot-prefab-awake.private.txt",writer=>
                writer.WriteLine("cuphead-boot-prefab-awake-v1 "+result+"\nend"));
        }
    }

    public static void CaptureCupheadInit(bool light,int site)
    {
        if (site<0 || site>9) return;
        if (site==0 && bootPrefabAwakeWindow!=0) {
            bootPrefabAwakeWindow=-1;
            coreAwakeReceivers=null;
        }
        if (!light) ObserveBootPrefabWindow(site);
        StartupMilestone((light?"light-init-":"full-init-")+site.ToString(CultureInfo.InvariantCulture));
    }

    public static void CaptureStartupFonts() { StartupMilestone("fonts-returned"); }
    public static void CaptureStartupBundleCounter(int count)
    {
        StartupMilestone(count>0?"bundles-pending":"bundles-not-pending");
    }
    public static void CaptureStartupAtlas(bool loaded)
    {
        StartupMilestone(loaded?"atlas-ready":"atlas-pending");
    }
    public static void CaptureStartupMusic(bool loaded)
    {
        StartupMilestone(loaded?"music-ready":"music-pending");
    }
    public static void CaptureStartupTextures(bool loaded)
    {
        StartupMilestone(loaded?"textures-ready":"textures-pending");
    }
    public static void CaptureStartupBeforeInit() { StartupMilestone("before-init"); }
    public static void CaptureStartupInit() { StartupMilestone("init-returned"); }
    public static void CaptureStartupDlc() { StartupMilestone("dlc-refresh-returned"); }
    public static void CaptureStartupDlcPersistent() { StartupMilestone("dlc-persistent-returned"); }

    public static void CaptureBootStart()
    {
        Capture("title-boot-start.private.txt",writer=>writer.WriteLine("cuphead-title-boot-start-v1\nend"));
        ArmOpeningPreEffectCamera();
    }

    public static void CaptureTitleRequest(AsyncOperation operation)
    {
        Capture("title-request.private.txt",writer=> {
            writer.Write("cuphead-title-request-v1");
            Word(writer,ObjectReference(operation,null)?0:1);
            writer.WriteLine();
            writer.WriteLine("end");
        });
    }

    public static void CaptureTitleAwake()
    {
        Capture("title-awake.private.txt",writer=>writer.WriteLine("cuphead-title-awake-v1\nend"));
    }

    public static void CaptureTitleEntered()
    {
        Capture("title-enter.private.txt",writer=> {
            writer.WriteLine("cuphead-title-enter-v1");
            writer.WriteLine("end");
        });
    }

    public static void CaptureTitleAudioBranch(bool needsResource)
    {
        Capture("title-branch.private.txt",writer=> {
            writer.Write("cuphead-title-branch-v1");
            Word(writer,needsResource?1:0);
            writer.WriteLine();
            writer.WriteLine("end");
        });
    }

    private static void CaptureTitleObject(string site,UnityEngine.Object obj)
    {
        Capture("title-"+site+".private.txt",writer=> {
            int kind=0,id=0,owner=0,active=-1;
            if (!ObjectReference(obj,null)) {
                if (obj==null) kind=1;   // CLR reference exists but Unity compares it as null.
                else {
                    var t=obj.GetType();
                    var actor=obj as Component;
                    var go=obj as GameObject;
                    if (actor!=null) {
                        kind=(t.FullName=="StartScreenAudio" && t.Assembly.GetName().Name=="Assembly-CSharp")?2:4;
                        go=actor.gameObject;
                    } else kind=go!=null?3:5;
                    id=obj.GetInstanceID();
                    if (go!=null) {
                        owner=go.GetInstanceID();
                        active=go.activeInHierarchy?1:0;
                    }
                }
            }
            writer.Write("cuphead-title-object-v1");
            Word(writer,kind); Word(writer,id); Word(writer,owner); Word(writer,active);
            writer.WriteLine();
            writer.WriteLine("end");
        });
    }

    public static void CaptureTitleAudioLoad(UnityEngine.Object obj) { CaptureTitleObject("load",obj); }
    public static void CaptureTitleAudioClone(UnityEngine.Object obj) { CaptureTitleObject("clone",obj); }
    public static void CaptureTitleAudioCast(UnityEngine.Object obj) { CaptureTitleObject("cast",obj); }

    private static int OpeningBlitCaptured,OpeningPlainBlitCaptured;

    private static void WriteOpeningSurface(TextWriter writer,RenderTexture surface)
    {
        writer.Write("R");
        Word(writer,surface.width);
        Word(writer,surface.height);
        Word(writer,(int)surface.format);
        Word(writer,surface.antiAliasing);
        Word(writer,surface.sRGB?1:0);
        Word(writer,surface.useMipMap?1:0);
        writer.WriteLine();
    }

    private static byte[] ReadOpeningRgba(RenderTexture surface)
    {
        int w=surface.width,h=surface.height;
        Check(w>0 && h>0 && w<=4096 && h<=4096 && (long)w*h<=4194304 &&
              surface.antiAliasing==1 && surface.IsCreated(),"opening_readback_surface");
        var saved=RenderTexture.active;
        Texture2D staging=null;
        try {
            staging=new Texture2D(w,h,TextureFormat.RGBA32,false,true);
            RenderTexture.active=surface;
            staging.ReadPixels(new Rect(0,0,w,h),0,0,false);
            var pixels=staging.GetRawTextureData();
            Check(pixels!=null && pixels.Length==w*h*4,"opening_readback_span");
            return pixels;
        } finally {
            RenderTexture.active=saved;
            if (staging!=null) UnityEngine.Object.Destroy(staging);
        }
    }

    private static void ExportOpeningRgba(TextWriter writer,string dir,string label,
                                           RenderTexture surface,byte[] bytes)
    {
        using(var raw=new FileStream(Path.Combine(dir,"opening-"+label+".private.rgba"),
                                     FileMode.CreateNew,FileAccess.Write,FileShare.None))
            raw.Write(bytes,0,bytes.Length);
        string digest;
        using(var sha=System.Security.Cryptography.SHA256.Create())
            digest=BitConverter.ToString(sha.ComputeHash(bytes)).Replace("-","").ToLowerInvariant();
        writer.Write(label);
        Word(writer,surface.width);
        Word(writer,surface.height);
        writer.Write(" ");
        writer.WriteLine(digest);
    }

    private static void CaptureOpeningReadback(RenderTexture source,RenderTexture destination)
    {
        Capture("opening-rgba.private.txt",writer=>{
            Check(source!=null && destination!=null && !ReferenceEquals(source,destination) &&
                  UnityEngine.SceneManagement.SceneManager.GetActiveScene().buildIndex==0 &&
                  SystemInfo.graphicsDeviceType==UnityEngine.Rendering.GraphicsDeviceType.Direct3D11,
                  "opening_readback_scope");
            string dir=Environment.GetEnvironmentVariable("CUPHEAD_AUDIO_PROBE_PRIVATE");
            var input=ReadOpeningRgba(source);
            var output=ReadOpeningRgba(destination);
            writer.WriteLine("cuphead-opening-rgba-v1");
            ExportOpeningRgba(writer,dir,"source",source,input);
            ExportOpeningRgba(writer,dir,"destination",destination,output);
            writer.WriteLine("end");
        });
    }

    private static WeakReference[] OpeningTextureOrder;

    private static void CaptureOpeningMaterial(Material material,int pass)
    {
        Capture("opening-material-values.private.txt",writer=>{
            Check(material!=null && pass>=0 && pass<3 &&
                  UnityEngine.SceneManagement.SceneManager.GetActiveScene().buildIndex==0 &&
                  SystemInfo.graphicsDeviceType==UnityEngine.Rendering.GraphicsDeviceType.Direct3D11,
                  "opening_material_scope");
            string dir=Environment.GetEnvironmentVariable("CUPHEAD_AUDIO_PROBE_PRIVATE");
            string file=Path.Combine(dir,"opening-keys.private.txt");
            Check(new FileInfo(file).Length<=512,"opening_material_keys");
            string[] keys=File.ReadAllLines(file);
            Check(keys.Length==7,"opening_material_keys");
            writer.Write("cuphead-opening-material-values-v1");
            Word(writer,pass);
            writer.WriteLine();
            for(int i=0;i<keys.Length;i++) {
                string key=keys[i];
                Check(key.Length>0 && key.Length<=64,"opening_material_property");
                if (i==1) {
                    writer.Write("F");
                    Word(writer,FloatWord(material.GetFloat(key)));
                } else if (i==2) {
                    var match=material.GetTexture(key);
                    int index=-1;
                    WeakReference[] ordered=OpeningTextureOrder;
                    if (ordered!=null && match!=null) {
                        for(int j=0;j<ordered.Length;j++) {
                            var candidate=ordered[j].Target as Texture2D;
                            if (candidate==null || candidate!=match) continue;
                            Check(index<0,"opening_material_texture_identity");
                            index=j;
                        }
                    }
                    writer.Write("T");
                    Word(writer,index);
                } else {
                    Vector4 value=material.GetVector(key);
                    writer.Write("V");
                    Word(writer,FloatWord(value.x));
                    Word(writer,FloatWord(value.y));
                    Word(writer,FloatWord(value.z));
                    Word(writer,FloatWord(value.w));
                }
                writer.WriteLine();
            }
            writer.WriteLine("end");
        });
    }

    private static void MarkOpeningD3DResource(RenderTexture surface,int role,bool plain=false)
    {
        Check(role>=0 && role<4 && surface.antiAliasing==1 &&
              (SystemInfo.copyTextureSupport & UnityEngine.Rendering.CopyTextureSupport.Basic)!=0,
              "opening_copy_marker_scope");
        int[] widths=plain?new[]{83,89,97,101}:new[]{61,67,71,73};
        var readWrite=surface.sRGB?RenderTextureReadWrite.sRGB:RenderTextureReadWrite.Linear;
        RenderTexture marker=null;
        try {
            marker=new RenderTexture(widths[role],17,0,surface.format,readWrite);
            marker.antiAliasing=1;
            marker.useMipMap=false;
            Check(marker.Create() && marker.format==surface.format && marker.sRGB==surface.sRGB,
                  "opening_copy_marker_create");
            // Use the engine's render queue, not raw COM access. Only read a
            // single pixel from the stock resource into a disposable target.
            Graphics.CopyTexture(surface,0,0,0,0,1,1,marker,0,0,role+1,2);
            Check(marker.GetNativeTexturePtr()!=IntPtr.Zero,"opening_copy_marker_sync");
        } finally {
            if (marker!=null) UnityEngine.Object.Destroy(marker);
        }
    }

    // GetNativeTexturePtr can synchronize with the render thread. Use it only
    // during the opt-in trace trial, never in the regular Windows reference.
    private static void CaptureOpeningSurfaceIds(string point,Texture source,RenderTexture destination,int pass,bool plain=false)
    {
        Capture((plain?"opening-plain-surfaces-":"opening-surfaces-")+point+".private.txt",writer=>{
            var input=source as RenderTexture;
            Check(input!=null && destination!=null && input!=destination &&
                  input.IsCreated() && destination.IsCreated() && (plain ? pass==-1 : pass>=0 && pass<3) &&
                  UnityEngine.SceneManagement.SceneManager.GetActiveScene().buildIndex==0 &&
                  SystemInfo.graphicsDeviceType==UnityEngine.Rendering.GraphicsDeviceType.Direct3D11,
                  "opening_surfaces_scope");
            int frame=Time.frameCount;
            IntPtr srcPointer=input.GetNativeTexturePtr(),dstPointer=destination.GetNativeTexturePtr();
            ulong src=unchecked((ulong)srcPointer.ToInt64());
            ulong dst=unchecked((ulong)dstPointer.ToInt64());
            if (IntPtr.Size==4) { src&=UInt32.MaxValue; dst&=UInt32.MaxValue; }
            Check(src!=0 && dst!=0 && src!=dst && frame>=0 && Time.frameCount==frame,
                  "opening_surfaces_identity");
            int role=point=="before"?0:2;
            MarkOpeningD3DResource(input,role,plain);
            MarkOpeningD3DResource(destination,role+1,plain);
            Check(Time.frameCount==frame,"opening_d3d_marker_frame");
            writer.Write(plain?"cuphead-opening-plain-surface-ids-v1":"cuphead-opening-surface-ids-v1");
            Word(writer,frame);
            if (!plain) Word(writer,pass);
            writer.Write(" "+src.ToString("x16",CultureInfo.InvariantCulture));
            writer.WriteLine(" "+dst.ToString("x16",CultureInfo.InvariantCulture));
            writer.WriteLine("end");
        });
    }

    // In the trace trial, capture the old target outside the two draw markers.
    // Any color blending or write mask can depend on its original contents.
    private static void CaptureOpeningPrior(Texture source,RenderTexture destination,int pass)
    {
        Capture("opening-prior.private.txt",writer=>{
            var input=source as RenderTexture;
            Check(input!=null && destination!=null && input!=destination &&
                  input.IsCreated() && destination.IsCreated() && pass>=0 && pass<3 &&
                  UnityEngine.SceneManagement.SceneManager.GetActiveScene().buildIndex==0 &&
                  SystemInfo.graphicsDeviceType==UnityEngine.Rendering.GraphicsDeviceType.Direct3D11,
                  "opening_prior_scope");
            int frame=Time.frameCount;
            IntPtr srcPointer=input.GetNativeTexturePtr(),dstPointer=destination.GetNativeTexturePtr();
            ulong src=unchecked((ulong)srcPointer.ToInt64());
            ulong dst=unchecked((ulong)dstPointer.ToInt64());
            if (IntPtr.Size==4) { src&=UInt32.MaxValue; dst&=UInt32.MaxValue; }
            Check(src!=0 && dst!=0 && src!=dst && frame>=0,"opening_prior_identity");
            var pixels=ReadOpeningRgba(destination);
            Check(Time.frameCount==frame && input.GetNativeTexturePtr()==srcPointer &&
                  destination.GetNativeTexturePtr()==dstPointer,"opening_prior_stability");
            writer.Write("cuphead-opening-surface-ids-v1");
            Word(writer,frame);
            Word(writer,pass);
            writer.Write(" "+src.ToString("x16",CultureInfo.InvariantCulture));
            writer.WriteLine(" "+dst.ToString("x16",CultureInfo.InvariantCulture));
            string dir=Environment.GetEnvironmentVariable("CUPHEAD_AUDIO_PROBE_PRIVATE");
            ExportOpeningRgba(writer,dir,"prior",destination,pixels);
            writer.WriteLine("end");
        });
    }

    // Read a few real destination strips through a disposable GPU texture.
    // The traced source/destination boxes calibrate ReadPixels row order
    // without fitting the shader output or touching the stock render target.
    private static void CaptureOpeningOrientation(RenderTexture destination,int pass)
    {
        Capture("opening-orientation.private.txt",writer=>{
            Check(destination!=null && destination.IsCreated() && destination.antiAliasing==1 &&
                  destination.width>=64 && destination.height>=32 && pass>=0 && pass<3 &&
                  UnityEngine.SceneManagement.SceneManager.GetActiveScene().buildIndex==0 &&
                  SystemInfo.graphicsDeviceType==UnityEngine.Rendering.GraphicsDeviceType.Direct3D11 &&
                  (SystemInfo.copyTextureSupport & UnityEngine.Rendering.CopyTextureSupport.Basic)!=0,
                  "opening_orientation_scope");
            int frame=Time.frameCount;
            var readWrite=destination.sRGB?RenderTextureReadWrite.sRGB:RenderTextureReadWrite.Linear;
            RenderTexture marker=null;
            try {
                marker=new RenderTexture(79,19,0,destination.format,readWrite);
                marker.antiAliasing=1;
                marker.useMipMap=false;
                Check(marker.Create() && marker.format==destination.format && marker.sRGB==destination.sRGB,
                      "opening_orientation_create");
                for (int i=0;i<3;++i)
                    Graphics.CopyTexture(destination,0,0,3+7*i,destination.height*(i+1)/7,13,1,
                                         marker,0,0,5+17*i,2+4*i);
                var pixels=ReadOpeningRgba(marker);
                Check(Time.frameCount==frame,"opening_orientation_frame");
                writer.Write("cuphead-opening-orientation-v1");
                Word(writer,frame);
                Word(writer,pass);
                writer.WriteLine();
                string dir=Environment.GetEnvironmentVariable("CUPHEAD_AUDIO_PROBE_PRIVATE");
                ExportOpeningRgba(writer,dir,"orientation",marker,pixels);
                writer.WriteLine("end");
            } finally {
                if (marker!=null) UnityEngine.Object.Destroy(marker);
            }
        });
    }

    private static int OpeningCameraFloatWord(float value)
    {
        Check(!Single.IsInfinity(value) && !Single.IsNaN(value) && BitConverter.IsLittleEndian,
              "opening_camera_nonfinite");
        return BitConverter.ToInt32(BitConverter.GetBytes(value),0);
    }

    private static void OpeningCameraMatrixWords(TextWriter writer,string tag,Matrix4x4 matrix)
    {
        writer.Write(tag);
        // Row-major wire order, independent of Unity's linear indexer/storage.
        for (int row=0;row<4;++row)
            for (int column=0;column<4;++column)
                Word(writer,OpeningCameraFloatWord(matrix[row,column]));
        writer.WriteLine();
    }

    private static void OpeningCameraRenderHazards(TextWriter writer,Camera camera,
        UnityEngine.SceneManagement.Scene scene)
    {
        int gui=0,flare=0,otherSceneRenderers=0,otherSceneCanvases=0;
        var components=camera.GetComponents<Behaviour>();
        Check(components.Length<=256,"opening_camera_layer_bound");
        foreach (var behaviour in components) {
            if (behaviour==null || !behaviour.isActiveAndEnabled) continue;
            if (behaviour.GetType().FullName=="UnityEngine.GUILayer") ++gui;
            if (behaviour.GetType().FullName=="UnityEngine.FlareLayer") ++flare;
        }
        var renders=Resources.FindObjectsOfTypeAll<Renderer>();
        var behaviours=Resources.FindObjectsOfTypeAll<Behaviour>();
        Check(renders.Length<=16384 && behaviours.Length<=16384,"opening_camera_external_bound");
        foreach (var renderer in renders) {
            if (renderer==null || !renderer.enabled || !renderer.gameObject.activeInHierarchy) continue;
            var ownerScene=renderer.gameObject.scene;
            // A loaded asset is not a scene object. Include persistent and
            // additive scene objects rather than assuming scene 0 owns them.
            if (ownerScene.IsValid() && ownerScene!=scene) ++otherSceneRenderers;
        }
        foreach (var behaviour in behaviours) {
            if (behaviour==null || !behaviour.isActiveAndEnabled ||
                behaviour.GetType().FullName!="UnityEngine.Canvas") continue;
            var ownerScene=behaviour.gameObject.scene;
            if (ownerScene.IsValid() && ownerScene!=scene) ++otherSceneCanvases;
        }
        int buffers=camera.commandBufferCount;
        Check(buffers>=0 && buffers<=4096,"opening_camera_commands_bound");
        writer.Write("hazards");
        Word(writer,gui);Word(writer,flare);Word(writer,buffers);
        Word(writer,otherSceneRenderers);Word(writer,otherSceneCanvases);
        writer.WriteLine();
    }

    private sealed class OpeningPreEffectWindow
    {
        public UnityEngine.SceneManagement.Scene Scene;
        public Camera Camera;
        public int Frame=-1;
        public string Before,After;
    }
    private static OpeningPreEffectWindow OpeningPreEffect;
    private static bool OpeningPreEffectAttempted;

    private static void StopOpeningPreEffectCamera()
    {
        Camera.onPreCull-=OpeningPreEffectPreCull;
        Camera.onPostRender-=OpeningPreEffectPostRender;
        OpeningPreEffect=null;
    }

    private static void ArmOpeningPreEffectCamera()
    {
        try {
            if (OpeningPreEffectAttempted ||
                Environment.GetEnvironmentVariable("CUPHEAD_OPENING_PRE_EFFECT_PROBE")!="1" ||
                Environment.GetEnvironmentVariable("CUPHEAD_OPENING_EFFECT_ORDER_PROBE")!="1" ||
                SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Direct3D11 ||
                OpeningEffectEntries!=0) return;
            OpeningPreEffectAttempted=true;
            var scene=UnityEngine.SceneManagement.SceneManager.GetActiveScene();
            if (!scene.IsValid() || !scene.isLoaded || scene.buildIndex!=0) return;
            Camera camera=null;
            var roots=scene.GetRootGameObjects();
            if (roots.Length>1024) return;
            foreach (var root in roots) {
                var cameras=root.GetComponentsInChildren<Camera>(true);
                foreach (var candidate in cameras) {
                    if (candidate==null || candidate.gameObject.scene!=scene || camera!=null) return;
                    camera=candidate;
                }
            }
            if (camera==null || !camera.isActiveAndEnabled || camera.targetTexture!=null) return;
            OpeningPreEffect=new OpeningPreEffectWindow { Scene=scene, Camera=camera };
            Camera.onPreCull+=OpeningPreEffectPreCull;
            Camera.onPostRender+=OpeningPreEffectPostRender;
        } catch (Exception) {
            StopOpeningPreEffectCamera();
        }
    }

    private static string OpeningPreEffectCameraWords(OpeningPreEffectWindow w,Camera camera)
    {
        Check(camera!=null && camera==w.Camera && camera.gameObject.scene==w.Scene &&
              camera.isActiveAndEnabled && camera.targetTexture==null &&
              UnityEngine.SceneManagement.SceneManager.GetActiveScene()==w.Scene,
              "opening_pre_effect_camera_changed");
        int renderers=0,canvases=0;
        var r=Resources.FindObjectsOfTypeAll<Renderer>();
        var b=Resources.FindObjectsOfTypeAll<Behaviour>();
        Check(r.Length<=16384 && b.Length<=16384,"opening_pre_effect_census_bound");
        foreach (var renderer in r)
            if (renderer!=null && renderer.enabled && renderer.gameObject.activeInHierarchy &&
                renderer.gameObject.scene.IsValid()) ++renderers;
        foreach (var behaviour in b)
            if (behaviour!=null && behaviour.isActiveAndEnabled && behaviour.gameObject.scene.IsValid() &&
                behaviour.GetType().FullName=="UnityEngine.Canvas") ++canvases;
        using (var writer=new StringWriter(CultureInfo.InvariantCulture)) {
            var rect=camera.rect;
            var pix=camera.pixelRect;
            var clear=camera.backgroundColor;
            writer.Write("camera");
            Word(writer,(int)camera.clearFlags);Word(writer,camera.targetDisplay);
            Word(writer,camera.cullingMask);Word(writer,camera.orthographic?1:0);
            foreach (float f in new[]{rect.x,rect.y,rect.width,rect.height,pix.x,pix.y,pix.width,pix.height,
                                     clear.r,clear.g,clear.b,clear.a})
                Word(writer,OpeningCameraFloatWord(f));
            writer.WriteLine();
            writer.Write("active");Word(writer,renderers);Word(writer,canvases);writer.WriteLine();
            OpeningCameraRenderHazards(writer,camera,w.Scene);
            OpeningCameraMatrixWords(writer,"view",camera.worldToCameraMatrix);
            OpeningCameraMatrixWords(writer,"projection",camera.projectionMatrix);
            return writer.ToString();
        }
    }

    private static void OpeningPreEffectPreCull(Camera camera)
    {
        var w=OpeningPreEffect;
        if (w==null) return;
        try {
            int frame=Time.frameCount;
            if (w.Frame>=0) {
                StopOpeningPreEffectCamera();
                // Hold publication until the entire original frame has elapsed.
                // Another camera or an observed image effect in the same frame
                // makes this an ambiguous pre-effect window.
                if (frame<=w.Frame || w.Before==null || w.After==null || OpeningEffectEntries!=0) return;
                Capture("opening-pre-effect-camera.private.txt",writer=>{
                    writer.Write("cuphead-opening-pre-effect-camera-v1");
                    Word(writer,w.Frame);Word(writer,frame);writer.WriteLine();
                    writer.WriteLine("before");writer.Write(w.Before);
                    writer.WriteLine("after");writer.Write(w.After);
                    writer.WriteLine("end");
                });
                return;
            }
            Check(frame>=0 && OpeningEffectEntries==0,"opening_pre_effect_frame");
            w.Frame=frame;
            w.Before=OpeningPreEffectCameraWords(w,camera);
        } catch (Exception) { StopOpeningPreEffectCamera(); }
    }

    private static void OpeningPreEffectPostRender(Camera camera)
    {
        var w=OpeningPreEffect;
        if (w==null) return;
        try {
            Check(w.Frame==Time.frameCount && w.Before!=null && w.After==null &&
                  OpeningEffectEntries==0,"opening_pre_effect_post_render");
            w.After=OpeningPreEffectCameraWords(w,camera);
        } catch (Exception) { StopOpeningPreEffectCamera(); }
    }

    // A census at the original Blit call, not Unity's draw order. It does not
    // select a camera by name, infer visibility, or mutate any Unity object.
    private static void CaptureOpeningCameraCensus(Texture source,RenderTexture destination,int pass)
    {
        Capture("opening-camera-census.private.txt",writer=>{
            var scene=UnityEngine.SceneManagement.SceneManager.GetActiveScene();
            Check(scene.IsValid() && scene.isLoaded && scene.buildIndex==0 &&
                  SystemInfo.graphicsDeviceType==UnityEngine.Rendering.GraphicsDeviceType.Direct3D11 &&
                  source!=null && pass>=0 && pass<3,"opening_camera_scope");
            int frame=Time.frameCount,objects=0,sprites=0,enabled=0,otherRenderers=0,canvases=0;
            var roots=scene.GetRootGameObjects();
            Check(roots.Length<=1024 && frame>=0,"opening_camera_census_bound");
            foreach (var root in roots) {
                Check(root!=null && root.scene==scene,"opening_camera_scene_changed");
                var components=root.GetComponentsInChildren<Component>(true);
                Check(components.Length<=4096 && objects<=4096-components.Length,"opening_camera_census_bound");
                objects+=components.Length;
                foreach(var c in components) {
                    if (c==null || c.gameObject.scene!=scene) continue;
                    var sprite=c as SpriteRenderer;
                    if (sprite!=null) {
                        ++sprites;
                        if (sprite.enabled && sprite.gameObject.activeInHierarchy && sprite.sprite!=null) ++enabled;
                    } else if (c is Renderer) {
                        ++otherRenderers;
                    } else if (c.GetType().FullName=="UnityEngine.Canvas") {
                        ++canvases;
                    }
                }
            }
            var current=Camera.current;
            writer.Write("cuphead-opening-camera-census-v3");
            Word(writer,frame);Word(writer,pass);Word(writer,roots.Length);
            Word(writer,sprites);Word(writer,enabled);Word(writer,otherRenderers);Word(writer,canvases);
            writer.WriteLine();
            if (current==null) {
                writer.WriteLine("camera 0");
            } else {
                var rect=current.rect;
                var bg=current.backgroundColor;
                var t=current.targetTexture;
                int target=t==null?0:t==source?1:t==destination?2:3;
                writer.Write("camera 1");
                Word(writer,current.gameObject.scene==scene?1:0);
                Word(writer,current.enabled?1:0);Word(writer,current.orthographic?1:0);
                Word(writer,(int)current.clearFlags);Word(writer,current.targetDisplay);Word(writer,target);
                Word(writer,OpeningCameraFloatWord(rect.x));Word(writer,OpeningCameraFloatWord(rect.y));
                Word(writer,OpeningCameraFloatWord(rect.width));Word(writer,OpeningCameraFloatWord(rect.height));
                Word(writer,OpeningCameraFloatWord(bg.r));Word(writer,OpeningCameraFloatWord(bg.g));
                Word(writer,OpeningCameraFloatWord(bg.b));Word(writer,OpeningCameraFloatWord(bg.a));
                writer.WriteLine();
                // Report the live Unity camera properties, not inferred D3D
                // constant registers or a claim that these caused the draw.
                var pixel=current.pixelRect;
                writer.Write("pixels");
                Word(writer,OpeningCameraFloatWord(pixel.x));Word(writer,OpeningCameraFloatWord(pixel.y));
                Word(writer,OpeningCameraFloatWord(pixel.width));Word(writer,OpeningCameraFloatWord(pixel.height));
                Word(writer,current.cullingMask);
                writer.WriteLine();
                OpeningCameraMatrixWords(writer,"view",current.worldToCameraMatrix);
                OpeningCameraMatrixWords(writer,"projection",current.projectionMatrix);
                OpeningCameraRenderHazards(writer,current,scene);
            }
            Check(Time.frameCount==frame && UnityEngine.SceneManagement.SceneManager.GetActiveScene()==scene &&
                  Camera.current==current,"opening_camera_frame_changed");
            writer.WriteLine("end");
        });
    }

    private static void CaptureOpeningPlainPixels(string phase,Texture source,RenderTexture destination)
    {
        Capture("opening-plain-pixels-"+phase+".private.txt",writer=>{
            var input=source as RenderTexture;
            Check(input!=null && destination!=null && input!=destination &&
                  input.IsCreated() && destination.IsCreated() &&
                  input.width==destination.width && input.height==destination.height &&
                  input.width>=64 && input.height>=32 && !input.sRGB && !destination.sRGB &&
                  input.antiAliasing==1 && destination.antiAliasing==1 &&
                  !input.useMipMap && !destination.useMipMap &&
                  UnityEngine.SceneManagement.SceneManager.GetActiveScene().buildIndex==0 &&
                  SystemInfo.graphicsDeviceType==UnityEngine.Rendering.GraphicsDeviceType.Direct3D11,
                  "opening_plain_pixels_scope");
            int frame=Time.frameCount;
            var src=input.GetNativeTexturePtr();
            var dst=destination.GetNativeTexturePtr();
            Check(src!=IntPtr.Zero && dst!=IntPtr.Zero && src!=dst && frame>=0,"opening_plain_pixels_ids");
            writer.Write("cuphead-opening-plain-pixels-v1");
            Word(writer,frame);
            ulong s=unchecked((ulong)src.ToInt64()),d=unchecked((ulong)dst.ToInt64());
            if (IntPtr.Size==4) { s&=UInt32.MaxValue; d&=UInt32.MaxValue; }
            writer.WriteLine(" "+s.ToString("x16",CultureInfo.InvariantCulture)+" "+
                             d.ToString("x16",CultureInfo.InvariantCulture));
            string dir=Environment.GetEnvironmentVariable("CUPHEAD_AUDIO_PROBE_PRIVATE");
            string prefix="plain-"+phase+"-";
            ExportOpeningRgba(writer,dir,prefix+"source",input,ReadOpeningRgba(input));
            if (phase=="after") {
                ExportOpeningRgba(writer,dir,prefix+"destination",destination,ReadOpeningRgba(destination));
                CaptureOpeningPlainStrips(writer,dir,input,prefix+"source-rows",103);
                CaptureOpeningPlainStrips(writer,dir,destination,prefix+"destination-rows",107);
            }
            Check(Time.frameCount==frame && input.GetNativeTexturePtr()==src &&
                  destination.GetNativeTexturePtr()==dst,"opening_plain_pixels_changed");
            writer.WriteLine("end");
        });
    }

    private static void CaptureOpeningPlainStrips(TextWriter writer,string dir,RenderTexture surface,
                                                  string label,int width)
    {
        Check((SystemInfo.copyTextureSupport & UnityEngine.Rendering.CopyTextureSupport.Basic)!=0,
              "opening_plain_rows_support");
        RenderTexture marker=null;
        try {
            marker=new RenderTexture(width,19,0,surface.format,RenderTextureReadWrite.Linear);
            marker.antiAliasing=1;
            marker.useMipMap=false;
            Check(marker.Create() && marker.format==surface.format && !marker.sRGB,"opening_plain_rows_create");
            for (int i=0;i<3;++i)
                Graphics.CopyTexture(surface,0,0,3+7*i,surface.height*(i+1)/7,13,1,
                                     marker,0,0,5+17*i,2+4*i);
            ExportOpeningRgba(writer,dir,label,marker,ReadOpeningRgba(marker));
        } finally {
            if (marker!=null) UnityEngine.Object.Destroy(marker);
        }
    }

    // Keep eight distinct scene-0 updates in memory before the first IO.
    // The sampled scaled word is the one actually returned to the coroutine.
    private const int OpeningEffectSampleLimit=32;
    private static int OpeningEffectEntries;

    // Only private identity links and RT properties, no pixels, names or
    // player information. Entry evidence is not proof that a pass returned or drew.
    public static void ObserveOpeningEffectEntry(Component effect,RenderTexture source,RenderTexture destination,int kind)
    {
        try {
            if (OpeningEffectEntries>=OpeningEffectSampleLimit ||
                Environment.GetEnvironmentVariable("CUPHEAD_OPENING_EFFECT_ORDER_PROBE")!="1") return;
            var scene=UnityEngine.SceneManagement.SceneManager.GetActiveScene();
            var camera=Camera.current;
            if (!scene.IsValid() || !scene.isLoaded || scene.buildIndex!=0 ||
                SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Direct3D11 ||
                effect==null || camera==null || effect.gameObject!=camera.gameObject ||
                camera.gameObject.scene!=scene || source==null) return;
            int frame=Time.frameCount;
            if (frame<0 || (kind!=1 && kind!=2)) return;
            if (OpeningPreEffect!=null &&
                (OpeningPreEffect.Frame<0 || OpeningPreEffect.Frame==frame)) StopOpeningPreEffectCamera();
            int ordinal=OpeningEffectEntries++;
            Capture("opening-effect-entry-"+ordinal.ToString("D2",CultureInfo.InvariantCulture)+".private.txt",writer=>{
                writer.Write("cuphead-opening-effect-entry-v2");
                Word(writer,ordinal);Word(writer,frame);Word(writer,scene.GetHashCode());
                Word(writer,camera.GetInstanceID());Word(writer,effect.GetInstanceID());Word(writer,kind);
                Word(writer,source.GetInstanceID());Word(writer,destination==null?0:destination.GetInstanceID());
                writer.WriteLine();
                writer.Write("rt");
                Word(writer,source.width);Word(writer,source.height);Word(writer,(int)source.format);
                Word(writer,(int)source.filterMode);Word(writer,(int)source.wrapModeU);Word(writer,(int)source.wrapModeV);
                Word(writer,source.sRGB?1:0);Word(writer,source.antiAliasing);Word(writer,source.useMipMap?1:0);
                Word(writer,source.dimension==UnityEngine.Rendering.TextureDimension.Tex2D?1:0);
                Word(writer,source.IsCreated()?1:0);
                writer.WriteLine();
                Check(FrameCameraUnchanged(frame,scene,camera),"opening_effect_entry_changed");
                writer.WriteLine("end");
            });
        } catch(Exception) {
            // Observing a callback must not prevent original OnRenderImage.
        }
    }
    private static int OpeningEffectStarts;
    public static void ObserveOpeningEffectStart(Component receiver)
    {
        try {
            if (OpeningEffectStarts>=8 || receiver==null ||
                Environment.GetEnvironmentVariable("CUPHEAD_OPENING_EFFECT_ORDER_PROBE")!="1" ||
                SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Direct3D11) return;
            var behaviour=receiver as Behaviour;
            if (behaviour==null || !behaviour.isActiveAndEnabled) return;
            var type=receiver.GetType().FullName;
            int kind=type=="ChromaticAberrationFilmGrain"?1:type=="BlurGamma"?2:0;
            if (kind==0) return;
            var scene=UnityEngine.SceneManagement.SceneManager.GetActiveScene();
            if (!scene.IsValid() || !scene.isLoaded || scene.buildIndex!=0 ||
                receiver.gameObject.scene!=scene) return;
            // Start is outside the camera rendering callback. Link the same
            // owner by its exact unique Camera, not Camera.current.
            var cameras=receiver.GetComponents<Camera>();
            if (cameras.Length!=1 || cameras[0]==null) return;
            int frame=Time.frameCount, ordinal=OpeningEffectStarts++;
            int renderEntries=OpeningEffectEntries;
            Capture("opening-effect-start-"+ordinal.ToString("D2",CultureInfo.InvariantCulture)+".private.txt",writer=>{
                writer.Write("cuphead-opening-effect-start-v1");
                Word(writer,ordinal);Word(writer,frame);Word(writer,scene.GetHashCode());
                Word(writer,cameras[0].GetInstanceID());Word(writer,receiver.GetInstanceID());
                Word(writer,kind);Word(writer,renderEntries);
                writer.WriteLine();
                Check(Time.frameCount==frame && UnityEngine.SceneManagement.SceneManager.GetActiveScene()==scene,
                      "opening_effect_start_changed");
                writer.WriteLine("end");
            });
        } catch(Exception) {
            // The inherited Start and original virtual dispatch still run.
        }
    }

    private static bool FrameCameraUnchanged(int frame,UnityEngine.SceneManagement.Scene scene,Camera camera)
    {
        return Time.frameCount==frame && Camera.current==camera &&
               UnityEngine.SceneManagement.SceneManager.GetActiveScene()==scene;
    }

    private const int OpeningTimeLimit=8;
    private static readonly int[,] OpeningTime=new int[OpeningTimeLimit,6];
    private static int OpeningTimeCount;

    public static void CaptureOpeningDeltaTime(float stockDelta)
    {
        try {
            int row=OpeningTimeCount;
            if (row>=OpeningTimeLimit || Environment.GetEnvironmentVariable("CUPHEAD_OPENING_CLOCK_PROBE")!="1" ||
                UnityEngine.SceneManagement.SceneManager.GetActiveScene().buildIndex!=0) return;
            int frame=Time.frameCount;
            if (frame<0 || (row>0 && frame<=OpeningTime[row-1,0])) return;
            OpeningTime[row,0]=frame;
            OpeningTime[row,1]=FloatWord(stockDelta);
            OpeningTime[row,2]=FloatWord(Time.unscaledDeltaTime);
            OpeningTime[row,3]=FloatWord(Time.timeScale);
            OpeningTime[row,4]=FloatWord(Time.maximumDeltaTime);
            OpeningTime[row,5]=FloatWord(Time.fixedDeltaTime);
            if (Time.frameCount!=frame) return;
            if (++OpeningTimeCount!=OpeningTimeLimit) return;
            Capture("opening-time.private.txt",writer=>{
                writer.WriteLine("cuphead-opening-coroutine-time-v1");
                for (int j=0; j<OpeningTimeLimit; ++j) {
                    writer.Write("T");
                    for (int k=0; k<6; ++k) Word(writer,OpeningTime[j,k]);
                    writer.WriteLine();
                }
                writer.WriteLine("end");
            });
        } catch(Exception) {
            // Optional observation cannot change the original call or result.
        }
    }

    public static void ObserveOpeningPlainBlit(Texture source,RenderTexture destination)
    {
        bool trace=Environment.GetEnvironmentVariable("CUPHEAD_OPENING_TRACE_SURFACES")=="1" &&
            System.Threading.Interlocked.Exchange(ref OpeningPlainBlitCaptured,1)==0;
        bool pixels=trace && Environment.GetEnvironmentVariable("CUPHEAD_GRAPHICAL_READBACK")=="1";
        if (pixels) CaptureOpeningPlainPixels("before",source,destination);
        if (trace) CaptureOpeningSurfaceIds("before",source,destination,-1,true);
        // Do not substitute a draw, change the original arguments, or catch its exception.
        Graphics.Blit(source,destination);
        if (trace) CaptureOpeningSurfaceIds("after",source,destination,-1,true);
        if (pixels) CaptureOpeningPlainPixels("after",source,destination);
    }

    public static void ObserveOpeningMaterialBlit(Texture source,RenderTexture destination,Material material,int pass)
    {
        bool first=System.Threading.Interlocked.Exchange(ref OpeningBlitCaptured,1)==0;
        if (first && Environment.GetEnvironmentVariable("CUPHEAD_GRAPHICAL_READBACK")=="1") {
            CaptureOpeningMaterial(material,pass);
            CaptureOpeningCameraCensus(source,destination,pass);
        }
        bool traceSurfaceIds=first && Environment.GetEnvironmentVariable("CUPHEAD_OPENING_TRACE_SURFACES")=="1";
        if (traceSurfaceIds && Environment.GetEnvironmentVariable("CUPHEAD_GRAPHICAL_READBACK")=="1")
            CaptureOpeningPrior(source,destination,pass);
        if (traceSurfaceIds) CaptureOpeningSurfaceIds("before",source,destination,pass);
        // Keep the original synchronous API call and its exceptions intact.
        Graphics.Blit(source,destination,material,pass);
        if (!first) return;
        if (traceSurfaceIds) CaptureOpeningSurfaceIds("after",source,destination,pass);
        Capture("opening-material-blit.private.txt",writer=>{
            var sourceTarget=source as RenderTexture;
            Check(sourceTarget!=null && material!=null && pass>=0 && pass<3,"opening_blit_source");
            int destinationKind=ReferenceEquals(destination,null)?0:destination==null?2:1;
            writer.Write("cuphead-opening-material-blit-v1");
            Word(writer,UnityEngine.SceneManagement.SceneManager.GetActiveScene().buildIndex);
            Word(writer,SystemInfo.graphicsDeviceType==UnityEngine.Rendering.GraphicsDeviceType.Direct3D11?1:0);
            Word(writer,pass);
            Word(writer,destinationKind);
            writer.WriteLine();
            WriteOpeningSurface(writer,sourceTarget);
            if (destinationKind==1) WriteOpeningSurface(writer,destination);
            writer.WriteLine("end");
        });
        if (Environment.GetEnvironmentVariable("CUPHEAD_GRAPHICAL_READBACK")=="1")
            CaptureOpeningReadback(source as RenderTexture,destination);
        if (traceSurfaceIds && Environment.GetEnvironmentVariable("CUPHEAD_GRAPHICAL_READBACK")=="1")
            CaptureOpeningOrientation(destination,pass);
    }

    public static void CaptureFxTextures(Texture2D[] textures)
    {
        Capture("screen-fx.private.txt",writer=> {
            Check(textures!=null && textures.GetType()==typeof(Texture2D[]) &&
                  textures.Length>0 && textures.Length<=4096,"screen_fx_array");
            var instances=new List<int>();
            var ordered=new WeakReference[textures.Length];
            writer.Write("cuphead-screen-fx-order-v1");
            Word(writer,textures.Length);
            writer.WriteLine();
            for (int i=0; i<textures.Length; ++i) {
                Texture2D texture=textures[i];
                Check(texture!=null && texture.GetType()==typeof(Texture2D) &&
                      !instances.Contains(texture.GetInstanceID()),"screen_fx_object");
                instances.Add(texture.GetInstanceID());
                ordered[i]=new WeakReference(texture);
                Check(texture.width>0 && texture.width<=32768 && texture.height>0 && texture.height<=32768 &&
                      texture.mipmapCount>0 && texture.mipmapCount<=32,"screen_fx_texture");
                writer.Write("T");
                Word(writer,i);
                Word(writer,texture.width);
                Word(writer,texture.height);
                Word(writer,texture.mipmapCount);
                AssetName(writer,texture);
                writer.WriteLine();
            }
            writer.WriteLine("end");
            OpeningTextureOrder=ordered;
        });
    }

    private static int FloatWord(float value)
    {
        return BitConverter.ToInt32(BitConverter.GetBytes(value),0);
    }

    private static void AssetName(TextWriter writer,UnityEngine.Object obj)
    {
        if (ObjectReference(obj,null)) {
            writer.Write(" N");
            return;
        }
        string label=obj.name;
        Check(label!=null && label.Length<=256,"asset_name");
        writer.Write(" U");
        foreach (char unit in label)
            writer.Write(((int)unit).ToString("x4",CultureInfo.InvariantCulture));
    }

    public static void CaptureSelection(Component actor)
    {
        Capture("selection.private.txt",writer=> {
            AudioSource[] candidates;
            int selected=SelectedNoiseSource(actor,out candidates);
            writer.Write("cuphead-noise-selection-v5");
            Word(writer,selected);
            Word(writer,candidates.Length);
            writer.WriteLine();
            foreach (AudioSource source in candidates) {
                writer.Write("A");
                int flags=(source.enabled?1:0)|(source.playOnAwake?2:0)|(source.loop?4:0)|
                          (source.mute?8:0)|(source.spatialize?16:0)|(source.spatializePostEffects?32:0)|
                          (source.bypassEffects?64:0)|(source.bypassListenerEffects?128:0)|
                          (source.bypassReverbZones?256:0);
                Word(writer,flags);
                Word(writer,source.priority);
                Word(writer,(int)source.rolloffMode);
                Word(writer,FloatWord(source.volume));
                Word(writer,FloatWord(source.pitch));
                Word(writer,FloatWord(source.dopplerLevel));
                Word(writer,FloatWord(source.minDistance));
                Word(writer,FloatWord(source.maxDistance));
                Word(writer,FloatWord(source.panStereo));
                AudioClip clip=source.clip;
                var group=source.outputAudioMixerGroup;
                Word(writer,ObjectReference(clip,null)?0:1);
                Word(writer,ObjectReference(group,null)?0:1);
                Word(writer,source.GetInstanceID());
                AssetName(writer,clip);
                AssetName(writer,group);
                writer.WriteLine();
            }
            writer.WriteLine("end");
        });
    }

    // Separate callback boundary. The returned value indexes exact live
    // AudioSource wrappers, not serialized component slots.
    private static int SelectedNoiseSource(Component actor,out AudioSource[] candidates)
    {
        Check(!ObjectReference(actor,null) && actor.GetType().FullName=="AudioNoiseHandler" &&
              actor.GetType().Assembly.GetName().Name=="Assembly-CSharp","scope");
        AudioSource chosen=actor.GetComponent<AudioSource>();
        candidates=actor.GetComponents<AudioSource>();
        Check(!ObjectReference(chosen,null) && candidates.Length>=2 && candidates.Length<=16,"engine_selection");
        int index=-1;
        for (int i=0; i<candidates.Length; ++i) {
            Check(!ObjectReference(candidates[i],null) && candidates[i].gameObject==actor.gameObject);
            if (!ObjectReference(chosen,candidates[i])) continue;
            Check(index==-1);
            index=i;
        }
        Check(index>=0);
        return index;
    }
}

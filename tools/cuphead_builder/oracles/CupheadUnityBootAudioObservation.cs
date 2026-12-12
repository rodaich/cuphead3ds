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

    private static void Check(bool condition)
    {
        if (!condition) throw new InvalidOperationException("boot_audio_observation_refused");
    }

    private static FieldInfo Field(Type host, string name, int token)
    {
        FieldInfo f = host.GetField(name, Own);
        Check(f != null && f.DeclaringType == host && (token == 0 || f.MetadataToken == token));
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
        Array items=Field(t,"_items",0).GetValue(value) as Array;
        count=(int)Field(t,"_size",0).GetValue(value);
        int version=(int)Field(t,"_version",0).GetValue(value);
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
        Check(empty!=null && empty.FieldType==items.GetType() && empty.IsInitOnly);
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
            Word(output,(bool)Field(source,"noLoop",0x04001625).GetValue(row)?1:0);
            output.WriteLine();
        }
    }

    private static void WriteSoundList(TextWriter output, object value, Type group, Type source,
                                       List<object> lists, List<object> backings, List<object> nodes)
    {
        int count;
        Array rows=ListStorage(output,value,group,lists,backings,out count);
        for (int i=0; i<count; ++i) {
            object row=rows.GetValue(i);
            Check(!ObjectReference(row,null) && row.GetType()==group);
            int node=Identity(nodes,row);
            string key=(string)Field(group,"key",0x0400161b).GetValue(row);
            Check(key!=null && key.Length<=2048);
            output.Write("G");
            Word(output,node);
            Word(output,Convert.ToInt32(Field(group,"trigger",0x0400161a).GetValue(row),
                                       CultureInfo.InvariantCulture));
            Word(output,key.Length);
            for (int j=0; j<key.Length; ++j) Word(output,key[j]);
            output.WriteLine();
            WriteSourceList(output,Field(group,"sources",0x04001619).GetValue(row),
                            source,lists,backings,nodes);
        }
    }

    // Call synchronously at the first instruction of the exact original
    // AudioManagerComponent.Awake. Output stays in the caller's private workspace.
    public static void WriteManager(object manager, TextWriter output)
    {
        Check(!ObjectReference(manager,null) && output!=null);
        Type t=manager.GetType();
        Module m=t.Module;
        Check(t.MetadataToken==0x020003c9 && t.FullName=="AudioManagerComponent" &&
              m.Assembly.GetName().Name=="Assembly-CSharp");
        Type group=m.ResolveType(0x020003ca), source=m.ResolveType(0x020003cb);
        Check(group.Name=="SoundGroup" && source.Name=="Source" && group.DeclaringType==t &&
              (source.DeclaringType==t || source.DeclaringType==group));
        var lists=new List<object>();
        var backings=new List<object>();
        var nodes=new List<object>();
        output.Write("cuphead-boot-audio-preawake-v1");
        Word(output,Convert.ToInt32(Field(t,"channel",0x0400160e).GetValue(manager),
                                    CultureInfo.InvariantCulture));
        Word(output,(bool)Field(t,"autoplayBGM",0x04001613).GetValue(manager)?1:0);
        Word(output,(bool)Field(t,"autoplayBGMPlaylist",0x04001614).GetValue(manager)?1:0);
        output.WriteLine();
        WriteSourceList(output,Field(t,"bgmSources",0x0400160f).GetValue(manager),source,lists,backings,nodes);
        WriteSourceList(output,Field(t,"bgmAlternates",0x04001610).GetValue(manager),source,lists,backings,nodes);
        WriteSoundList(output,Field(t,"sounds",0x04001611).GetValue(manager),group,source,lists,backings,nodes);
        WriteSoundList(output,Field(t,"bgmPlaylist",0x04001612).GetValue(manager),group,source,lists,backings,nodes);
        output.WriteLine("end");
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
        } catch(Exception) {
            // No exception, payload or path goes to the original player's log.
            if (path!=null) { try { Mark(path+".refused"); } catch(Exception) {} }
        }
    }

    public static void CaptureManager(Component manager)
    {
        Capture("manager.private.txt",writer=>WriteManager(manager,writer));
    }

    private static int FloatWord(float value)
    {
        return BitConverter.ToInt32(BitConverter.GetBytes(value),0);
    }

    public static void CaptureSelection(Component actor)
    {
        Capture("selection.private.txt",writer=> {
            AudioSource[] candidates;
            int selected=SelectedNoiseSource(actor,out candidates);
            writer.Write("cuphead-noise-selection-v2");
            Word(writer,selected);
            Word(writer,candidates.Length);
            writer.WriteLine();
            foreach (AudioSource source in candidates) {
                writer.Write("A");
                Word(writer,source.enabled?1:0);
                Word(writer,source.playOnAwake?1:0);
                Word(writer,source.loop?1:0);
                Word(writer,source.mute?1:0);
                Word(writer,source.priority);
                Word(writer,FloatWord(source.volume));
                Word(writer,FloatWord(source.pitch));
                Word(writer,FloatWord(source.minDistance));
                Word(writer,FloatWord(source.maxDistance));
                Word(writer,ObjectReference(source.clip,null)?0:1);
                writer.WriteLine();
            }
            writer.WriteLine("end");
        });
    }

    // Separate callback boundary. The returned value indexes exact live
    // AudioSource wrappers, not serialized component slots.
    private static int SelectedNoiseSource(Component actor,out AudioSource[] candidates)
    {
        Check(!ObjectReference(actor,null) && actor.GetType().MetadataToken==0x020003ce &&
              actor.GetType().FullName=="AudioNoiseHandler" &&
              actor.GetType().Assembly.GetName().Name=="Assembly-CSharp");
        AudioSource chosen=actor.GetComponent<AudioSource>();
        candidates=actor.GetComponents<AudioSource>();
        Check(!ObjectReference(chosen,null) && candidates.Length>=2 && candidates.Length<=16);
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

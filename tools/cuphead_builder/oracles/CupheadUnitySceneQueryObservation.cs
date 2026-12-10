// An authorized exact-original Windows runner supplies the returned array and
// its separate scoped identity table. This helper never searches by name,
// changes a scene, or assumes that serialized IDs represent Unity ordering.
using System;
using System.Collections.Generic;
using System.Text.RegularExpressions;
using UnityEngine;
using UnityEngine.SceneManagement;

internal static class CupheadUnitySceneQueryObservation
{
    [Serializable]
    internal sealed class Snapshot
    {
        public string schema = "cuphead-unity-scene-query-order-v1";
        public string binding_sha256, engine_image_sha256, unity_version;
        public int build_index, frame, process_word_bytes;
        public int[] root_slots, component_active, component_hide_flags, returned_component_slots;
    }

    internal static Snapshot Observe(Scene scene,GameObject[] exactRootSlots,Component[] exactComponentSlots,
        UnityEngine.Object[] returnedByOriginalQuery,string bindingSha256,string engineSha256)
    {
        if (Application.isEditor || Application.platform != RuntimePlatform.WindowsPlayer ||
            !Regex.IsMatch(Application.unityVersion ?? "", @"\A2017\.\d+\.\d+f\d+\z") ||
            !Regex.IsMatch(bindingSha256 ?? "", @"\A[a-f0-9]{64}\z") ||
            !Regex.IsMatch(engineSha256 ?? "", @"\A[a-f0-9]{64}\z") ||
            !scene.IsValid() || !scene.isLoaded || scene.buildIndex != 12 ||
            exactRootSlots == null || exactComponentSlots == null || returnedByOriginalQuery == null ||
            exactRootSlots.Length == 0 || exactRootSlots.Length > 256 ||
            exactComponentSlots.Length < exactRootSlots.Length || exactComponentSlots.Length > 256 ||
            returnedByOriginalQuery.Length > exactComponentSlots.Length)
            throw new InvalidOperationException();
        int frame=Time.frameCount;
        var rootMap=new Dictionary<GameObject,int>();
        for(int i=0;i<exactRootSlots.Length;++i) {
            var o=exactRootSlots[i];
            if (o==null || o.scene!=scene || o.transform.parent!=null || rootMap.ContainsKey(o))
                throw new InvalidOperationException();
            rootMap.Add(o,i);
        }
        var roots=scene.GetRootGameObjects();
        if (roots.Length!=exactRootSlots.Length)
            throw new InvalidOperationException();
        var rootSlots=new int[roots.Length];
        var rootSeen=new HashSet<int>();
        for(int i=0;i<roots.Length;++i) {
            int slot;
            if (!rootMap.TryGetValue(roots[i],out slot) || !rootSeen.Add(slot))
                throw new InvalidOperationException();
            rootSlots[i]=slot;
        }
        var map=new Dictionary<Component,int>();
        var flags=new int[exactComponentSlots.Length];
        var active=new int[exactComponentSlots.Length];
        for(int i=0;i<exactComponentSlots.Length;++i) {
            var component=exactComponentSlots[i];
            if (component==null || component.gameObject.scene!=scene || map.ContainsKey(component))
                throw new InvalidOperationException();
            map.Add(component,i);
            flags[i]=(int)component.hideFlags;
            active[i]=component.gameObject.activeInHierarchy?1:0;
        }
        var seen=new HashSet<int>();
        var order=new int[returnedByOriginalQuery.Length];
        for(int i=0;i<returnedByOriginalQuery.Length;++i) {
            var component=returnedByOriginalQuery[i] as Component;
            int slot;
            if (component==null || !map.TryGetValue(component,out slot) || active[slot]!=1 || !seen.Add(slot))
                throw new InvalidOperationException();
            order[i]=slot;
        }
        if (Time.frameCount!=frame)
            throw new InvalidOperationException();
        return new Snapshot { binding_sha256=bindingSha256,engine_image_sha256=engineSha256,
            unity_version=Application.unityVersion,build_index=scene.buildIndex,frame=frame,
            process_word_bytes=IntPtr.Size,root_slots=rootSlots,component_active=active,
            component_hide_flags=flags,returned_component_slots=order };
    }
}

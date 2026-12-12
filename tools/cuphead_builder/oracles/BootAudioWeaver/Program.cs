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

    static void Prefix(ModuleDefinition target, TypeDefinition observer, string callback,
                       string type, uint typeToken, uint methodToken)
    {
        var host=target.Types.Single(t=>t.FullName==type && t.MetadataToken.ToUInt32()==typeToken);
        var awake=host.Methods.Single(m=>m.Name=="Awake" && m.MetadataToken.ToUInt32()==methodToken);
        Require(awake.HasBody && awake.Body.Instructions.Count>0 && !awake.IsStatic && awake.Parameters.Count==0 &&
                awake.ReturnType.FullName=="System.Void" && awake.Body.Instructions[0].OpCode==OpCodes.Ldarg_0);
        var probe=observer.Methods.Single(m=>m.Name==callback && m.IsStatic && m.IsPublic &&
            m.Parameters.Count==1 && m.Parameters[0].ParameterType.FullName=="UnityEngine.Component" &&
            m.ReturnType.FullName=="System.Void");
        var first=awake.Body.Instructions[0];
        var il=awake.Body.GetILProcessor();
        il.InsertBefore(first,il.Create(OpCodes.Ldarg_0));
        il.InsertBefore(first,il.Create(OpCodes.Call,target.ImportReference(probe)));
    }

    static void CheckPrefix(ModuleDefinition module, string owner, string callback, string assembly)
    {
        var code=module.Types.Single(t=>t.FullName==owner).Methods.Single(m=>m.Name=="Awake").Body.Instructions;
        Require(code.Count>3 && code[0].OpCode==OpCodes.Ldarg_0 && code[1].OpCode==OpCodes.Call &&
                code[2].OpCode==OpCodes.Ldarg_0 && code[1].Operand is MethodReference call &&
                call.Name==callback && call.DeclaringType.FullName=="CupheadUnityBootAudioObservation" &&
                call.DeclaringType.Scope is AssemblyNameReference scope && scope.Name==assembly &&
                !call.HasThis && call.Parameters.Count==1 &&
                call.Parameters[0].ParameterType.FullName=="UnityEngine.Component" &&
                call.ReturnType.FullName=="System.Void");
    }

    static int Main(string[] args)
    {
        string phase="weave_configuration_refused";
        string temporary=null;
        bool created=false;
        try {
            Require(args.Length==2);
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
            string assembly;
            using(var game=ModuleDefinition.ReadModule(games,parameters))
            using(var module=ModuleDefinition.ReadModule(helper,parameters)) {
                phase="weave_assembly_scope_refused";
                assembly=module.Assembly.Name.Name;
                Require(game.Assembly.Name.Name=="Assembly-CSharp" && !game.Assembly.Name.HasPublicKey &&
                        assembly=="CupheadBootAudioObserver" &&
                        !game.AssemblyReferences.Any(r=>r.Name==assembly));
                phase="weave_observer_scope_refused";
                var observer=module.Types.Single(t=>t.FullName=="CupheadUnityBootAudioObservation");
                phase="weave_manager_prefix_refused";
                Prefix(game,observer,"CaptureManager","AudioManagerComponent",0x020003c9,0x06000c4e);
                phase="weave_selection_prefix_refused";
                Prefix(game,observer,"CaptureSelection","AudioNoiseHandler",0x020003ce,0x06000cad);
                phase="weave_write_refused";
                using var output=new FileStream(temporary,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None);
                created=true;
                game.Write(output);
            }
            phase="weave_readback_refused";
            using(var check=ModuleDefinition.ReadModule(temporary,parameters)) {
                CheckPrefix(check,"AudioManagerComponent","CaptureManager",assembly);
                CheckPrefix(check,"AudioNoiseHandler","CaptureSelection",assembly);
            }
            phase="weave_replace_refused";
            File.Move(temporary,games,true);
            created=false;
            Console.WriteLine("weave_complete");
            return 0;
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

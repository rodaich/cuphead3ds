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
        Require(awake.HasBody && !awake.IsStatic && awake.Parameters.Count==0 &&
                awake.ReturnType.FullName=="System.Void" && awake.Body.Instructions[0].OpCode==OpCodes.Ldarg_0);
        var probe=observer.Methods.Single(m=>m.Name==callback && m.IsStatic && m.IsPublic &&
            m.Parameters.Count==1 && m.Parameters[0].ParameterType.FullName=="UnityEngine.Component" &&
            m.ReturnType.FullName=="System.Void");
        var first=awake.Body.Instructions[0];
        var il=awake.Body.GetILProcessor();
        il.InsertBefore(first,il.Create(OpCodes.Ldarg_0));
        il.InsertBefore(first,il.Create(OpCodes.Call,target.ImportReference(probe)));
    }

    static int Main(string[] args)
    {
        try {
            Require(args.Length==2);
            string managed=Path.GetFullPath(args[0]),games=Path.Combine(managed,"Assembly-CSharp.dll");
            string helper=Path.GetFullPath(args[1]), temporary=games+".probe-next";
            Require(Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(games))).Equals(GameSha,
                                                                                       StringComparison.OrdinalIgnoreCase));
            using(var game=ModuleDefinition.ReadModule(games,new ReaderParameters { InMemory=true }))
            using(var module=ModuleDefinition.ReadModule(helper)) {
                Require(game.Assembly.Name.Name=="Assembly-CSharp" && !game.Assembly.Name.HasPublicKey &&
                        !game.AssemblyReferences.Any(r=>r.Name==module.Assembly.Name.Name));
                var observer=module.Types.Single(t=>t.FullName=="CupheadUnityBootAudioObservation");
                Prefix(game,observer,"CaptureManager","AudioManagerComponent",0x020003c9,0x06000c4e);
                Prefix(game,observer,"CaptureSelection","AudioNoiseHandler",0x020003ce,0x06000cad);
                game.Write(temporary);
            }
            using(var check=ModuleDefinition.ReadModule(temporary)) {
                foreach(string owner in new[]{"AudioManagerComponent","AudioNoiseHandler"}) {
                    var code=check.Types.Single(t=>t.FullName==owner).Methods.Single(m=>m.Name=="Awake").Body.Instructions;
                    Require(code.Count>3 && code[0].OpCode==OpCodes.Ldarg_0 && code[1].OpCode==OpCodes.Call &&
                            code[2].OpCode==OpCodes.Ldarg_0);
                }
            }
            File.Move(temporary,games,true);
            return 0;
        } catch(Exception) {
            Console.Error.WriteLine("original_boot_audio_edition_or_weave_refused");
            return 1;
        }
    }
}

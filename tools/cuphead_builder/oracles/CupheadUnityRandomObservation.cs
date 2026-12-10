// Copy only to a blank, authorized Windows Unity 2017.4.9f1 fixture project.
// Do not install this script into Cuphead or use its explicit fixture seeds
// to initialize the game's global random stream.
using System;
using System.IO;
using System.Reflection;
using System.Text;
using UnityEngine;
using Rng = UnityEngine.Random;

internal static class CupheadUnityRandomObservation
{
    private const string Flag = "-cuphead-rng-observation";
    private const string Version = "2017.4.9f1";
    [Serializable]
    private sealed class Observation
    {
        public int seed;
        public int ordinal;
        public int lower;
        public int upper;
        public int value;
        public int[] before;
        public int[] after;
    }
    [Serializable]
    private sealed class Capture
    {
        public string schema = "cuphead-unity-rng-fixture-v1";
        public string version;
        public int process_word_bytes;
        public Observation[] observations;
    }

    private static int[] StateWords(FieldInfo[] fields)
    {
        object state = Rng.state;
        int[] words = new int[fields.Length];
        for (int i = 0; i < words.Length; ++i)
            words[i] = (int)fields[i].GetValue(state);
        return words;
    }

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
    private static void Observe()
    {
        if (Application.isEditor || Application.platform != RuntimePlatform.WindowsPlayer)
            return;
        string[] args = Environment.GetCommandLineArgs();
        int flag = Array.IndexOf(args, Flag);
        if (flag < 0)
            return;
        try {
            if (flag + 1 >= args.Length || args[flag + 1].StartsWith("-") ||
                Array.LastIndexOf(args, Flag) != flag || Application.unityVersion != Version)
                throw new InvalidOperationException();
            FieldInfo[] fields = new FieldInfo[4];
            for (int i = 0; i < fields.Length; ++i) {
                fields[i] = typeof(Rng.State).GetField("s" + i, BindingFlags.Instance |
                                                              BindingFlags.NonPublic |
                                                              BindingFlags.DeclaredOnly);
                if (fields[i] == null || !fields[i].IsPrivate || fields[i].FieldType != typeof(int))
                    throw new InvalidOperationException();
            }
            int[] seeds = {0, 1, -1, int.MinValue, int.MaxValue};
            int[] uppers = {8, 7, 6, 2, 8, 7, 6, 2};
            var capture = new Capture {
                version = Application.unityVersion,
                process_word_bytes = IntPtr.Size,
                observations = new Observation[seeds.Length * uppers.Length]
            };
            Rng.State saved = Rng.state;
            int at = 0;
            try {
                foreach (int seed in seeds) {
                    Rng.InitState(seed);
                    for (int step = 0; step < uppers.Length; ++step) {
                        var row = new Observation { seed = seed, ordinal = step, lower = 0, upper = uppers[step] };
                        row.before = StateWords(fields);
                        row.value = Rng.Range(row.lower, row.upper);
                        row.after = StateWords(fields);
                        if (row.value < row.lower || row.value >= row.upper)
                            throw new InvalidOperationException();
                        capture.observations[at++] = row;
                    }
                }
            } finally {
                Rng.state = saved;
            }
            using (var file = new FileStream(args[flag + 1], FileMode.CreateNew, FileAccess.Write, FileShare.None))
            using (var writer = new StreamWriter(file, new UTF8Encoding(false)))
                writer.Write(JsonUtility.ToJson(capture));
            Debug.Log("cuphead_rng_fixture_complete");
        } catch {
            Debug.LogError("cuphead_rng_fixture_refused");
        }
        Application.Quit();
    }
}

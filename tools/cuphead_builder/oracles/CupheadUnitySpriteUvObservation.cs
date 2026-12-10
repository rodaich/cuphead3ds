// Optional read-only observation helper for an authorized original Windows Unity runner.
// A separate trusted runner must authenticate the loaded engine image and establish
// exact source identity for the four live objects. This utility cannot establish it
// from names, native instance IDs, dimensions, or hashes passed as opaque labels.
using System;
using System.Text.RegularExpressions;
using UnityEngine;

internal static class CupheadUnitySpriteUvObservation
{
    [Serializable]
    private sealed class Capture
    {
        public string schema = "cuphead-observed-unity-sprite-uv-v1";
        public string binding_sha256, engine_image_sha256, unity_version;
        public int process_word_bytes, width, height;
        public int[] position_xy_words, normalized_uv_xy_words, triangle_indices;
    }

    private static int[] Words(Vector2[] values)
    {
        if (values == null || values.Length == 0 || values.Length > 65535 || !BitConverter.IsLittleEndian)
            throw new InvalidOperationException();
        var result = new int[values.Length * 2];
        for (int i = 0; i < values.Length; ++i) {
            if (float.IsNaN(values[i].x) || float.IsInfinity(values[i].x) ||
                float.IsNaN(values[i].y) || float.IsInfinity(values[i].y))
                throw new InvalidOperationException();
            result[2 * i] = BitConverter.ToInt32(BitConverter.GetBytes(values[i].x), 0);
            result[2 * i + 1] = BitConverter.ToInt32(BitConverter.GetBytes(values[i].y), 0);
        }
        return result;
    }

    // Call after the independently verified original SpriteAtlas has bound.
    // Read sharedMaterials, never renderer.material (which would clone and
    // mutate renderer state). No visual state, pixel content or file writes.
    internal static string Observe(SpriteRenderer exactRenderer, Sprite exactSprite,
        Texture2D exactPackedTexture, Material exactSharedMaterial, int ordinal,
        string bindingSha256, string verifiedEngineSha256)
    {
        if (Application.isEditor || Application.platform != RuntimePlatform.WindowsPlayer ||
            !Regex.IsMatch(Application.unityVersion, @"\A2017\.\d+\.\d+f\d+\z") ||
            !Regex.IsMatch(bindingSha256 ?? "", @"\A[a-f0-9]{64}\z") ||
            !Regex.IsMatch(verifiedEngineSha256 ?? "", @"\A[a-f0-9]{64}\z") ||
            exactRenderer == null || exactSprite == null || exactPackedTexture == null ||
            exactSharedMaterial == null || exactRenderer.sprite != exactSprite ||
            exactSprite.texture != exactPackedTexture)
            throw new InvalidOperationException();
        Material[] materials = exactRenderer.sharedMaterials;
        if (ordinal < 0 || ordinal >= materials.Length || materials[ordinal] != exactSharedMaterial)
            throw new InvalidOperationException();
        int[] vertices = Words(exactSprite.vertices);
        int[] uv = Words(exactSprite.uv);
        ushort[] indices = exactSprite.triangles;
        if (vertices.Length != uv.Length || indices == null || indices.Length == 0 ||
            indices.Length > 196608 || indices.Length % 3 != 0)
            throw new InvalidOperationException();
        var record = new Capture {
            binding_sha256 = bindingSha256,
            engine_image_sha256 = verifiedEngineSha256,
            unity_version = Application.unityVersion,
            process_word_bytes = IntPtr.Size,
            width = exactPackedTexture.width,
            height = exactPackedTexture.height,
            position_xy_words = vertices,
            normalized_uv_xy_words = uv,
            triangle_indices = Array.ConvertAll(indices, i => (int)i)
        };
        return JsonUtility.ToJson(record);
    }
}

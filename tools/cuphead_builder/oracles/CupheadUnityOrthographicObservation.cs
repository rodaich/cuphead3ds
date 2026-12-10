// Read-only capture for a separately authenticated original Windows Unity player.
// No install hooks; the runner supplies exact live object identity and frame.
// Record Unity's CPU matrices separately from target-specific PICA calibration.
using System;
using System.Text.RegularExpressions;
using UnityEngine;

internal static class CupheadUnityOrthographicObservation
{
    [Serializable]
    internal sealed class Snapshot
    {
        public string schema = "cuphead-unity-orthographic-matrices-v1";
        public string binding_sha256, engine_image_sha256, unity_version;
        public int frame, culling_mask, process_word_bytes, pixel_width, pixel_height;
        public int[] camera_view, camera_projection_gl, renderer_local_to_world, viewport_rect;
    }

    private static int Word(float x)
    {
        if (!BitConverter.IsLittleEndian || float.IsNaN(x) || float.IsInfinity(x))
            throw new InvalidOperationException();
        return BitConverter.ToInt32(BitConverter.GetBytes(x), 0);
    }

    private static int[] MatrixWords(Matrix4x4 matrix)
    {
        var words = new int[16];
        for (int row = 0; row < 4; ++row)
            for (int col = 0; col < 4; ++col)
                words[4 * row + col] = Word(matrix[row, col]);
        return words;
    }

    internal static Snapshot Observe(Camera exactCamera, SpriteRenderer exactRenderer,
        string verifiedBindingSha256, string verifiedEngineSha256)
    {
        if (Application.isEditor || Application.platform != RuntimePlatform.WindowsPlayer ||
            !Regex.IsMatch(Application.unityVersion ?? "", @"\A2017\.\d+\.\d+f\d+\z") ||
            !Regex.IsMatch(verifiedBindingSha256 ?? "", @"\A[a-f0-9]{64}\z") ||
            !Regex.IsMatch(verifiedEngineSha256 ?? "", @"\A[a-f0-9]{64}\z") ||
            exactCamera == null || exactRenderer == null || !exactCamera.enabled ||
            !exactCamera.orthographic || exactCamera.stereoEnabled ||
            exactCamera.targetTexture != null || !exactRenderer.enabled ||
            !exactCamera.gameObject.activeInHierarchy || !exactRenderer.gameObject.activeInHierarchy)
            throw new InvalidOperationException();
        int frame = Time.frameCount;
        Rect rect = exactCamera.rect;
        var result = new Snapshot {
            binding_sha256 = verifiedBindingSha256,
            engine_image_sha256 = verifiedEngineSha256,
            unity_version = Application.unityVersion,
            frame = frame,
            culling_mask = exactCamera.cullingMask,
            process_word_bytes = IntPtr.Size,
            pixel_width = exactCamera.pixelWidth,
            pixel_height = exactCamera.pixelHeight,
            camera_view = MatrixWords(exactCamera.worldToCameraMatrix),
            camera_projection_gl = MatrixWords(exactCamera.projectionMatrix),
            renderer_local_to_world = MatrixWords(exactRenderer.localToWorldMatrix),
            viewport_rect = new[] { Word(rect.x), Word(rect.y), Word(rect.width), Word(rect.height) }
        };
        if (Time.frameCount != frame)
            throw new InvalidOperationException();
        return result;
    }
}

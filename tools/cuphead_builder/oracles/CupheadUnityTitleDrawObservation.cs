// Read-only synchronous probe, called by an independently authenticated
// Windows player runner. This is not a Unity draw callback or an injector.
using System;
using System.Text.RegularExpressions;
using UnityEngine;
using UnityEngine.SceneManagement;

internal static class CupheadUnityTitleDrawObservation
{
    [Serializable]
    private sealed class Capture
    {
        public string schema = "cuphead-unity-title-draw-v1";
        public string pair_sha256;
        public int build_index, frame, material_ordinal;
        public string sprite_uv;
        public CupheadUnityOrthographicObservation.Snapshot camera;
    }

    internal static string Observe(Scene exactTitle, Camera exactCamera, SpriteRenderer exactRenderer,
        Sprite exactSprite, Texture2D exactTexture, Material exactMaterial, int materialOrdinal,
        string verifiedPairSha256, string verifiedCameraSha256, string verifiedSpriteSha256,
        string verifiedEngineSha256)
    {
        if (!Regex.IsMatch(verifiedPairSha256 ?? "", @"\A[a-f0-9]{64}\z") ||
            !InTitle(exactTitle,exactCamera,exactRenderer) || materialOrdinal < 0 || materialOrdinal >= 256)
            throw new InvalidOperationException();
        int frame=Time.frameCount;
        var camera=CupheadUnityOrthographicObservation.Observe(exactCamera,exactRenderer,
            verifiedCameraSha256,verifiedEngineSha256);
        int layer=exactRenderer.gameObject.layer;
        if (layer < 0 || layer >= 32 || (camera.culling_mask & (1 << layer)) == 0)
            throw new InvalidOperationException();
        string uv=CupheadUnitySpriteUvObservation.Observe(exactRenderer,exactSprite,exactTexture,
            exactMaterial,materialOrdinal,verifiedSpriteSha256,verifiedEngineSha256);
        if (frame < 0 || frame != Time.frameCount || frame != camera.frame ||
            !InTitle(exactTitle,exactCamera,exactRenderer))
            throw new InvalidOperationException();
        return JsonUtility.ToJson(new Capture {
            pair_sha256=verifiedPairSha256,build_index=1,frame=frame,
            material_ordinal=materialOrdinal,sprite_uv=uv,camera=camera
        });
    }

    private static bool InTitle(Scene title, Camera camera, SpriteRenderer renderer)
    {
        return title.IsValid() && title.isLoaded && title.buildIndex == 1 &&
            camera != null && renderer != null &&
            camera.gameObject.scene == title &&
            renderer.gameObject.scene == title;
    }
}

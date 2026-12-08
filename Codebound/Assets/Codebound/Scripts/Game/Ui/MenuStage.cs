using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace Codebound.Game
{
    /// <summary>
    /// The main menu's 3D stage: a corner of a Codebound factory (Resources/MenuStage/menu_factory.fbx, made by
    /// Tools/art/menu_stage.py in Blender) lit, animated and filmed here. Belts carry items, arms pick and place, fans and
    /// rings turn, the crane travels, furnaces flicker, LEDs blink, the control terminal shows its program.
    /// The camera flies from the overview to the terminal (GoTerminal) and back (GoOverview); while it is there,
    /// ScreenRect() is where the terminal's glass is on screen, and the menu screens are drawn into it.
    /// The stage lives in the title scene only (destroyed with it); it draws with its own Forward+ renderer
    /// (MenuStageSetup) on layer 31, so the 2D game world and its lights never see it.
    /// </summary>
    public sealed class MenuStage : MonoBehaviour
    {
        public const int Layer = 31;

        /// <summary>Art bible (UI_PLAN.md §14) — night shift: graphite and steel under cool low light, safety orange only as the signal colour.</summary>
        static class Night
        {
            public static readonly Color Key = UiTheme.Hex(0xBFD2E6);              // cool moonlight / LED key
            public static readonly Color Led = UiTheme.Hex(0xD4E2F4);              // high-bay LED fixtures
            public static readonly Color AmbientSky = UiTheme.Hex(0x1C2026) * 1.4f; // void blue
            public static readonly Color AmbientEquator = UiTheme.Hex(0x2A2E35) * 0.6f;
            public static readonly Color AmbientGround = UiTheme.Hex(0x14110F);
            public static readonly Color Fog = UiTheme.Hex(0x1C2026) * 0.75f;
        }
        const int RendererIndex = 1;

        public static MenuStage Instance { get; private set; }
        public static bool Active => Instance != null && Instance.ready;

        Camera cam, worldCam;
        int worldMask;
        GameObject root;
        bool ready;
        Vector3 overPos, overLook, termPos, termLook, screenCenter, screenNormal;
        Vector3[] screen = new Vector3[4];   // TL, TR, BR, BL
        float overFov = 46, termFov = 30;   // overview: the 24 mm lens of the Blender framing (Mark_Cam_Overview)
        float travel, target, travelTime = 1.6f;
        Action arrived;
        readonly List<(Transform t, float speed)> spinners = new List<(Transform, float)>();
        readonly List<(Renderer r, float period, float phase)> blinkers = new List<(Renderer, float, float)>();
        readonly List<(Light l, float baseI, float seed)> fires = new List<(Light, float, float)>();
        Transform trolley; Vector3 trolleyA, trolleyB;
        readonly List<(Transform t, Vector3 home, Vector3 axis, float seed, Quaternion homeRot)> shuttles = new List<(Transform, Vector3, Vector3, float, Quaternion)>();
        MenuFactory factory; string cursorStatus; bool cursorOn;
        TextMesh[] codeLines; TextMesh cursor;
        AmbientMode oldAmbient; Color oldSky, oldEquator, oldGround; bool oldFog; Color oldFogColor; float oldFogDensity; FogMode oldFogMode; AnisotropicFiltering oldAniso;



        // ---------------------------------------------------------------- lifecycle
        public static MenuStage Open()
        {
            if (Instance != null) return Instance;
            var prefab = Resources.Load<GameObject>("MenuStage/menu_factory");
            if (prefab == null) return null;
            var go = new GameObject("Codebound Menu Stage");
            var s = go.AddComponent<MenuStage>();
            try { s.Build(prefab); }
            catch (Exception e) { Debug.LogException(e); Destroy(go); return null; }
            return s;
        }

        public static void Close() { if (Instance != null) Destroy(Instance.gameObject); }

        void OnDestroy()
        {
            if (Instance == this) Instance = null;
            if (!ready) return;
            if (worldCam != null) worldCam.cullingMask = worldMask;
            RenderSettings.ambientMode = oldAmbient; RenderSettings.ambientSkyColor = oldSky; RenderSettings.ambientEquatorColor = oldEquator; RenderSettings.ambientGroundColor = oldGround;
            RenderSettings.fog = oldFog; RenderSettings.fogColor = oldFogColor; RenderSettings.fogDensity = oldFogDensity; RenderSettings.fogMode = oldFogMode;
            QualitySettings.anisotropicFiltering = oldAniso;
        }

        static Transform Find(Transform root, string name)
        {
            foreach (var t in root.GetComponentsInChildren<Transform>(true)) if (t.name == name) return t;
            return null;
        }

        void Build(GameObject prefab)
        {
            Instance = this;
            transform.position = new Vector3(0, -2000, 0);   // far below the 2D world
            root = Instantiate(prefab, transform);
            root.transform.localPosition = Vector3.zero;
            foreach (var t in root.GetComponentsInChildren<Transform>(true)) t.gameObject.layer = Layer;

            Materials();
            Lights();
            Markers();
            Animated();
            Terminal();
            CameraAndPost();
            ready = true;
        }

        // ---------------------------------------------------------------- materials (URP Lit, tuned per name)
        static Texture2D grime;

        static Texture2D Grime()
        {
            if (grime != null) return grime;
            const int S = 256;
            grime = new Texture2D(S, S, TextureFormat.RGBA32, true) { wrapMode = TextureWrapMode.Repeat, hideFlags = HideFlags.HideAndDontSave };
            var px = new Color[S * S];
            for (int y = 0; y < S; y++)
                for (int x = 0; x < S; x++)
                {
                    float n = 0, amp = 0.5f, f = 4f / S;
                    for (int o = 0; o < 5; o++) { n += amp * Mathf.PerlinNoise((x % S) * f + o * 17, (y % S) * f + o * 31); amp *= 0.5f; f *= 2; }
                    float streak = Mathf.PerlinNoise(x * 0.5f, y * 0.02f) * 0.08f;   // vertical streaks
                    float v = Mathf.Clamp01(0.72f + (n - 0.48f) * 0.6f - streak);
                    px[y * S + x] = new Color(v, v, v, 1);
                }
            grime.SetPixels(px); grime.Apply(true);
            return grime;
        }

        static readonly Dictionary<string, (Color color, float metal, float smooth, Color emit)> Look = new Dictionary<string, (Color, float, float, Color)>
        {
            ["Steel"] = (new Color(0.5f, 0.52f, 0.55f), 0.9f, 0.62f, Color.black),
            ["DarkSteel"] = (new Color(0.09f, 0.095f, 0.11f), 0.8f, 0.45f, Color.black),
            ["Graphite"] = (new Color(0.16f, 0.17f, 0.19f), 0.6f, 0.5f, Color.black),
            ["SafetyOrange"] = (new Color(0.95f, 0.36f, 0.05f), 0.25f, 0.45f, Color.black),
            ["PaintGrey"] = (new Color(0.22f, 0.23f, 0.25f), 0.35f, 0.42f, Color.black),
            ["ArmYellow"] = (new Color(0.95f, 0.66f, 0.08f), 0.3f, 0.55f, Color.black),
            ["Copper"] = (new Color(0.85f, 0.48f, 0.3f), 0.95f, 0.65f, Color.black),
            ["CopperCoil"] = (new Color(0.9f, 0.5f, 0.28f), 0.95f, 0.7f, Color.black),
            ["Rubber"] = (new Color(0.03f, 0.03f, 0.035f), 0f, 0.25f, Color.black),
            ["Grating"] = (new Color(0.2f, 0.21f, 0.22f), 0.8f, 0.4f, Color.black),
            ["Crate"] = (new Color(0.55f, 0.37f, 0.18f), 0f, 0.25f, Color.black),
            ["IronOre"] = (new Color(0.3f, 0.35f, 0.4f), 0.7f, 0.35f, Color.black),
            ["IronPlate"] = (new Color(0.66f, 0.68f, 0.72f), 0.9f, 0.7f, Color.black),
            ["Concrete"] = (new Color(0.11f, 0.11f, 0.115f), 0f, 0.35f, Color.black),
            ["LanePaint"] = (new Color(0.75f, 0.5f, 0.08f), 0f, 0.3f, Color.black),
            ["WallPanel"] = (new Color(0.07f, 0.075f, 0.085f), 0.5f, 0.35f, Color.black),
            ["Hazard"] = (new Color(0.92f, 0.62f, 0.05f), 0.1f, 0.35f, Color.black),
            ["FurnaceGlow"] = (Color.black, 0, 0.5f, new Color(1f, 0.36f, 0.06f) * 9f),
            ["MachineInner"] = (Color.black, 0, 0.5f, new Color(1f, 0.5f, 0.15f) * 3f),
            ["MachineWindow"] = (Color.black, 0, 0.8f, new Color(1f, 0.55f, 0.2f) * 2.2f),
            ["AmberLed"] = (Color.black, 0, 0.5f, new Color(1f, 0.55f, 0.1f) * 5f),
            ["GreenLed"] = (Color.black, 0, 0.5f, new Color(0.35f, 1f, 0.45f) * 4f),
            ["CyanLed"] = (Color.black, 0, 0.5f, new Color(0.3f, 0.8f, 1f) * 4f),
            ["RedLed"] = (Color.black, 0, 0.5f, new Color(1f, 0.15f, 0.06f) * 4f),
            ["LampTube"] = (Color.black, 0, 0.5f, new Color(1f, 0.8f, 0.55f) * 8f),
            ["WindowSky"] = (Color.black, 0, 0.5f, new Color(0.16f, 0.24f, 0.42f) * 1.1f),   // night sky behind the glazing
            ["ScreenBg"] = (new Color(0.01f, 0.02f, 0.025f), 0, 0.92f, new Color(0.03f, 0.08f, 0.09f)),
        };

        static Dictionary<string, object> exported;

        /// <summary>Base colour, metal, smoothness, emission and alpha of each material, written by Tools/art/menu_stage_t17.py.</summary>
        static Dictionary<string, object> Exported()
        {
            if (exported != null) return exported;
            var ta = Resources.Load<TextAsset>("MenuStage/menu_materials");
            exported = ta != null && Core.Json.Parse(ta.text) is Dictionary<string, object> d ? d : new Dictionary<string, object>();
            return exported;
        }

        static (Color color, float metal, float smooth, Color emit) Apply(Material m, object entry)
        {
            var e = (Dictionary<string, object>)entry;
            Color C(string k) { var l = (List<object>)e[k]; return new Color((float)(double)l[0], (float)(double)l[1], (float)(double)l[2]); }
            var lk = (C("color"), (float)(double)e["metal"], (float)(double)e["smooth"], C("emit"));
            float alpha = (float)(double)e["alpha"];
            m.SetColor("_BaseColor", new Color(lk.Item1.r, lk.Item1.g, lk.Item1.b, alpha)); m.SetFloat("_Metallic", lk.Item2); m.SetFloat("_Smoothness", lk.Item3);
            if (lk.Item4.maxColorComponent > 0) { m.EnableKeyword("_EMISSION"); m.SetColor("_EmissionColor", lk.Item4); m.globalIlluminationFlags = MaterialGlobalIlluminationFlags.RealtimeEmissive; }
            if (alpha < 0.99f)
            {   // glass and mesh fences: URP Lit transparent
                m.SetFloat("_Surface", 1); m.SetFloat("_Blend", 0); m.SetFloat("_ZWrite", 0);
                m.SetFloat("_SrcBlend", (float)BlendMode.SrcAlpha); m.SetFloat("_DstBlend", (float)BlendMode.OneMinusSrcAlpha);
                m.EnableKeyword("_SURFACE_TYPE_TRANSPARENT"); m.renderQueue = (int)RenderQueue.Transparent;
            }
            if (e.TryGetValue("albedo", out var alb) && Resources.Load<Texture2D>("MenuStage/" + (string)alb) is Texture2D at)
            {   // Poly Haven surface (T19): own colour x texture / its mean, at the real tile size (box UVs are metres)
                float tile = (float)(double)e["tile"], mean = e.TryGetValue("mean", out var mv) ? (float)(double)mv : 0.5f;
                var c = lk.Item1 / Mathf.Max(0.05f, mean);
                m.SetTexture("_BaseMap", at); m.SetColor("_BaseColor", new Color(Mathf.Min(c.r, 1.5f), Mathf.Min(c.g, 1.5f), Mathf.Min(c.b, 1.5f), alpha));
                m.SetTextureScale("_BaseMap", new Vector2(1 / tile, 1 / tile));
                if (e.TryGetValue("normal", out var nrm) && Resources.Load<Texture2D>("MenuStage/" + (string)nrm) is Texture2D nt)
                {
                    m.SetTexture("_BumpMap", nt); m.EnableKeyword("_NORMALMAP");
                    m.SetFloat("_BumpScale", e.TryGetValue("nstr", out var ns) ? (float)(double)ns : 1f);
                }
            }
            if (e.TryGetValue("tex", out var tex) && Resources.Load<Texture2D>("MenuStage/" + (string)tex) is Texture2D t)
            {   // weathering baked in Blender (bake_floor): the box UVs are metres, so scale and offset map the baked square
                float size = (float)(double)e["size"];
                t.wrapMode = TextureWrapMode.Repeat;   // outside the baked square the weathering tiles: Clamp left a visible darker rectangle
                m.SetTexture("_BaseMap", t); m.SetColor("_BaseColor", Color.white);
                m.SetTextureScale("_BaseMap", new Vector2(1 / size, 1 / size));
                m.SetTextureOffset("_BaseMap", new Vector2(-(float)(double)e["x0"] / size, -(float)(double)e["y0"] / size));
            }
            return lk;
        }

        void Materials()
        {
            var done = new Dictionary<Material, Material>();
            foreach (var r in root.GetComponentsInChildren<Renderer>(true))
            {
                var mats = r.sharedMaterials;
                for (int i = 0; i < mats.Length; i++)
                {
                    var src = mats[i];
                    if (src == null) continue;
                    if (!done.TryGetValue(src, out var m))
                    {
                        m = new Material(src) { name = src.name };
                        string key = src.name.StartsWith("FireBrick") ? "FireBrick" : src.name;
                        if (Look.TryGetValue(key, out var lk))
                        {
                            m.SetColor("_BaseColor", lk.color); m.SetFloat("_Metallic", lk.metal); m.SetFloat("_Smoothness", lk.smooth);
                            if (lk.emit.maxColorComponent > 0) { m.EnableKeyword("_EMISSION"); m.SetColor("_EmissionColor", lk.emit * 2f); m.globalIlluminationFlags = MaterialGlobalIlluminationFlags.RealtimeEmissive; }
                        }
                        else if (key == "FireBrick") { m.SetColor("_BaseColor", new Color(0.3f, 0.12f, 0.07f)); m.SetFloat("_Metallic", 0); m.SetFloat("_Smoothness", 0.2f); }
                        else if (Exported().TryGetValue(key, out var ex)) lk = Apply(m, ex);   // the factory's own materials (menu_materials.json)
                        if (lk.emit.maxColorComponent <= 0 && key != "ScreenBg" && m.GetTexture("_BaseMap") == null)   // worn surfaces: grime in the base map (unless a bake already is)
                        {
                            m.SetTexture("_BaseMap", Grime());
                            m.SetTextureScale("_BaseMap", new Vector2(0.35f, 0.35f));
                        }
                        done[src] = m;
                    }
                    mats[i] = m;
                }
                r.sharedMaterials = mats;
                r.shadowCastingMode = ShadowCastingMode.On;
            }
        }

        // ---------------------------------------------------------------- lights
        void Lights()
        {
            foreach (var l in root.GetComponentsInChildren<Light>(true))
            {
                l.cullingMask = 1 << Layer;
                string n = l.name;
                l.shadows = LightShadows.None;
                if (n.StartsWith("LampLight")) { l.type = LightType.Spot; l.intensity = 30; l.range = 19; l.spotAngle = 82; l.innerSpotAngle = 34; l.color = Night.Led; }   // cool LED high bays: orange stays the signal colour
                else if (n.StartsWith("WindowShaft")) { l.type = LightType.Spot; l.intensity = 16; l.range = 90; l.spotAngle = 32; l.innerSpotAngle = 10; l.color = new Color(0.5f, 0.62f, 1f); }   // night shift: moonlight, not daylight
                else if (n.EndsWith("Fire")) { l.type = LightType.Point; l.intensity = 9; l.range = 9; l.color = new Color(1f, 0.42f, 0.1f); fires.Add((l, 9, n.GetHashCode() % 100)); }
                else if (n.StartsWith("TermKeyLight")) { l.intensity = 16; l.range = 9; l.spotAngle = 60; l.color = new Color(1f, 0.75f, 0.5f); l.shadows = LightShadows.Soft; }
                else if (n.StartsWith("EmblemLight")) { l.intensity = 90; l.range = 18; l.spotAngle = 58; l.color = new Color(1f, 0.72f, 0.45f); }
                else if (n.StartsWith("CraneSweep")) { l.intensity = 30; l.range = 22; l.spotAngle = 34; l.color = new Color(1f, 0.5f, 0.12f); }
                else if (n.StartsWith("HeroKey")) { l.type = LightType.Spot; l.intensity = 30; l.range = 18; l.spotAngle = 50; l.shadows = LightShadows.Soft; }
                else if (n.StartsWith("BackGlow")) { l.type = LightType.Point; l.intensity = 14; l.range = 28; l.color = new Color(1f, 0.48f, 0.18f); }
                else if (n.StartsWith("HeroBack")) { l.type = LightType.Point; l.intensity = 6; l.range = 12; l.color = new Color(0.55f, 0.68f, 1f); }
                else if (n.StartsWith("Fill")) { l.type = LightType.Point; l.intensity = 3; l.range = 25; l.color = new Color(0.45f, 0.6f, 1f); }
                else if (n.EndsWith("BeaconL")) { l.intensity = 2; l.range = 3; }
                else { l.intensity = Mathf.Min(l.intensity, 10); l.range = Mathf.Max(l.range, 8); }
            }
            int shadows = 0;   // the lamps nearest the camera cast soft shadows
            foreach (var l in root.GetComponentsInChildren<Light>(true))
                if (l.name.StartsWith("LampLight") && l.transform.localPosition.z > -20 && shadows++ < 4) l.shadows = LightShadows.Soft;
            // a cool key from above (moonlight through the roof lights) gives every shape a readable top
            var sun = new GameObject("Menu Key").AddComponent<Light>();
            sun.transform.SetParent(transform, false);
            sun.type = LightType.Directional; sun.color = Night.Key; sun.intensity = 0.35f;
            sun.transform.rotation = Quaternion.Euler(58, 150, 0); sun.cullingMask = 1 << Layer; sun.shadows = LightShadows.None;   // its shadow map ended in a visible line across the floor and cost ~a third of the frame; the lamp spots cast the scenery shadows
            sun.gameObject.layer = Layer;
            oldAmbient = RenderSettings.ambientMode; oldSky = RenderSettings.ambientSkyColor; oldEquator = RenderSettings.ambientEquatorColor; oldGround = RenderSettings.ambientGroundColor;
            oldFog = RenderSettings.fog; oldFogColor = RenderSettings.fogColor; oldFogDensity = RenderSettings.fogDensity; oldFogMode = RenderSettings.fogMode;
            RenderSettings.ambientMode = AmbientMode.Trilight;
            RenderSettings.ambientSkyColor = Night.AmbientSky;   // gradient: cool sky, neutral equator, dark warm ground keeps shadow sides alive
            RenderSettings.ambientEquatorColor = Night.AmbientEquator;
            RenderSettings.ambientGroundColor = Night.AmbientGround;
            RenderSettings.fog = true; RenderSettings.fogMode = FogMode.Exponential;
            RenderSettings.fogColor = Night.Fog; RenderSettings.fogDensity = 0.016f;   // fog tinted from the shadow value
            Shafts();
            // anisotropic filtering keeps the tiled floor and gratings from shimmering; MSAA was tried and cost too much (1.3M tris), FXAA stays
            oldAniso = QualitySettings.anisotropicFiltering; QualitySettings.anisotropicFiltering = AnisotropicFiltering.ForceEnable;
        }

        /// <summary>Soft additive cones under the spot lights: the haze a volumetric renderer would show.</summary>
        void Shafts()
        {
            var shader = Resources.Load<Shader>("MenuStage/LightShaft");
            if (shader == null) return;
            foreach (var l in root.GetComponentsInChildren<Light>(true))
            {
                if (l.type != LightType.Spot) continue;
                bool window = l.name.StartsWith("WindowShaft"), lamp = l.name.StartsWith("LampLight");
                if (!window && !lamp && !l.name.StartsWith("EmblemLight")) continue;
                var dir = l.transform.forward;
                float len = l.range * (window ? 0.75f : 0.62f);
                if (dir.y < -0.05f) len = Mathf.Min(len, (l.transform.position.y - transform.position.y) / -dir.y);
                float r1 = len * Mathf.Tan(l.spotAngle * 0.5f * Mathf.Deg2Rad) * (window ? 0.9f : 0.7f);
                var go = new GameObject("Shaft " + l.name) { layer = Layer };
                go.transform.SetParent(transform, false);
                go.transform.position = l.transform.position;
                go.transform.rotation = Quaternion.LookRotation(dir);
                go.AddComponent<MeshFilter>().sharedMesh = Cone(window ? 0.9f : 0.8f, r1, len);
                var m = new Material(shader);
                m.SetColor("_Color", l.color);
                m.SetFloat("_Intensity", window ? 0.035f : 0.07f);   // night: faint moonlight haze, the lamp cones carry the scene
                var mr = go.AddComponent<MeshRenderer>(); mr.sharedMaterial = m; mr.shadowCastingMode = ShadowCastingMode.Off;
            }
        }

        static Mesh Cone(float r0, float r1, float len)
        {
            const int N = 28;
            var v = new Vector3[N * 2]; var c = new Color[N * 2]; var nrm = new Vector3[N * 2]; var tri = new int[N * 6];
            for (int i = 0; i < N; i++)
            {
                float a = i / (float)N * Mathf.PI * 2; var ring = new Vector3(Mathf.Cos(a), Mathf.Sin(a), 0);
                v[i] = ring * r0; v[i + N] = ring * r1 + Vector3.forward * len;
                nrm[i] = nrm[i + N] = ring;
                c[i] = new Color(1, 1, 1, 1); c[i + N] = new Color(1, 1, 1, 0.08f);
                int j = (i + 1) % N, t = i * 6;
                tri[t] = i; tri[t + 1] = j; tri[t + 2] = i + N; tri[t + 3] = j; tri[t + 4] = j + N; tri[t + 5] = i + N;
            }
            var m = new Mesh { vertices = v, colors = c, normals = nrm, triangles = tri };
            m.RecalculateBounds();
            return m;
        }

        // ---------------------------------------------------------------- markers: camera poses and the terminal glass
        void Markers()
        {
            Vector3 P(string n) { var t = Find(root.transform, "Mark_" + n); if (t == null) throw new Exception("menu stage: no marker " + n); return t.position; }
            overPos = P("Cam_Overview"); overLook = P("Cam_Overview_Look");
            screen[0] = P("Screen_TL"); screen[1] = P("Screen_TR"); screen[2] = P("Screen_BR"); screen[3] = P("Screen_BL");
            screenCenter = (screen[0] + screen[1] + screen[2] + screen[3]) / 4;
            screenNormal = Vector3.Cross(screen[1] - screen[0], screen[3] - screen[0]).normalized;
            if (Vector3.Dot(screenNormal, overPos - screenCenter) < 0) screenNormal = -screenNormal;   // facing the viewer
            termLook = screenCenter;
        }

        /// <summary>Camera distance and field of view that fit the glass to the window (a little margin), at any aspect.</summary>
        void FitTerminal()
        {
            float w = (screen[1] - screen[0]).magnitude, h = (screen[3] - screen[0]).magnitude;
            float aspect = Mathf.Max(0.5f, cam.aspect);
            const float margin = 1.17f;   // a little of the bezel stays in view
            float halfV = Mathf.Max(h * margin / 2, w * margin / 2 / aspect);
            termFov = 30;
            float dist = halfV / Mathf.Tan(termFov * 0.5f * Mathf.Deg2Rad);
            termPos = screenCenter + screenNormal * dist;
        }

        // ---------------------------------------------------------------- moving parts
        void Animated()
        {
            foreach (var t in root.GetComponentsInChildren<Transform>(true))
            {
                if (t.name.EndsWith("Fan")) spinners.Add((t, 140));
                else if (t.name.EndsWith("RingPivot")) spinners.Add((t, 50));
                else if (t.name == "CraneSweepPivot") spinners.Add((t, 120));
                var r = t.GetComponent<Renderer>();
                if (r != null && (t.name.EndsWith("Beacon") || t.name.StartsWith("Blink_")))
                    blinkers.Add((r, t.name.StartsWith("Blink_") ? 0.6f + (t.name.GetHashCode() & 7) * 0.17f : 1f, (t.name.GetHashCode() & 255) / 255f));
            }
            trolley = Find(root.transform, "Trolley");
            var ca = Find(root.transform, "Mark_Crane_A"); var cb = Find(root.transform, "Mark_Crane_B");
            if (trolley != null && ca != null && cb != null)
            {   // the trolley travels the span between the two marks, around where it was modelled
                var mid = (ca.position + cb.position) / 2;
                trolleyA = trolley.position + (ca.position - mid); trolleyB = trolley.position + (cb.position - mid);
            }
            else trolley = null;
            foreach (var t in root.GetComponentsInChildren<Transform>(true))
            {
                if (!t.name.StartsWith("Shuttle_") || !t.TryGetComponent<Renderer>(out var r)) continue;
                var ext = r.bounds.extents;   // they drive along their long side
                var axis = ext.x >= ext.z ? Vector3.right : Vector3.forward;
                shuttles.Add((t, t.position, axis, (t.name.GetHashCode() & 255) / 255f, t.rotation));
            }

            factory = new MenuFactory(this, root.transform);   // belts, arms, machine cycles, vibration, particles
        }

        // ---------------------------------------------------------------- the terminal's own screen (idle: the program running)
        static readonly string[] Code =
        {
            "// line 2: smelt what the drills send", "while (true) {", "  const ore = belt.take();", "  if (ore) furnace.insert(ore);",
            "  if (furnace.done()) arm.place(\"out\");", "  hud.set(\"rate\", furnace.rate());", "  sleep(1);", "}",
        };

        void Terminal()
        {
            var right = (screen[1] - screen[0]).normalized; var down = (screen[3] - screen[0]).normalized;
            float w = (screen[1] - screen[0]).magnitude, h = (screen[3] - screen[0]).magnitude;
            var rot = Quaternion.LookRotation(-screenNormal, -down);
            var font = Font.CreateDynamicFontFromOSFont(new[] { "Consolas", "Cascadia Mono", "Courier New" }, 64);
            codeLines = new TextMesh[Code.Length];
            for (int i = 0; i < Code.Length; i++)
            {
                var go = new GameObject("TerminalCode"); go.layer = Layer;
                go.transform.SetParent(transform, false);
                go.transform.position = screen[0] + right * (w * 0.06f) + down * (h * (0.1f + i * 0.085f)) + screenNormal * 0.004f;
                go.transform.rotation = rot;
                var tm = go.AddComponent<TextMesh>();
                tm.font = font; tm.fontSize = 64; tm.characterSize = h * 0.0075f; tm.anchor = TextAnchor.UpperLeft;
                tm.text = Code[i];
                tm.color = i == 0 ? new Color(0.45f, 0.75f, 0.8f) : new Color(1f, 0.68f, 0.28f);
                go.GetComponent<MeshRenderer>().sharedMaterial = font.material;
                codeLines[i] = tm;
            }
            var cgo = new GameObject("TerminalCursor"); cgo.layer = Layer; cgo.transform.SetParent(transform, false);
            cgo.transform.position = screen[0] + right * (w * 0.06f) + down * (h * (0.1f + Code.Length * 0.085f)) + screenNormal * 0.004f;
            cgo.transform.rotation = rot;
            cursor = cgo.AddComponent<TextMesh>(); cursor.font = font; cursor.fontSize = 64; cursor.characterSize = h * 0.0075f; cursor.anchor = TextAnchor.UpperLeft;
            cursor.text = "_"; cursor.color = new Color(1f, 0.7f, 0.3f);
            cgo.GetComponent<MeshRenderer>().sharedMaterial = font.material;
        }

        // ---------------------------------------------------------------- camera and post-processing
        void CameraAndPost()
        {
            worldCam = Camera.main;
            if (worldCam != null) { worldMask = worldCam.cullingMask; worldCam.cullingMask &= ~(1 << Layer); }
            var cgo = new GameObject("Menu Camera") { layer = Layer };
            cgo.transform.SetParent(transform, false);
            cam = cgo.AddComponent<Camera>();
            cam.cullingMask = 1 << Layer;
            cam.clearFlags = CameraClearFlags.SolidColor; cam.backgroundColor = new Color(0.02f, 0.02f, 0.025f);
            cam.nearClipPlane = 0.05f; cam.farClipPlane = 200; cam.fieldOfView = overFov;
            cam.depth = (worldCam != null ? worldCam.depth : 0) + 10;
            cam.allowHDR = true;
            var data = cam.GetUniversalAdditionalCameraData();
            data.SetRenderer(RendererIndex);
            data.renderPostProcessing = true;
            data.antialiasing = AntialiasingMode.FastApproximateAntialiasing;   // SMAA has no resources in this renderer: it turns the screen cyan
            data.volumeLayerMask = 1 << Layer;
            data.renderShadows = true;

            var vgo = new GameObject("Menu Post") { layer = Layer };
            vgo.transform.SetParent(transform, false);
            var vol = vgo.AddComponent<Volume>();
            vol.isGlobal = true; vol.priority = 10;
            var profile = ScriptableObject.CreateInstance<VolumeProfile>();
            var bloom = profile.Add<Bloom>(true); bloom.threshold.Override(0.8f); bloom.intensity.Override(2.2f); bloom.scatter.Override(0.9f);   // wide soft halo round every light: thin emissive slits read as lamps, not as lines
            var tone = profile.Add<Tonemapping>(true); tone.mode.Override(TonemappingMode.ACES);
            var ca = profile.Add<ColorAdjustments>(true); ca.postExposure.Override(0.75f); ca.contrast.Override(12f); ca.saturation.Override(-5f);
            var vig = profile.Add<Vignette>(true); vig.intensity.Override(0.3f); vig.smoothness.Override(0.5f);
            var smh = profile.Add<ShadowsMidtonesHighlights>(true); smh.shadows.Override(new Vector4(0.95f, 0.98f, 1.08f, 0)); smh.highlights.Override(new Vector4(1f, 1f, 1f, 0));
            var wb = profile.Add<WhiteBalance>(true); wb.temperature.Override(-8f);
            vol.sharedProfile = profile;
            Place(0);
        }

        // ---------------------------------------------------------------- per frame
        static float Ease(float t) => t < 0.5f ? 4 * t * t * t : 1 - Mathf.Pow(-2 * t + 2, 3) / 2;   // cubic in-out

        void Place(float k)
        {
            FitTerminal();
            float e = Ease(k);
            // one eased curve drives both position and orientation (a gentle rise in the middle), so the flight never
            // changes direction; the idle drift fades out with the same curve instead of snapping off when the flight starts
            var mid = Vector3.Lerp(overPos, termPos, 0.5f) + Vector3.up * 0.35f;
            var pos = Vector3.Lerp(Vector3.Lerp(overPos, mid, e), Vector3.Lerp(mid, termPos, e), e);
            var rot = Quaternion.Slerp(Quaternion.LookRotation(overLook - overPos, Vector3.up), Quaternion.LookRotation(termLook - termPos, Vector3.up), e);
            float ut = Time.unscaledTime;   // idle drift: slow, organic (Perlin), a little parallax; it fades out with the flight
            var breathe = ready && Ui.Animate ? new Vector3((Mathf.PerlinNoise(ut * 0.045f, 1.3f) - 0.5f) * 0.6f, (Mathf.PerlinNoise(ut * 0.038f, 7.1f) - 0.5f) * 0.22f, (Mathf.PerlinNoise(ut * 0.031f, 3.7f) - 0.5f) * 0.4f) * (1 - e) : Vector3.zero;
            cam.transform.position = pos + breathe;
            cam.transform.rotation = rot;
            cam.fieldOfView = Mathf.Lerp(overFov, termFov, e);
        }

        public bool AtTerminal => travel >= 1f && target >= 1f;
        public bool AtOverview => travel <= 0f && target <= 0f;
        public bool Moving => !Mathf.Approximately(travel, target);
        /// <summary>0 at the overview, 1 at the terminal (eased).</summary>
        public float Progress => Ease(travel);

        public void GoTerminal(Action onArrive) { target = 1; arrived = onArrive; if (!Ui.Animate) travel = 0.999f; }
        public void GoOverview(Action onArrive = null) { target = 0; arrived = onArrive; if (!Ui.Animate) travel = 0.001f; }

        void Update()
        {
            if (!ready) return;
            float dt = Mathf.Min(Time.unscaledDeltaTime, 0.05f), t = Time.unscaledTime;
            if (!Mathf.Approximately(travel, target))
            {
                travel = Mathf.MoveTowards(travel, target, dt / travelTime);
                if (Mathf.Approximately(travel, target)) { var a = arrived; arrived = null; a?.Invoke(); }
            }
            Place(travel);
            bool motion = Ui.Animate;
            foreach (var (tr, speed) in spinners) if (motion) tr.Rotate(Vector3.up, speed * dt, Space.World);
            foreach (var (r, period, phase) in blinkers) if (r != null) r.enabled = !motion || Mathf.Repeat(t / period + phase, 1f) < 0.55f;
            foreach (var (l, baseI, seed) in fires)
            {
                if (l.name.Contains("Warn"))   // warning beacons sweep like a rotating lamp: a sharp flash once a turn
                    l.intensity = baseI * (motion ? 0.12f + 1.6f * Mathf.Pow(Mathf.Max(0, Mathf.Sin(t * 5.6f + seed)), 6) : 1f);
                else l.intensity = baseI * (motion ? 0.7f + 0.3f * Mathf.PerlinNoise(t * 6f, seed) : 1f);
            }
            if (trolley != null && motion) trolley.position = Vector3.Lerp(trolleyA, trolleyB, 0.5f - 0.5f * Mathf.Cos(t * 0.35f));
            if (motion) foreach (var (tr, home, axis, seed, homeRot) in shuttles)
                {   // drive A -> B, stop, turn on the spot (AGVs) or reverse (forklift), drive back: minimum-jerk on every move
                    bool fork = tr.name.EndsWith("Fork");
                    float k = Mathf.Repeat(t / 44f + seed, 1f), s, turn;   // 14 m in ~16.7 s: peak ~1.5 m/s, like a real AGV
                    if (k < 0.06f) { s = 0; turn = 180 + 180 * MenuFactory.Quintic((k + 0.06f) / 0.12f); }
                    else if (k < 0.44f) { s = MenuFactory.Quintic((k - 0.06f) / 0.38f); turn = 0; }
                    else if (k < 0.56f) { s = 1; turn = 180 * MenuFactory.Quintic((k - 0.44f) / 0.12f); }
                    else if (k < 0.94f) { s = 1 - MenuFactory.Quintic((k - 0.56f) / 0.38f); turn = 180; }
                    else { s = 0; turn = 180 + 180 * MenuFactory.Quintic((k - 0.94f) / 0.12f); }
                    tr.position = home + axis * (s * 2f - 1f) * (fork ? 3f : 7f);   // the forklift only shunts near the dock
                    tr.rotation = fork ? homeRot : Quaternion.AngleAxis(turn, Vector3.up) * homeRot;
                }
            factory?.Tick(dt, t, motion);
            if (cursor != null)
            {   // the line's live counters and a blinking cursor; the text is rebuilt only when it changes
                string status = factory?.Status ?? ""; bool on = !motion || Mathf.Repeat(t, 1.1f) < 0.6f;
                if (!ReferenceEquals(status, cursorStatus) || on != cursorOn) { cursorStatus = status; cursorOn = on; cursor.text = status + (on ? " _" : ""); }
                cursor.gameObject.SetActive(true);
            }
            if (codeLines != null) foreach (var c in codeLines) c.gameObject.SetActive(travel < 0.85f);   // the menu screen takes over the glass
            if (cursor != null && travel >= 0.85f) cursor.gameObject.SetActive(false);
        }

        // ---------------------------------------------------------------- the terminal glass on screen
        /// <summary>The terminal glass in IMGUI coordinates (scaled by UiGui), for drawing menu screens "on" it.</summary>
        public Rect ScreenRect()
        {
            float x0 = float.MaxValue, y0 = float.MaxValue, x1 = float.MinValue, y1 = float.MinValue;
            foreach (var p in screen)
            {
                var s = cam.WorldToScreenPoint(p);
                float gx = s.x / UiGui.S, gy = (Screen.height - s.y) / UiGui.S;
                x0 = Mathf.Min(x0, gx); y0 = Mathf.Min(y0, gy); x1 = Mathf.Max(x1, gx); y1 = Mathf.Max(y1, gy);
            }
            return Rect.MinMaxRect(x0, y0, x1, y1);
        }
    }
}

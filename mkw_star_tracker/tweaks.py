"""What to change so Mario Kart Wii runs better in Dolphin: only settings known to be safe
for this game (Dolphin's wiki and its own game settings), as changes to the game's own
settings file. Pure: from what's in effect, the live title, the platform and recent speeds.
"""
from __future__ import annotations

import sys
from pathlib import Path

FORCE_30 = "$Force 30 FPS"


def recommend(eff: dict, live: dict, speeds: list[dict], platform: str = sys.platform,
              hyprland: bool = False) -> dict:
    """{'changes': [...], 'ok': [...], 'system': [...]}; each change carries the exact
    settings it writes, so the API only ever applies these."""
    changes, ok = [], []
    slow = [s for s in speeds if s.get("avg", 100) < 97 or s.get("slow_share", 0) > 5]

    dual = live.get("dual_core") if live else None
    if dual is None:
        dual = eff.get("Core.CPUThread", "False") == "True"
    _item(changes, ok, not dual, "dual_core", "Dual Core",
          "Single core" if not dual else "On", "On", "big",
          "Splits Dolphin's work over two CPU cores. Since Dolphin 2509 it's off by default; on most "
          "PCs it's the single biggest speed-up. Mario Kart Wii has no known problems with it.",
          {("Core", "CPUThread"): "True"})

    mode = eff.get("Video_Settings.ShaderCompilationMode", "0")
    _item(changes, ok, mode in ("0", "1"), "shaders", "Shader compilation",
          {"0": "Synchronous", "1": "Ubershaders"}.get(mode, "Asynchronous"), "Asynchronous, prepared at start", "big",
          "Stops the stutter at the start of a race and in the camera fly-over, when new effects "
          "first appear. Shaders are prepared before the game starts.",
          {("Video_Settings", "ShaderCompilationMode"): "2", ("Video_Settings", "WaitForShadersBeforeStarting"): "True"})

    backend = live.get("backend") if live else None
    is_gl = (backend == "OpenGL") if backend else eff.get("Core.GFXBackend") == "OGL"
    to = "Vulkan" if platform != "win32" else "Direct3D 11"
    _item(changes, ok, is_gl, "backend", "Graphics backend", backend or "OpenGL" if is_gl else (backend or "–"), to, "medium",
          ("Vulkan is usually faster than OpenGL on Linux." if platform != "win32" else
           "Direct3D 11 is the safe fast choice on Windows (use Vulkan instead on NVIDIA or AMD if you prefer)."),
          {("Core", "GFXBackend"): "Vulkan" if platform != "win32" else "D3D"})

    res = int(eff.get("Video_Settings.InternalResolution", "1") or 1)
    if (res == 0 or res > 1) and slow:   # 0 is Dolphin's "Auto (window size)": often 3x or more
        changes.append(_change("resolution", "Internal resolution",
                               "Auto (as big as the window)" if res == 0 else f"{res}x native", "1x native", "big",
                               "Your races slow down, and drawing the game above the Wii's own size is the heaviest "
                               "thing Dolphin does: each step up is several times the work for your graphics chip.",
                               {("Video_Settings", "InternalResolution"): "1"}))

    if res == 1 and speeds and all(s.get("avg", 100) >= 97 for s in speeds):   # about full speed at native: room to make it sharp
        changes.append(_change("sharpness", "Picture sharpness", "1x native (the Wii's 640×528, stretched)",
                               "2x native, sharper textures at an angle", "looks",
                               "At 1x Dolphin draws the game at the Wii's own size and stretches it to your screen, "
                               "so the 3D is blurry and HD texture packs can't show their detail. 2x is twice as sharp. "
                               "Off unless you tick it: it costs your graphics chip about four times the work, which many laptops can't keep up with. "
                               "If Game speed drops after this, Undo puts it back.",
                               {("Video_Settings", "InternalResolution"): "2",
                                ("Video_Enhancements", "MaxAnisotropy"): "2"}))

    if platform == "win32":
        borderless = eff.get("Video_Settings.BorderlessFullscreen", "False") == "True"
        _item(changes, ok, not borderless, "borderless", "Fullscreen the overlay can draw over",
              "Exclusive" if not borderless else "Borderless", "Borderless", "big",
              "Dolphin's normal fullscreen on Windows takes the whole screen for itself, so no other "
              "window can show on top: the overlay disappears. Borderless fullscreen looks the same "
              "and lets it through. (Pressing Play in Star Tracker already starts Dolphin this way.)",
              {("Video_Settings", "BorderlessFullscreen"): "True"})

    force30 = eff.get("Gecko.Force30") == "True"
    if force30:
        ok.append({"id": "force30", "title": "Force 30 FPS cheat", "now": "On"})
    elif len(slow) >= 2 and not changes:
        changes.append(_change("force30", "Force 30 FPS (last resort)", "60 FPS", "30 FPS", "big",
                               "Halves the work, so the game keeps full speed even on a slow PC, but it looks "
                               "less smooth. Only if the game still slows down with everything else done.",
                               {("Core", "EnableCheats"): "True"}, lines={"Gecko_Enabled": [FORCE_30]}))

    return {"changes": changes, "ok": ok, "system": system_advice(platform, hyprland)}


def _item(changes, ok, needed, id_, title, now, to, impact, why, sets) -> None:
    if needed:
        changes.append(_change(id_, title, now, to, impact, why, sets))
    else:
        ok.append({"id": id_, "title": title, "now": now})


def _change(id_, title, now, to, impact, why, sets, lines=None) -> dict:
    return {"id": id_, "title": title, "now": now, "to": to, "impact": impact, "why": why,
            "sets": sets, "lines": lines or {}}


def public(rec: dict) -> dict:
    """For the page: without the raw settings."""
    strip = lambda c: {k: v for k, v in c.items() if k not in ("sets", "lines")}  # noqa: E731
    return {"changes": [strip(c) for c in rec["changes"]], "ok": rec["ok"], "system": rec["system"]}


def system_advice(platform: str, hyprland: bool) -> list[dict]:
    out = [{"title": "Plug in, and use the performance power mode",
            "text": "On battery or in a power-saving mode the CPU slows down, and Dolphin needs every bit of "
                    "single-core speed."}]
    if platform == "win32":
        out += [
            {"title": "Use the fast graphics chip for Dolphin",
             "text": "Settings → System → Display → Graphics → Dolphin → High performance. Laptops often run "
                     "Dolphin on the slower built-in chip.", "open": "ms-settings:display-advancedgraphics"},
            {"title": "Game Mode on", "text": "Settings → Gaming → Game Mode.", "open": "ms-settings:gaming-gamemode"},
        ]
    else:
        out.append({"title": "Start Dolphin with gamemode",
                    "text": "If Feral's gamemode is installed, it raises the CPU to full speed while you play.",
                    "copy": "gamemoderun dolphin-emu"})
        if hyprland:
            lua = (Path.home() / ".config" / "hypr" / "hyprland.lua").exists()
            out.append({"title": "Hyprland: draw Dolphin solid, without blur",
                        "text": "Many Hyprland setups make every window slightly see-through and blur what's behind "
                                "it. Around the game that's work on every frame. Make Dolphin opaque (and allow "
                                "immediate presentation) with this rule in your Hyprland config:",
                        "copy": ('hl.window_rule({ match = { class = "dolphin-emu" }, opaque = true, immediate = true })'
                                 if lua else "windowrule = match:class dolphin-emu, opaque yes, immediate yes")})
    return out

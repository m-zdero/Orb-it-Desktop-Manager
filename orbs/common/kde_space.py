"""KDE's own settings for the desktop, for Orb-it's K-space page: what each is now, and saving them.

  settings()      ([{"key", "tab", "group", "name", …}], {key: value}): the ones this Plasma has, and what they are
  save(changes)   writes them where KDE keeps them, a copy of each file first, and tells KWin

Wallpaper, colours, fonts, rules for apps, screens and the like are kde_more's. Most of the rest are in KDE's own
settings files (kwinrc, breezerc, kcminputrc, kxkbrc, kdeglobals, ksmserverrc), written with kwriteconfig6, as System
Settings does. Mice, touchpads and the number of virtual desktops are asked of KWin itself,
which keeps them. Nothing changes until it's saved."""
import json
import os
import re
import shutil
import subprocess
import time

import screens_guard as GUARD

HOME = os.path.expanduser("~")
CONF = os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config")
SEEN = os.path.join(CONF, "orbs", "kspace.json")
WHO = "KDE"
TRIES = False                                      # (KDE has no trying: a change is only made when it's saved)
KWIN = "org.kde.KWin"

TABS = [["look", "Look", ""], ["motion", "Motion", ""], ["windows", "Windows", ""], ["rules", "App rules", ""], ["spaces", "Workspaces", ""],
        ["screens", "Screens", ""], ["input", "Keyboard & mouse", ""], ["start", "Startup", ""]]
CLICK = [["Nothing", "Nothing"], ["Raise it", "Raise"], ["Lower it", "Lower"], ["Its menu", "Operations menu"],
         ["Raise or lower", "Toggle raise and lower"], ["Focus and raise", "Activate and raise"], ["Focus and lower", "Activate and lower"],
         ["Minimize", "Minimize"], ["Close", "Close"]]
DRAG = [["Nothing", "Nothing"], ["Move it", "Activate, raise and move"], ["Resize it", "Activate, raise and resize"],
        ["Raise or lower", "Toggle raise and lower"], ["Its menu", "Operations menu"], ["Minimize", "Minimize"], ["Close", "Close"],
        ["More see-through", "Decrease opacity"], ["Less see-through", "Increase opacity"]]
WHEEL = [["Nothing", "Nothing"], ["Raise or lower", "Raise/Lower"], ["Maximize or restore", "Maximize/Restore"],
         ["Keep above or below", "Above/Below"], ["Change workspace", "Previous/Next Desktop"], ["Change transparency", "Change Opacity"]]
TITLE = [["Nothing", "Nothing"], ["Maximize", "Maximize"], ["Fill the height", "Maximize (vertical only)"], ["Fill the width", "Maximize (horizontal only)"],
         ["Minimize", "Minimize"], ["Lower it", "Lower"], ["Close", "Close"], ["Show on every workspace", "OnAllDesktops"]]


def _s(tab, group, name, file, sect, key, kind, d, everyday=False, **kw):
    return {"key": f"{file}/{sect}/{key}", "tab": tab, "group": group, "name": name, "file": file, "sect": sect, "k": key,
            "kind": kind, "d": d, **({"everyday": True} if everyday else {}), **kw}


def _fx(tab, group, name, effect, d, everyday=False, **kw):
    """An effect of KWin's, on or off."""
    return {**_s(tab, group, name, "kwinrc", "Plugins", effect + "Enabled", "Bool", d, everyday, **kw), "effect": effect}


def _dev(group, name, kind_of, prop, kind, everyday=False, **kw):
    """A setting of every mouse, or every touchpad (KWin keeps it for each)."""
    return {"key": f"device/{kind_of}/{prop}", "tab": "input", "group": group, "name": name, "dev": kind_of, "prop": prop,
            "kind": kind, "d": None, **({"everyday": True} if everyday else {}), **kw}


def _part(name):
    """The settings kde_more has for this (wallpaper, screens, …), here."""
    return {"part": name}


DECO, WIN = "org.kde.kdecoration2", "Windows"
ALL = [
    # ---------------- look
    _part("wallpaper"), _part("colours"),
    _s("look", "Borders and corners", "KDE picks the border width", "kwinrc", DECO, "BorderSizeAuto", "Bool", True, True),
    _s("look", "Borders and corners", "Border width", "kwinrc", DECO, "BorderSize", "String", "Normal", True, sub="When KDE doesn't pick it",
       options=[["None", "None"], ["No sides", "NoSides"], ["Tiny", "Tiny"], ["Normal", "Normal"], ["Large", "Large"], ["Very large", "VeryLarge"],
                ["Huge", "Huge"], ["Very huge", "VeryHuge"], ["Oversized", "Oversized"]]),
    _s("look", "Borders and corners", "Rounded corners", "breezerc", "Common", "RoundedCorners", "Bool", True, True, sub="With the Breeze window style"),
    _s("look", "Borders and corners", "Outline around windows", "breezerc", "Common", "OutlineEnabled", "Bool", True, sub="With the Breeze window style"),
    _s("look", "Borders and corners", "Border on maximized windows", "breezerc", "Windeco", "DrawBorderOnMaximizedWindows", "Bool", False, sub="With the Breeze window style"),
    _s("look", "Title bars", "Title sits", "breezerc", "Windeco", "TitleAlignment", "String", "AlignCenterFullWidth", True, sub="With the Breeze window style",
       options=[["Left", "AlignLeft"], ["Centre", "AlignCenter"], ["Centre of the window", "AlignCenterFullWidth"], ["Right", "AlignRight"]]),
    _s("look", "Title bars", "Button size", "breezerc", "Windeco", "ButtonSize", "String", "ButtonDefault", True, sub="With the Breeze window style",
       options=[["Tiny", "ButtonTiny"], ["Small", "ButtonSmall"], ["Medium", "ButtonDefault"], ["Large", "ButtonLarge"], ["Very large", "ButtonVeryLarge"]]),
    _s("look", "Title bars", "No title bar when maximized", "kwinrc", WIN, "BorderlessMaximizedWindows", "Bool", False, True),
    _s("look", "Title bars", "Show what a button does", "kwinrc", DECO, "ShowToolTips", "Bool", True),
    _s("look", "Title bars", "Double-clicking the menu closes the window", "kwinrc", DECO, "CloseOnDoubleClickOnMenu", "Bool", False),
    _s("look", "Title bars", "Shade the title bar", "breezerc", "Windeco", "DrawBackgroundGradient", "Bool", False, sub="With the Breeze window style"),
    _fx("look", "Transparency and dimming", "See-through windows", "translucency", False, True),
    _s("look", "Transparency and dimming", "Other windows", "kwinrc", "Effect-translucency", "Inactive", "Int", 100, True, min=20, max=100, unit="%", sub="100% is solid", fx="translucency"),
    _s("look", "Transparency and dimming", "While moving or resizing", "kwinrc", "Effect-translucency", "MoveResize", "Int", 80, min=20, max=100, unit="%", fx="translucency"),
    _s("look", "Transparency and dimming", "Dialogs", "kwinrc", "Effect-translucency", "Dialogs", "Int", 100, min=20, max=100, unit="%", fx="translucency"),
    _s("look", "Transparency and dimming", "Menus", "kwinrc", "Effect-translucency", "Menus", "Int", 100, min=20, max=100, unit="%", fx="translucency"),
    _s("look", "Transparency and dimming", "Full-screen windows stay solid", "kwinrc", "Effect-translucency", "ExcludeFullScreen", "Bool", False, fx="translucency"),
    _fx("look", "Transparency and dimming", "Dim other windows", "diminactive", False, True),
    _s("look", "Transparency and dimming", "How much to dim", "kwinrc", "Effect-diminactive", "Strength", "Int", 25, True, min=5, max=90, unit="%", fx="diminactive"),
    _s("look", "Transparency and dimming", "Dim panels too", "kwinrc", "Effect-diminactive", "DimPanels", "Bool", False, fx="diminactive"),
    _s("look", "Transparency and dimming", "Dim the desktop too", "kwinrc", "Effect-diminactive", "DimDesktop", "Bool", False, fx="diminactive"),
    _fx("look", "Transparency and dimming", "Dim the window behind a dialog", "dialogparent", True),
    _fx("look", "Blur", "Blur behind see-through windows", "blur", True, True),
    _s("look", "Blur", "Strength", "kwinrc", "Effect-blur", "BlurStrength", "Int", 15, True, min=1, max=15, fx="blur"),
    _s("look", "Blur", "Grain", "kwinrc", "Effect-blur", "NoiseStrength", "Int", 5, min=0, max=14, fx="blur"),
    _s("look", "Shadow", "Size", "breezerc", "Common", "ShadowSize", "String", "ShadowLarge", True, sub="With the Breeze window style",
       options=[["None", "ShadowNone"], ["Small", "ShadowSmall"], ["Medium", "ShadowMedium"], ["Large", "ShadowLarge"], ["Very large", "ShadowVeryLarge"]]),
    _s("look", "Shadow", "Darkness", "breezerc", "Common", "ShadowStrength", "Int", 255, min=25, max=255, sub="With the Breeze window style"),
    _part("fonts"),
    # ---------------- motion
    _s("motion", "Animations", "Length", "kdeglobals", "KDE", "AnimationDurationFactor", "Float", 1.0, True, min=0, max=3, sub="0 is none, 1 is usual, higher is slower", unit="×"),
    _fx("motion", "Opening and closing windows", "Grow and shrink", "scale", True, True),
    _s("motion", "Opening and closing windows", "Growing takes", "kwinrc", "Effect-scale", "Duration", "Int", 0, min=0, max=1000, unit="ms", sub="0 is its usual: 200", fx="scale"),
    _s("motion", "Opening and closing windows", "Grow from", "kwinrc", "Effect-scale", "InScale", "Float", 0.8, min=0, max=1, sub="1 is full size", unit="×", fx="scale"),
    _s("motion", "Opening and closing windows", "Shrink to", "kwinrc", "Effect-scale", "OutScale", "Float", 0.8, min=0, max=1, sub="1 is full size", unit="×", fx="scale"),
    _fx("motion", "Opening and closing windows", "Fade", "fade", False, True),
    _fx("motion", "Opening and closing windows", "Glide", "glide", False),
    _s("motion", "Opening and closing windows", "Gliding takes", "kwinrc", "Effect-glide", "Duration", "Int", 0, min=0, max=1000, unit="ms", sub="0 is its usual: 160", fx="glide"),
    _fx("motion", "Opening and closing windows", "Fall apart when closed", "fallapart", False),
    _fx("motion", "Minimizing", "Squash", "squash", True, True),
    _fx("motion", "Minimizing", "Magic lamp", "magiclamp", False, True),
    _s("motion", "Minimizing", "The lamp takes", "kwinrc", "Effect-magiclamp", "AnimationDuration", "Int", 0, min=0, max=1000, unit="ms", sub="0 is its usual: 250", fx="magiclamp"),
    _fx("motion", "Maximizing and full screen", "Stretch when maximizing", "maximize", True, True),
    _fx("motion", "Maximizing and full screen", "Stretch into full screen", "fullscreen", True),
    _fx("motion", "Changing workspace", "Slide", "slide", True, True),
    _fx("motion", "Changing workspace", "Fade", "fadedesktop", False, True),
    _s("motion", "Changing workspace", "Fading takes", "kwinrc", "Effect-fadedesktop", "AnimationDuration", "Int", 250, min=50, max=1000, unit="ms", fx="fadedesktop"),
    _s("motion", "Changing workspace", "Gap between them, sideways", "kwinrc", "Effect-slide", "HorizontalGap", "Int", 45, min=0, max=200, unit="px", fx="slide"),
    _s("motion", "Changing workspace", "Gap between them, up and down", "kwinrc", "Effect-slide", "VerticalGap", "Int", 20, min=0, max=200, unit="px", fx="slide"),
    _s("motion", "Changing workspace", "Slide the wallpaper too", "kwinrc", "Effect-slide", "SlideBackground", "Bool", True, fx="slide"),
    _fx("motion", "Wobbly windows", "Wobbly windows", "wobblywindows", False, True),
    _s("motion", "Wobbly windows", "Strength", "kwinrc", "Effect-wobblywindows", "WobblynessLevel", "Int", 0, min=0, max=4, fx="wobblywindows"),
    _s("motion", "Wobbly windows", "Wobble while moving", "kwinrc", "Effect-wobblywindows", "MoveWobble", "Bool", True, fx="wobblywindows"),
    _s("motion", "Wobbly windows", "Wobble while resizing", "kwinrc", "Effect-wobblywindows", "ResizeWobble", "Bool", True, fx="wobblywindows"),
    _fx("motion", "Windows coming to the front", "Slide back", "slideback", False),
    # ---------------- windows
    _s("windows", "Focus", "Focus a window by", "kwinrc", WIN, "FocusPolicy", "String", "ClickToFocus", True,
       options=[["Clicking it", "ClickToFocus"], ["Pointing at it", "FocusFollowsMouse"], ["Pointing only", "FocusUnderMouse"]]),
    _s("windows", "Focus", "Click brings it to the front", "kwinrc", WIN, "ClickRaise", "Bool", True, True),
    _s("windows", "Focus", "Bring it to the front when pointed at", "kwinrc", WIN, "AutoRaise", "Bool", False, True),
    _s("windows", "Focus", "Wait before that", "kwinrc", WIN, "AutoRaiseInterval", "Int", 750, min=0, max=3000, unit="ms"),
    _s("windows", "Focus", "Wait before focusing", "kwinrc", WIN, "DelayFocusInterval", "Int", 300, min=0, max=3000, unit="ms"),
    _s("windows", "Focus", "Next focus goes to the one under the pointer", "kwinrc", WIN, "NextFocusPrefersMouse", "Bool", False),
    _s("windows", "Focus", "Keep new windows from taking focus", "kwinrc", WIN, "FocusStealingPreventionLevel", "Int", 1, True,
       options=[["Never", 0], ["A little", 1], ["Usually", 2], ["Mostly", 3], ["Always", 4]]),
    _s("windows", "Focus", "Each screen has its own focus", "kwinrc", WIN, "SeparateScreenFocus", "Bool", True),
    _s("windows", "Where new windows open", "New windows open", "kwinrc", WIN, "Placement", "String", "Centered", True,
       options=[["In the middle", "Centered"], ["Where there's room", "Smart"], ["Maximized", "Maximizing"], ["In the corner", "ZeroCornered"],
                ["Under the pointer", "UnderMouse"], ["Anywhere", "Random"], ["Near their main window", "OnMainWindow"]]),
    _s("windows", "Where new windows open", "Activating a window elsewhere", "kwinrc", WIN, "ActivationDesktopPolicy", "String", "SwitchToOtherDesktop",
       options=[["Goes to its workspace", "SwitchToOtherDesktop"], ["Brings it here", "BringToCurrentDesktop"], ["Does nothing", "DoNothing"]]),
    _s("windows", "Snapping and tiling", "Drag to the top to maximize", "kwinrc", WIN, "ElectricBorderMaximize", "Bool", True, True),
    _s("windows", "Snapping and tiling", "Drag to a side to tile", "kwinrc", WIN, "ElectricBorderTiling", "Bool", True, True),
    _s("windows", "Snapping and tiling", "Size of the corners for quarter tiles", "kwinrc", WIN, "ElectricBorderCornerRatio", "Float", 0.25, min=0, max=0.5),
    _s("windows", "Snapping and tiling", "Snap to screen edges within", "kwinrc", WIN, "BorderSnapZone", "Int", 10, True, min=0, max=100, unit="px"),
    _s("windows", "Snapping and tiling", "Snap to other windows within", "kwinrc", WIN, "WindowSnapZone", "Int", 10, True, min=0, max=100, unit="px"),
    _s("windows", "Snapping and tiling", "Snap to the middle within", "kwinrc", WIN, "CenterSnapZone", "Int", 0, min=0, max=100, unit="px"),
    _s("windows", "Snapping and tiling", "Snap only when they'd overlap", "kwinrc", WIN, "SnapOnlyWhenOverlapping", "Bool", False),
    _s("windows", "Title bar clicks", "Double-click", "kwinrc", WIN, "TitlebarDoubleClickCommand", "String", "Maximize", True, options=TITLE),
    _s("windows", "Title bar clicks", "Middle click", "kwinrc", "MouseBindings", "CommandActiveTitlebar2", "String", "Nothing", options=CLICK),
    _s("windows", "Title bar clicks", "Right click", "kwinrc", "MouseBindings", "CommandActiveTitlebar3", "String", "Operations menu", options=CLICK),
    _s("windows", "Title bar clicks", "Scroll wheel", "kwinrc", "MouseBindings", "CommandTitlebarWheel", "String", "Nothing", True, options=WHEEL),
    _s("windows", "Holding a key and clicking", "Key to hold", "kwinrc", "MouseBindings", "CommandAllKey", "String", "Meta", True, options=[["Super", "Meta"], ["Alt", "Alt"]]),
    _s("windows", "Holding a key and clicking", "Left button", "kwinrc", "MouseBindings", "CommandAll1", "String", "Activate, raise and move", options=DRAG),
    _s("windows", "Holding a key and clicking", "Middle button", "kwinrc", "MouseBindings", "CommandAll2", "String", "Toggle raise and lower", options=DRAG),
    _s("windows", "Holding a key and clicking", "Right button", "kwinrc", "MouseBindings", "CommandAll3", "String", "Activate, raise and resize", options=DRAG),
    _s("windows", "Holding a key and clicking", "Scroll wheel", "kwinrc", "MouseBindings", "CommandAllWheel", "String", "Nothing", options=WHEEL),
    _s("windows", "Window switcher", "Show the list", "kwinrc", "TabBox", "ShowTabBox", "Bool", True, True, sub="Alt+Tab"),
    _s("windows", "Window switcher", "Show the window you're choosing", "kwinrc", "TabBox", "HighlightWindows", "Bool", True, True),
    _s("windows", "Window switcher", "Order", "kwinrc", "TabBox", "SwitchingMode", "Int", 0, options=[["Last used first", 0], ["As they're stacked", 1]]),
    _s("windows", "Window switcher", "Windows from", "kwinrc", "TabBox", "DesktopMode", "Int", 1, options=[["Every workspace", 0], ["This workspace", 1], ["Other workspaces", 2]]),
    _part("rules"),
    # ---------------- workspaces
    {"key": "desktops/count", "tab": "spaces", "group": "Workspaces", "name": "How many", "kind": "Int", "d": 1, "min": 1, "max": 20, "everyday": True, "vdm": "count"},
    {"key": "desktops/rows", "tab": "spaces", "group": "Workspaces", "name": "Rows", "kind": "Int", "d": 1, "min": 1, "max": 10, "everyday": True, "vdm": "rows"},
    _part("names"),
    _s("spaces", "Switching", "Go round from last to first", "kwinrc", WIN, "RollOverDesktops", "Bool", False, True),
    _s("spaces", "Switching", "Each screen switches by itself", "kwinrc", WIN, "PerOutputVirtualDesktops", "Bool", False, sub="In newer versions of Plasma"),
    _s("spaces", "Switching", "Push the screen's edge to switch", "kwinrc", WIN, "ElectricBorders", "Int", 0, True,
       options=[["Off", 0], ["Only while moving a window", 1], ["Always", 2]]),
    _s("spaces", "Switching", "Hold at the edge for", "kwinrc", WIN, "ElectricBorderDelay", "Int", 75, min=0, max=1000, unit="ms"),
    _s("spaces", "Switching", "Wait before switching again", "kwinrc", WIN, "ElectricBorderCooldown", "Int", 350, min=0, max=2000, unit="ms"),
    _fx("spaces", "Switching", "Show which one you're on", "desktopchangeosd", False, True),
    # ---------------- screens
    _part("screens"), _part("night"), _part("edge"),
    _s("screens", "Several screens", "Edges between screens hold the pointer", "kwinrc", "EdgeBarrier", "EdgeBarrier", "Int", 100, min=0, max=1000, unit="px"),
    _s("screens", "Several screens", "Corners hold the pointer too", "kwinrc", "EdgeBarrier", "CornerBarrier", "Bool", True),
    _s("screens", "Drawing and speed", "Allow tearing in full screen", "kwinrc", "Compositing", "AllowTearing", "Bool", True, True, sub="Less delay in games"),
    _s("screens", "Older (X11) apps", "Older apps may listen for", "kwinrc", "Xwayland", "XwaylandEavesdrops", "String", "Combinations", True,
       options=[["No keys", "None"], ["Ctrl, Alt, Shift, Super", "Modifiers"], ["Those with another key", "Combinations"], ["Every key", "All"]], sub="While another app is in use"),
    # ---------------- keyboard and mouse
    _s("input", "Keyboard", "Layout", "kxkbrc", "Layout", "LayoutList", "String", "", True, sub="Such as us, or us,ca for two"),
    _s("input", "Keyboard", "Layout variant", "kxkbrc", "Layout", "VariantList", "String", "", sub="Such as dvorak"),
    _s("input", "Keyboard", "Key options", "kxkbrc", "Layout", "Options", "String", "", sub="Such as ctrl:nocaps"),
    _s("input", "Keyboard", "Keyboard model", "kxkbrc", "Layout", "Model", "String", "pc104"),
    _s("input", "Keyboard", "Remember the layout for", "kxkbrc", "Layout", "SwitchMode", "String", "Global",
       options=[["Everything", "Global"], ["Each workspace", "Desktop"], ["Each app", "WinClass"], ["Each window", "Window"]]),
    _s("input", "Keyboard", "Holding a key", "kcminputrc", "Keyboard", "KeyRepeat", "String", "repeat", True,
       options=[["Repeats it", "repeat"], ["Offers accents", "accent"], ["Does nothing", "nothing"]]),
    _s("input", "Keyboard", "Repeat speed", "kcminputrc", "Keyboard", "RepeatRate", "Float", 25.0, True, min=1, max=100, unit="/s"),
    _s("input", "Keyboard", "Repeat starts after", "kcminputrc", "Keyboard", "RepeatDelay", "Int", 600, True, min=100, max=5000, unit="ms"),
    _s("input", "Keyboard", "Num Lock at start", "kcminputrc", "Keyboard", "NumLock", "Int", 2, True, options=[["On", 0], ["Off", 1], ["As it was", 2]]),
    _dev("Touchpad", "Tap to click", "touchpad", "tapToClick", "Bool", True),
    _dev("Touchpad", "Natural scrolling", "touchpad", "naturalScroll", "Bool", True),
    _dev("Touchpad", "Off while typing", "touchpad", "disableWhileTyping", "Bool", True),
    _dev("Touchpad", "Speed", "touchpad", "pointerAcceleration", "Float", True, min=-1, max=1),
    _dev("Touchpad", "Scroll speed", "touchpad", "scrollFactor", "Float", min=0.1, max=5),
    _dev("Touchpad", "Scroll with two fingers", "touchpad", "scrollTwoFinger", "Bool"),
    _dev("Touchpad", "Scroll at the edge", "touchpad", "scrollEdge", "Bool"),
    _dev("Touchpad", "Tap, then drag", "touchpad", "tapAndDrag", "Bool"),
    _dev("Touchpad", "Keep dragging after lifting a finger", "touchpad", "tapDragLock", "Bool"),
    _dev("Touchpad", "Two-finger tap is a middle click", "touchpad", "lmrTapButtonMap", "Bool", sub="Three fingers right-click then"),
    _dev("Touchpad", "Click by number of fingers", "touchpad", "clickMethodClickfinger", "Bool", sub="Two is right, three is middle"),
    _dev("Touchpad", "Left and right together is a middle click", "touchpad", "middleEmulation", "Bool"),
    _dev("Touchpad", "Off while a mouse is plugged in", "touchpad", "disableEventsOnExternalMouse", "Bool"),
    _dev("Touchpad", "Left-handed", "touchpad", "leftHanded", "Bool"),
    _dev("Mouse", "Speed", "mouse", "pointerAcceleration", "Float", True, min=-1, max=1),
    _dev("Mouse", "Same speed however fast you move", "mouse", "pointerAccelerationProfileFlat", "Bool", True, sub="No acceleration"),
    _dev("Mouse", "Left-handed", "mouse", "leftHanded", "Bool", True),
    _dev("Mouse", "Natural scrolling", "mouse", "naturalScroll", "Bool", True),
    _dev("Mouse", "Scroll speed", "mouse", "scrollFactor", "Float", min=0.1, max=5),
    _dev("Mouse", "Left and right together is a middle click", "mouse", "middleEmulation", "Bool"),
    _s("input", "Mouse", "Middle click pastes", "kwinrc", "Wayland", "EnablePrimarySelection", "Bool", True),
    _s("input", "Mouse", "Double-click within", "kdeglobals", "KDE", "DoubleClickInterval", "Int", 400, min=100, max=2000, unit="ms"),
    _s("input", "Mouse", "One click opens files", "kdeglobals", "KDE", "SingleClick", "Bool", False, True),
    _part("eachdevice"),
    _part("gestures"),
    _fx("input", "Pointer", "Hide the pointer when it rests", "hidecursor", False, True),
    _s("input", "Pointer", "Hide after", "kwinrc", "Effect-hidecursor", "InactivityDuration", "Int", 0, True, min=0, max=60, unit="s", sub="0 never hides it", fx="hidecursor"),
    _s("input", "Pointer", "Hide while typing", "kwinrc", "Effect-hidecursor", "HideOnTyping", "Bool", True, fx="hidecursor"),
    _fx("input", "Pointer", "Shake it to find it", "shakecursor", True, True),
    _s("input", "Pointer", "How big it gets", "kwinrc", "Effect-shakecursor", "Magnification", "Float", 3.0, min=1, max=10, unit="×", fx="shakecursor"),
    _fx("input", "Zoom", "Zoom", "zoom", True, True),
    _s("input", "Zoom", "Each step", "kwinrc", "Effect-zoom", "ZoomFactor", "Float", 1.2, min=1.05, max=3, unit="×", fx="zoom"),
    _s("input", "Zoom", "The view follows the pointer", "kwinrc", "Effect-zoom", "MouseTracking", "Int", 0, fx="zoom",
       options=[["In proportion", 0], ["Keeping it centred", 1], ["When pushed at the edge", 2], ["Not at all", 3]]),
    # ---------------- startup
    _s("start", "Logging in and out", "When you log in", "ksmserverrc", "General", "loginMode", "String", "restorePreviousLogout", True,
       options=[["Open what was open", "restorePreviousLogout"], ["Open a saved set", "restoreSavedSession"], ["Start empty", "emptySession"]]),
    _s("start", "Logging in and out", "Ask before logging out", "ksmserverrc", "General", "confirmLogout", "Bool", True, True),
    _part("start"), _part("variables"), _part("lock"), _part("sleep"),
    _s("start", "Notices", "Show volume and brightness changes", "plasmarc", "OSD", "Enabled", "Bool", True, True),
    _s("start", "Notices", "Show keyboard layout changes", "plasmarc", "OSD", "kbdLayoutChangedEnabled", "Bool", True),
    _fx("start", "Notices", "Fade apps that stop answering", "frozenapp", True),
]
PLAIN = [s for s in ALL if "part" not in s]
NOW = {"specs": PLAIN, "by": {s["key"]: s for s in PLAIN}, "values": {}}      # (all of them, once they've been read)


# ------------------------------------------------------------------ for the page (space_page)
def tabs():
    return TABS


def groups(tab):
    return list(dict.fromkeys(s["group"] for s in NOW["specs"] if s["tab"] == tab))


def spec(key):
    return NOW["by"].get(key)


def shown(tab, group, value):
    return True


def hidden(s, value):
    """A setting that has nothing to do as the others are now: the slideshow's folder with one picture showing."""
    import kde_more as M
    n = M.part(s["key"])
    return bool(n) and hasattr(M.PARTS[n], "hidden") and M.PARTS[n].hidden(s["key"], value)


def why_not():
    if not _kw():
        return "Orb-it needs kwriteconfig6 to save KDE's settings, and it isn't here. It comes with KDE's KConfig package."
    return None


def same(a, b):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(a - b) <= 1e-3 * max(1, abs(a))
    return a == b


def try_out(changes):
    return True, ""


def remembered(name):
    try:
        with open(SEEN) as f:
            return json.load(f).get(name)
    except (OSError, ValueError, AttributeError):
        return None


def remember(name, value):
    try:
        with open(SEEN) as f:
            d = json.load(f)
        d = d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        d = {}
    os.makedirs(os.path.dirname(SEEN), exist_ok=True)
    with open(SEEN + ".tmp", "w") as f:
        json.dump({**d, name: value}, f, indent=1)
    os.replace(SEEN + ".tmp", SEEN)


# ------------------------------------------------------------------ KDE's files
def _kw():
    return shutil.which("kwriteconfig6")


def _parse(path):
    """{group: {key: text}}; nested groups as "A][B", the way KDE writes them."""
    out, g = {}, ""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for l in f:
                l = l.rstrip("\n")
                m = re.match(r"\[(.*)\](?:\[\$\w+\])?\s*$", l)
                if m:
                    g = m.group(1)
                elif "=" in l and not l.lstrip().startswith("#"):
                    k, v = l.split("=", 1)
                    out.setdefault(g, {})[re.sub(r"\[\$\w+\]$", "", k.strip())] = v.strip()
    except OSError:
        pass
    return out


def _where(file):
    """A settings file's places, the one that decides first."""
    return [os.path.join(CONF, file), os.path.join(CONF, "kdedefaults", file)] + \
        [os.path.join(d, file) for d in (os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":") if d]


def _raw(cache, file, sect, key):
    if file not in cache:
        cache[file] = [_parse(p) for p in _where(file)]
    for d in cache[file]:
        if key in d.get(sect, {}):
            return d[sect][key]
    return None


def _value(s, raw):
    if raw is None:
        return s["d"]
    try:
        if s["kind"] == "Bool":
            return raw.strip().lower() in ("true", "on", "yes", "1")
        if s["kind"] == "Int":
            return int(float(raw))
        if s["kind"] == "Float":
            return float(raw)
    except ValueError:
        return s["d"]
    v = raw.replace("\\s", " ").replace("\\\\", "\\")
    low = {str(o[1]).lower(): o[1] for o in s.get("options", [])}      # (KWin doesn't mind capitals)
    return low.get(v.lower(), v)


def _text(s, v):
    if s["kind"] == "Bool":
        return "true" if v else "false"
    return f"{v:.6g}" if isinstance(v, float) else str(v)


def _write(s, text):
    """text None: takes it out, so it's KDE's default again. (ok, what kwriteconfig6 said)."""
    cmd = [_kw(), "--file", s["file"]]
    for g in s["sect"].split("]["):
        cmd += ["--group", g]
    cmd += ["--key", s["k"], "--notify"]
    cmd += ["--delete"] if text is None else ["--", text]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
    return r.returncode == 0, (r.stderr or r.stdout).strip()[-160:]


# ------------------------------------------------------------------ KWin
def _bus():
    from gi.repository import Gio
    return Gio.bus_get_sync(Gio.BusType.SESSION, None)


def _call(path, iface, method, sig=None, args=(), reply=None, svc=KWIN):
    from gi.repository import Gio, GLib
    r = _bus().call_sync(svc, path, iface, method, GLib.Variant(sig, args) if sig else None,
                         GLib.VariantType(reply) if reply else None, Gio.DBusCallFlags.NONE, 3000, None)
    return r.unpack() if r is not None else ()


def _props(path, iface):
    return _call(path, "org.freedesktop.DBus.Properties", "GetAll", "(s)", (iface,), "(a{sv})")[0]


def _set_prop(path, iface, name, sig, v):
    from gi.repository import GLib
    _call(path, "org.freedesktop.DBus.Properties", "Set", "(ssv)", (iface, name, GLib.Variant(sig, v)))


DEV, DEVI = "/org/kde/KWin/InputDevice", "org.kde.KWin.InputDevice"
VDM, VDMI = "/VirtualDesktopManager", "org.kde.KWin.VirtualDesktopManager"


def _devices():
    """{"mouse": [(path, its properties)], "touchpad": […]}"""
    out = {"mouse": [], "touchpad": []}
    try:
        names = _call(DEV, "org.freedesktop.DBus.Properties", "Get", "(ss)", (DEVI + "Manager", "devicesSysNames"), "(v)")[0]
        for n in names:
            p = _props(f"{DEV}/{n}", DEVI)
            if p.get("touchpad"):
                out["touchpad"].append((f"{DEV}/{n}", p))
            elif p.get("pointer") and not p.get("keyboard") or p.get("mouse"):
                out["mouse"].append((f"{DEV}/{n}", p))
    except Exception:
        pass
    return out


def _supports(p, prop):
    k = "supports" + prop[0].upper() + prop[1:]
    if prop in ("tapToClick", "tapAndDrag", "tapDragLock"):
        return prop in p and p.get("tapFingerCount", 0) > 0
    return prop in p and bool(p.get(k, True))


def _effects():
    """The effects this KWin has, or None if it can't say."""
    try:
        return set(_props("/Effects", "org.kde.kwin.Effects").get("listOfEffects") or []) or None
    except Exception:
        return None


def settings():
    import kde_more as M
    cache, v, specs = {}, {}, []
    dev, fx = _devices(), _effects()
    try:
        vdm = _props(VDM, VDMI)
    except Exception:
        vdm = {}
    ctx = {"cache": cache, "vdm": vdm, "screens": M.doctor()}
    M.PARTS["names"].load(ctx)                             # (the rules offer the workspaces by name)
    for s in ALL:
        if "part" in s:
            try:
                got, now = M.PARTS[s["part"]].load(ctx)
            except Exception as e:                         # (one that can't be read doesn't take the page with it)
                print(f"K-space: {s['part']}: {e!r}")
                continue
            specs += got
            v.update(now)
            continue
        if "dev" in s:
            has = [p for _path, p in dev[s["dev"]] if _supports(p, s["prop"])]
            if not has:
                continue
            v[s["key"]] = has[0][s["prop"]]
        elif "vdm" in s:
            if s["vdm"] not in vdm:
                continue
            v[s["key"]] = int(vdm[s["vdm"]])
        elif fx is not None and (s.get("effect") or s.get("fx")) and (s.get("effect") or s.get("fx")) not in fx:
            continue                                       # (an effect this Plasma doesn't have)
        else:
            v[s["key"]] = _value(s, _raw(cache, s["file"], s["sect"], s["k"]))
        specs.append(s)
    NOW.update(specs=specs, by={s["key"]: s for s in specs}, values=M.clone(v))
    return specs, v


# ------------------------------------------------------------------ saving
def _copy(files):
    d = os.path.join(CONF, "orbs", "kde-backups", time.strftime("%Y%m%d-%H%M%S"))
    here = [f for f in files if os.path.isfile(os.path.join(CONF, f))]
    if here:
        os.makedirs(d, exist_ok=True)
        for f in here:
            os.makedirs(os.path.dirname(os.path.join(d, f)), exist_ok=True)
            shutil.copy2(os.path.join(CONF, f), os.path.join(d, f))


def _desktops(n):
    """That many virtual desktops: more go at the end, and the last ones go (their windows move over)."""
    for _ in range(40):
        have = sorted(_props(VDM, VDMI)["desktops"])
        if len(have) == n:
            return
        if len(have) < n:
            _call(VDM, VDMI, "createDesktop", "(us)", (len(have), f"Desktop {len(have) + 1}"))
        else:
            _call(VDM, VDMI, "removeDesktop", "(s)", (have[-1][1],))


def save(changes):
    """(ok, what happened)."""
    import kde_more as M
    BY, more = NOW["by"], {}
    for k, v in changes.items():
        if k in BY and M.part(k):
            more.setdefault(M.part(k), {})[k] = v
    for n, c in more.items():                              # (one that can't be saved as it is: nothing is)
        why = getattr(M.PARTS[n], "check", lambda c: None)(c)
        if why:
            return False, why
    todo = {k: v for k, v in changes.items() if k in BY and not M.part(k)}
    ini = [(BY[k], v) for k, v in todo.items() if "file" in BY[k]]
    files = sorted({s["file"] for s, _v in ini})
    try:
        _copy(sorted({*files, *(f for n, c in more.items() for f in M.PARTS[n].files(c))}))
    except OSError:
        return False, "Orb-it couldn't keep a copy first, so nothing was saved"
    had = {s["key"]: _parse(os.path.join(CONF, s["file"])).get(s["sect"], {}).get(s["k"]) for s, _v in ini}
    done = []
    for s, v in ini:
        ok, why = _write(s, _text(s, v))
        if not ok:
            for t in done:
                _write(t, had[t["key"]])
            return False, f"KDE didn't take “{s['name']}”: {why or 'no reason given'}. It's as it was"
        done.append(s)
    bad = []
    if any(k.startswith("device/") for k in todo):
        dev = _devices()
        for k, v in todo.items():
            s = BY[k]
            if "dev" not in s:
                continue
            for path, p in dev[s["dev"]]:
                if not _supports(p, s["prop"]):
                    continue
                try:
                    _set_prop(path, DEVI, s["prop"], "b" if s["kind"] == "Bool" else "d", v if s["kind"] == "Bool" else float(v))
                    if s["prop"] == "pointerAccelerationProfileFlat" and not v and _supports(p, "pointerAccelerationProfileAdaptive"):
                        _set_prop(path, DEVI, "pointerAccelerationProfileAdaptive", "b", True)
                except Exception:
                    bad.append(s["name"])
    try:
        if "desktops/count" in todo:
            _desktops(int(todo["desktops/count"]))
        if "desktops/rows" in todo:
            _set_prop(VDM, VDMI, "rows", "u", int(todo["desktops/rows"]))
    except Exception:
        bad.append("Workspaces")
    told = _tell(ini, files) if ini else True
    for n in sorted(more, key=lambda n: n == "screens"):  # (the screens last: they may take the picture with them)
        try:
            bad += M.PARTS[n].save(more[n], NOW["values"])
        except Exception as e:
            bad.append(f"{n} ({str(e)[:120]})")
    if bad:
        return True, "KDE didn't take " + ", ".join(dict.fromkeys(bad)) + (". The rest is saved" if len(changes) > 1 else "")
    if not told:
        return True, "Saved. It starts at your next login, since KWin didn't answer"
    return True, "Saved. The old files are in your backups" if files or more else "Saved"


KEEP = "screens/all"                               # (once saved, the page asks if the picture is fine, and puts it back if not)


def asking(secs):
    """The page asks if the picture is fine, for this long."""
    GUARD.asking(secs)


def kept():
    """It is."""
    GUARD.done()


def put_back(was):
    """The screens as they were: why not, or None."""
    import kde_more as M
    GUARD.done()
    part = M.PARTS["screens"]
    _specs, now = part.load({"screens": M.doctor()})
    return part.apply(was, now.get(KEEP) or was)


def _tell(ini, files):
    """KWin reads what changed."""
    ok = True
    if "kxkbrc" in files:
        try:
            from gi.repository import GLib
            _bus().emit_signal(None, "/Layouts", "org.kde.keyboard", "reloadConfig", GLib.Variant("()", ()))
        except Exception:
            ok = False
    if {"kwinrc", "breezerc", "kdeglobals"} & set(files):
        try:
            _call("/KWin", "org.kde.KWin", "reconfigure")
        except Exception:
            return False
    for s, v in ini:                                       # (each effect: on or off now, and its settings read)
        e = s.get("effect") or s.get("fx")
        if not e:
            continue
        try:
            if s.get("effect"):
                _call("/Effects", "org.kde.kwin.Effects", "loadEffect" if v else "unloadEffect", "(s)", (e,))
            else:
                _call("/Effects", "org.kde.kwin.Effects", "reconfigureEffect", "(s)", (e,))
        except Exception:
            pass
    return ok

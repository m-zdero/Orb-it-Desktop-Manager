"""Orb-it's Hyprspace page: Hyprland's settings, your shortcuts and hyprland.lua itself, in one place."""
import os
import sys

C = os.environ.get("CUSTOMIZATIONS") or "/customizations"
sys.path.insert(0, os.path.join(C, "orbs", "common"))
import hypr_space as E                                 # noqa: E402
import shortcuts_page                                  # noqa: E402
import space_page                                      # noqa: E402


def hyprspace(win):
    return space_page.build(win, E, "hyprspace", "Hyprspace", "How windows, screens and input behave, saved in your own Hyprland config.",
                            extra={"shortcuts": ("start", "Shortcuts", lambda w: shortcuts_page.shortcuts(w, inside=True))},
                            file_tab="hyprland.lua")

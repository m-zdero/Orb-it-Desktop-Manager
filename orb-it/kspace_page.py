"""Orb-it's K-space page: KDE's settings for windows, screens and input, and every shortcut in KDE, in one place."""
import os
import sys

C = os.environ.get("CUSTOMIZATIONS") or "/customizations"
sys.path.insert(0, os.path.join(C, "orbs", "common"))
import kde_shortcuts_page                              # noqa: E402
import kde_more as M                                   # noqa: E402
import kde_space as E                                  # noqa: E402
import parts as P                                      # noqa: E402
import space_page                                      # noqa: E402


def kspace(win):
    M.PARTS["colours"].after_sync = lambda on: P.kde_sync(on) if hasattr(P, "kde_sync") else None
    return space_page.build(win, E, "kspace", "K-space", "How windows, screens and input behave, saved in KDE's own settings.",
                            extra={"shortcuts": ("start", "Shortcuts", kde_shortcuts_page.shortcuts)})

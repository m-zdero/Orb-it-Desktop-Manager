#!/usr/bin/env python3
"""Super+N minimizes the window in use; Super+Shift+N (with "all") brings back every minimized one. The dock's icon for
an app brings back that one (orb_desktop.Hypr: minimize, restore)."""
import os
import sys

sys.path.insert(0, os.path.join(os.environ.get("CUSTOMIZATIONS") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "orbs", "common"))
import orb_desktop as DT  # noqa: E402

h = DT.hypr()
if h is not None:
    h.restore() if sys.argv[1:] == ["all"] else h.minimize()

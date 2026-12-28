#!/usr/bin/env bash
# Keyboard shortcut (Super+Del): close every open orb panel (system, workspaces, time orb,
# focus orb, inbox). Sends orb_link's "CloseAll", which every orb already listens for.
exec gdbus emit --session --object-path /org/customizations/OrbLink \
    --signal org.customizations.OrbLink.CloseAll "'shortcut'" >/dev/null 2>&1

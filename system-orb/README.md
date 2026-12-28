# System orb

A circle in the top-left corner with line rings. By default, outer to inner:
- blue: CPU
- green: memory
- amber: GPU, shown only if your GPU reports usage

Orb-it's System page (Rings on the orb) turns rings on and off and drags them into any order (up to 6 on
at once). Two more kinds are there: **Disk** and **Temperature** (orange, the hottest sensor; full at "Hot at").
Every drive found gets a Disk ring of its own (off until you turn it on), each in its own colour; a drive
that isn't plugged in has its ring left out until it is (Orb-it can forget it). A usage ring turns red at 90%; the
temperature ring turns red at "Hot at".

- **Click:** opens the panel, which shows a CPU gauge, CPU, memory, GPU, disk and CPU temperature, network speed, system load and the top processes.
- **Right-click:** opens System Monitor.
- **Esc, or clicking elsewhere:** closes it.
- **Super+F9** (`toggle-system-orb.sh`): opens and closes it from the keyboard.

## Virtual machines
The panel has a second column for your virtual machines (`vms.py`): WinBoat, virt-manager, GNOME Boxes (from your distribution or Flathub), VirtualBox, VMware and Proxmox servers.
- Each machine you've added is a row with its state. One is expanded: its CPU gauge, memory (and disk where known), and **Open**, **Pause**/**Resume**, **Start** and **Shut down** (click twice: it asks first). Click another row to expand that one instead.
- WinBoat's numbers come from inside Windows (WinBoat's guest API), with what the container costs this PC. The others' come from the machine's process on this PC; Proxmox's from the server.
- Machines it finds that you haven't added: the panel asks, with **Add in Orb-it** (Orb-it opens on its System page) and **Not these** (never asked about again). Asking can be turned off.
- Orb-it's System page (Virtual machines) turns the column on and off, adds, removes, orders (drag by the handle) and un-ignores machines, and adds Proxmox servers.
- Proxmox: an API token, whose secret goes to your keyring (GNOME Keyring, KeePassXC: the Secret Service) through `secret-tool`, never to a file. The server's certificate is trusted by its fingerprint, once.
- virt-manager's machines are listed read-only (never a password prompt); controlling them needs you in the `libvirt` group, as virt-manager does.
- `orbs vms` lists what's installed, each machine, and what's in the panel. Choices are in `~/.config/system-orb/vms.json`, read as they change.

The orb updates every 2 s while closed and every 1 s while open. Virtual machines are only checked while the panel is open (every 4 s).

## Install
    /customizations/system-orb/install.sh

It checks for missing packages and offers to install them, starts the orb at login and now, and binds Super+F9 if that shortcut is free. The shortcut takes effect after you log out and back in.

## Files
- `system-orb.py`: the widget
- `stats.py`: where the numbers come from
- `vms.py`: virtual machines: finding them, their state and use, start, stop, pause, open
- `start-system-orb.sh`: starts or restarts it; it only ever stops the orb itself
- `toggle-system-orb.sh`: for the keyboard shortcut
- `backup-system-orb`: snapshots this folder to `/customizations/system-orb-backups` (keeps the newest 5). To restore, extract a snapshot and run its `restore.sh`.

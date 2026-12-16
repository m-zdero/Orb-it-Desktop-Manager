"""The command that installs a package on this computer, for the hints Orb-it shows ("Install it with: …").

Orb-it names packages the way Fedora does; this gives the name and the command this computer's package
manager uses: pacman on Arch and CachyOS (paru or yay for what is only in the AUR), dnf on Fedora and Nobara,
apt on Debian and Ubuntu, zypper on openSUSE."""
import shutil

# Fedora's name → (Arch, Debian/Ubuntu, openSUSE). "aur:NAME": only in the AUR on Arch.
NAMES = {
    "gh": ("github-cli", "gh", "gh"),
    "git": ("git", "git", "git"),
    "libsecret": ("libsecret", "libsecret-tools", "libsecret-tools"),
    "geoclue2": ("geoclue", "geoclue-2.0", "geoclue2"),
    "gtk-layer-shell": ("gtk-layer-shell", "gir1.2-gtklayershell-0.1", "typelib-1_0-GtkLayerShell-0_1"),
    "ulauncher": ("aur:ulauncher", "ulauncher", "ulauncher"),
    "nwg-dock-hyprland": ("nwg-dock-hyprland", "nwg-dock-hyprland", "nwg-dock-hyprland"),
    "libvirt": ("libvirt", "libvirt-clients", "libvirt-client"),
}


def manager():
    """'pacman', 'dnf', 'apt', 'zypper' or None."""
    if shutil.which("pacman") and not shutil.which("dnf"):
        return "pacman"
    for m in ("dnf", "apt", "zypper"):
        if shutil.which(m):
            return m
    return None


def aur_helper():
    return next((h for h in ("paru", "yay") if shutil.which(h)), None)


def install_cmd(pkg):
    """The command for this computer, as text: install_cmd("gh") → "sudo pacman -S github-cli" on Arch."""
    arch, deb, suse = NAMES.get(pkg, (pkg, pkg, pkg))
    m = manager()
    if m == "pacman":
        if arch.startswith("aur:"):
            h = aur_helper()
            return f"{h} -S {arch[4:]}" if h else f"{arch[4:]} from the AUR (with an AUR helper: paru -S {arch[4:]})"
        return f"sudo pacman -S {arch}"
    if m == "dnf":
        return f"sudo dnf install {pkg}"
    if m == "apt":
        return f"sudo apt install {deb}"
    if m == "zypper":
        return f"sudo zypper install {suse}"
    return f"{pkg}, with your package manager"

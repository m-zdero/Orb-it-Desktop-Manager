"""Virtual machines for the System orb and Orb-it: finding them, their state and use, starting,
stopping, pausing, and opening their window.

Kinds (each only if it's installed):
  winboat   WinBoat's Windows container (Docker or Podman)
  libvirt   virt-manager's machines (qemu:///system), through virsh
  session   your own QEMU machines (qemu:///session): GNOME Boxes installed from Fedora, or virt-manager's
            user session. Read from their definitions in ~/.config/libvirt/qemu, so nothing is started
            just to look
  boxes     GNOME Boxes from Flathub: its machines live inside its sandbox, read from
            ~/.var/app/org.gnome.Boxes/config/libvirt/qemu; controlled with the virsh inside it
  vbox      VirtualBox, through VBoxManage
  vmware    VMware Workstation or Player: ~/.vmware/inventory.vmls, controlled with vmrun
  proxmox   Proxmox VE servers added in Orb-it, through their API with an API token. The token's secret is
            kept in your keyring (KDE Wallet), never in a file

What you've chosen lives in ~/.config/system-orb/vms.json (read live; changing it restarts nothing):
  {"show": true, "ask": true,
   "added":   [{"id", "name", "kind"}],      in the panel, in this order
   "ignored": [{"id", "name", "kind"}],      found, but you said no: never asked about again
   "proxmox": [{"id", "name", "host", "port", "token_id", "fingerprint"}],
   "libvirt_hosts": ["qemu+ssh://you@server/system"],   other computers' libvirt (Add manually)
   "vmware_files": ["/path/to/machine.vmx"]}            VMware machines not in its library

Use on this PC (CPU, memory) is measured from the machine's own process, so it's the same for every
kind; WinBoat and Proxmox also report from inside the guest."""
import glob
import hashlib
import http.client
import json
import os
import re
import shutil
import ssl
import subprocess
import threading
import time
import xml.etree.ElementTree as ET

NCPU = os.cpu_count() or 1
HOME = os.path.expanduser("~")
CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), "system-orb")
SETTINGS = os.path.join(CONFIG_DIR, "vms.json")
PAGE = os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096

KIND_NAMES = {"winboat": "WinBoat", "libvirt": "virt-manager", "session": "QEMU (your user)",
              "boxes": "GNOME Boxes", "vbox": "VirtualBox", "vmware": "VMware", "proxmox": "Proxmox"}
STATE_NAMES = {"running": "Running", "paused": "Paused", "off": "Off", "saved": "Saved", "starting": "Starting…",
               "stopping": "Shutting down…", "pausing": "Pausing…", "resuming": "Resuming…",
               "missing": "Not found", "unreachable": "Can't reach it", "unknown": "Unknown"}
BOXES_APP = "org.gnome.Boxes"


# ------------------------------------------------------------------ settings (live)
def load():
    try:
        with open(SETTINGS) as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = None
    first = not isinstance(d, dict)
    d = d if isinstance(d, dict) else {}
    out = {"show": d.get("show") is not False, "ask": d.get("ask") is not False}
    for k in ("added", "ignored", "proxmox"):
        v = d.get(k)
        out[k] = [x for x in v if isinstance(x, dict) and isinstance(x.get("id"), str)] if isinstance(v, list) else []
    for k in ("libvirt_hosts", "vmware_files"):
        v = d.get(k)
        out[k] = [x for x in v if isinstance(x, str) and x] if isinstance(v, list) else []
    if first and winboat_installed():         # WinBoat was always in the panel: it stays without asking
        out["added"] = [{"id": "winboat", "name": "WinBoat", "kind": "winboat"}]
    return out


def save(d):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = SETTINGS + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, SETTINGS)


def change(fn):
    """Read, change with fn(settings), write back."""
    d = load()
    fn(d)
    save(d)
    return d


def add(m):
    def go(d):
        d["ignored"] = [x for x in d["ignored"] if x["id"] != m["id"]]
        if not any(x["id"] == m["id"] for x in d["added"]):
            d["added"].append({"id": m["id"], "name": m["name"], "kind": m["kind"]})
    return change(go)


def ignore(m):
    """Not in the panel, and not asked about again (also what removing one does)."""
    def go(d):
        d["added"] = [x for x in d["added"] if x["id"] != m["id"]]
        if not any(x["id"] == m["id"] for x in d["ignored"]):
            d["ignored"].append({"id": m["id"], "name": m["name"], "kind": m["kind"]})
    return change(go)


def reorder(ids):
    def go(d):
        by = {x["id"]: x for x in d["added"]}
        d["added"] = [by[i] for i in ids if i in by] + [x for x in d["added"] if x["id"] not in ids]
    return change(go)


# ------------------------------------------------------------------ small helpers
def run(cmd, timeout=6, input=None):
    """(return code, stdout, stderr); never raises."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, input=input,
                           env=dict(os.environ, LC_ALL="C", LANG="C"))
        return r.returncode, r.stdout, r.stderr
    except FileNotFoundError:
        return 127, "", f"{cmd[0]} is not installed"
    except subprocess.TimeoutExpired:
        return 124, "", f"{cmd[0]} didn't answer"
    except OSError as e:
        return 126, "", str(e)


def spawn(cmd):
    """Start a program beside us (its window opens on its own)."""
    try:
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        return True
    except OSError:
        return False


def flatpak_installed(app):
    return any(os.path.isdir(os.path.join(d, app)) for d in
               (os.path.join(HOME, ".local/share/flatpak/app"), "/var/lib/flatpak/app"))


def _read(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return None


def _procs():
    """[(pid, comm, cmdline)] of every process we may read."""
    out = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                cmd = f.read().replace(b"\0", b" ").decode("utf-8", "replace").strip()
            with open(f"/proc/{pid}/comm") as f:
                comm = f.read().strip()
        except OSError:
            continue
        out.append((int(pid), comm, cmd))
    return out


class ProcUse:
    """CPU (% of this PC) and memory of a process, measured between two looks."""
    def __init__(self):
        self.prev = {}

    def __call__(self, pid):
        try:
            with open(f"/proc/{pid}/stat") as f:
                parts = f.read().rsplit(")", 1)[1].split()
            ticks = int(parts[11]) + int(parts[12])
            with open(f"/proc/{pid}/statm") as f:
                rss = int(f.read().split()[1]) * PAGE
        except (OSError, IndexError, ValueError):
            return None
        now = time.monotonic()
        hz = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
        cpu = None
        p = self.prev.get(pid)
        if p and now > p[1]:
            cpu = max(0.0, min(100.0, 100.0 * (ticks - p[0]) / hz / (now - p[1]) / NCPU))
        self.prev[pid] = (ticks, now)
        return {"cpu": cpu, "mem": rss}


PROC_USE = ProcUse()


def machine(kind, mid, name, state, **more):
    m = {"id": mid, "kind": kind, "name": name, "state": state, "where": KIND_NAMES.get(kind, kind)}
    m.update(more)
    return m


# ------------------------------------------------------------------ raising a window (KWin)
RAISE_JS = """
const pids = %s;
for (const w of workspace.windowList()) {
    if (w.normalWindow && pids.indexOf(w.pid) >= 0) {
        if (w.minimized) w.minimized = false;
        if (w.desktops && w.desktops.length && w.desktops.indexOf(workspace.currentDesktop) < 0)
            workspace.currentDesktop = w.desktops[0];
        workspace.activeWindow = w;
        break;
    }
}
"""


def raise_pids(pids):
    """Bring forward the first normal window owned by one of pids (a one-off KWin script; on Hyprland, its socket)."""
    try:
        import orb_desktop as DT
        if DT.is_hyprland() and DT.hypr() is not None:
            return DT.hypr().raise_window(pids)
    except ImportError:
        pass
    try:
        import tempfile
        from gi.repository import Gio, GLib
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        fd, path = tempfile.mkstemp(prefix="system-orb-raise-", suffix=".js")
        with os.fdopen(fd, "w") as f:
            f.write(RAISE_JS % json.dumps([int(p) for p in pids]))
        plugin = "system-orb-raise"
        try:
            bus.call_sync("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "unloadScript",
                          GLib.Variant("(s)", (plugin,)), None, Gio.DBusCallFlags.NONE, 1000, None)
        except GLib.Error:
            pass
        sid = bus.call_sync("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "loadScript",
                            GLib.Variant("(ss)", (path, plugin)), GLib.VariantType("(i)"),
                            Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]
        for obj in (f"/Scripting/Script{sid}", f"/{sid}"):
            try:
                bus.call_sync("org.kde.KWin", obj, "org.kde.kwin.Script", "run", None, None,
                              Gio.DBusCallFlags.NONE, 2000, None)
                break
            except GLib.Error:
                continue
        time.sleep(1.0)
        bus.call_sync("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "unloadScript",
                      GLib.Variant("(s)", (plugin,)), None, Gio.DBusCallFlags.NONE, 1000, None)
        os.remove(path)
        return sid >= 0
    except Exception:
        return False


# ------------------------------------------------------------------ WinBoat
WINBOAT_DIRS = [os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local/share"), "winboat-app"),
                os.path.join(HOME, ".winboat")]
WINBOAT_BINS = ("/usr/lib64/winboat/winboat", "/usr/lib/winboat/winboat", "/opt/winboat/winboat")


def winboat_installed():
    return any(os.path.exists(os.path.join(d, f"{rt}-compose.yml")) for d in WINBOAT_DIRS for rt in ("docker", "podman"))


def winboat_container():
    """(runtime, container name) from WinBoat's compose file."""
    for d in WINBOAT_DIRS:
        for rt in ("docker", "podman"):
            txt = _read(os.path.join(d, f"{rt}-compose.yml"))
            if txt:
                m = re.search(r"container_name['\"]?\s*:\s*['\"]?([\w.-]+)", txt)
                return rt, (m.group(1) if m else "WinBoat")
    return None, None


class WinBoat:
    kind = "winboat"

    def available(self):
        return winboat_installed()

    def machines(self):
        rt, name = winboat_container()
        code, out, err = run([rt, "inspect", "-f", "{{.State.Status}}", name], timeout=4)
        st = out.strip()
        if code != 0:
            state = "off" if "no such" in (err + out).lower() or code == 1 else "unknown"
        else:
            state = {"running": "running", "paused": "paused", "restarting": "starting"}.get(st, "off")
        return [machine("winboat", "winboat", "WinBoat", state, runtime=rt, container=name)]

    def usage(self, m):
        rt, name = m.get("runtime"), m.get("container")
        code, out, _ = run([rt, "stats", "--no-stream", "--format", "{{.CPUPerc}}|{{.MemUsage}}", name], timeout=6)
        try:
            cpu, mem = out.strip().splitlines()[0].split("|")
            used, total = (x.strip() for x in mem.split("/"))
            return {"cpu": float(cpu.strip().rstrip("%")) / NCPU, "mem": _size(used), "mem_total": _size(total)}
        except Exception:
            return None

    def act(self, m, action):
        rt, name = m.get("runtime"), m.get("container")
        cmd = {"start": [rt, "start", name], "stop": [rt, "stop", "-t", "120", name],
               "pause": [rt, "pause", name], "resume": [rt, "unpause", name]}[action]
        code, out, err = run(cmd, timeout=150)
        return code == 0, (err or out).strip()

    def open(self, m):
        for b in WINBOAT_BINS + ("winboat",):
            if (os.path.exists(b) or shutil.which(b)) and spawn([b]):
                return True
        return False


def _size(text):
    m = re.match(r"([\d.]+)\s*([KMGT]?i?B)", text.strip(), re.I)
    if not m:
        return 0
    mult = {"b": 1, "kb": 1e3, "kib": 1024, "mb": 1e6, "mib": 1024 ** 2, "gb": 1e9, "gib": 1024 ** 3,
            "tb": 1e12, "tib": 1024 ** 4}
    return float(m.group(1)) * mult.get(m.group(2).lower(), 1)


# ------------------------------------------------------------------ libvirt (virt-manager, GNOME Boxes)
LIBVIRT_STATES = {"1": "running", "2": "running", "3": "paused", "4": "stopping", "5": "off", "6": "off",
                  "7": "paused"}


def _domain_xml(path):
    """{"name", "title", "uuid", "mem"} from a libvirt domain definition."""
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        return None
    name = (root.findtext("name") or "").strip()
    if not name:
        return None
    mem = root.find("currentMemory") if root.find("currentMemory") is not None else root.find("memory")
    kib = 0
    if mem is not None:
        unit = (mem.get("unit") or "KiB").lower()
        mult = {"b": 1 / 1024, "bytes": 1 / 1024, "k": 1, "kib": 1, "m": 1024, "mib": 1024, "g": 1024 ** 2,
                "gib": 1024 ** 2}.get(unit, 1)
        try:
            kib = float(mem.text) * mult
        except (TypeError, ValueError):
            kib = 0
    return {"name": name, "title": (root.findtext("title") or "").strip(), "uuid": (root.findtext("uuid") or "").strip(),
            "mem": kib * 1024}


def _qemu_for(name=None, uuid=None):
    """The QEMU process running a libvirt machine (found by its -name guest=… or -uuid), or None."""
    for pid, comm, cmd in _procs():
        if not comm.startswith("qemu"):
            continue
        if uuid and f"-uuid {uuid}" in cmd:
            return pid
        if name and re.search(r"-name (guest=)?" + re.escape(name) + r"(,|\s|$)", cmd):
            return pid
    return None


def in_libvirt_group():
    """Controlling system machines without a password prompt needs the libvirt group (as virt-manager does)."""
    try:
        import grp
        gid = grp.getgrnam("libvirt").gr_gid
    except (KeyError, ImportError):
        return False
    return os.getuid() == 0 or gid in os.getgroups()


class Libvirt:
    """virt-manager's machines on the system connection, through virsh. Looking uses the read-only
    connection (no password prompt, ever); starting, stopping and pausing need you in the libvirt group.
    With a uri, another computer's (qemu+ssh://…): ssh must get in with a key, never a password."""
    kind = "libvirt"
    uri = "qemu:///system"

    def __init__(self, uri=None):
        if uri:
            self.uri = uri

    @property
    def remote(self):
        return "://" in self.uri and not self.uri.split("://", 1)[1].startswith("/")

    def conn(self):
        """The connection for virsh: another computer's never waits for a password."""
        if self.remote and "no_tty" not in self.uri:
            return self.uri + ("&" if "?" in self.uri else "?") + "no_tty=1"
        return self.uri

    def host(self):
        h = self.uri.split("://", 1)[1].split("/", 1)[0]
        return h.split("@")[-1] or "this PC"

    def virsh(self, read_only=False):
        return ["virsh"] + (["-r"] if read_only else []) + ["-c", self.conn()]

    def available(self):
        if self.remote:
            return bool(shutil.which("virsh"))
        return bool(shutil.which("virsh")) and (bool(shutil.which("virt-manager")) or os.path.exists("/run/libvirt"))

    def mid(self, name):
        return f"libvirt:{name}" if not self.remote else f"libvirt:{self.uri}:{name}"

    def machines(self):
        code, out, err = run(self.virsh(read_only=True) + ["domstats", "--state", "--balloon"], timeout=12 if self.remote else 6)
        if code != 0:
            raise RuntimeError((err or out).strip().splitlines()[-1] if (err or out).strip() else "virsh failed")
        found, cur = [], None
        for line in out.splitlines():
            m = re.match(r"Domain: '(.*)'", line.strip())
            if m:
                cur = {"name": m.group(1)}
                found.append(cur)
                continue
            if cur is not None and "=" in line:
                k, v = line.strip().split("=", 1)
                cur[k] = v
        return [machine(self.kind, self.mid(d["name"]), d["name"],
                        LIBVIRT_STATES.get(d.get("state.state"), "unknown"), domain=d["name"], uri=self.uri,
                        mem_total=float(d.get("balloon.maximum") or d.get("balloon.current") or 0) * 1024,
                        **({"where": f"virt-manager · {self.host()}"} if self.remote else {}))
                for d in found]

    def usage(self, m):
        if self.remote:
            return None                         # its process is on the other computer
        pid = _qemu_for(name=m.get("domain"))
        u = PROC_USE(pid) if pid else None
        if u is not None:
            u["mem_total"] = m.get("mem_total") or 0
        return u

    def act(self, m, action):
        if self.kind == "libvirt" and not self.remote and not in_libvirt_group():
            return False, "you need to be in the libvirt group (sudo usermod -aG libvirt $USER, then log out and in)"
        verb = {"start": "start", "stop": "shutdown", "pause": "suspend", "resume": "resume"}[action]
        code, out, err = run(self.virsh() + [verb, m["domain"]], timeout=30)
        return code == 0, (err or out).strip()

    def open(self, m):
        if shutil.which("virt-manager"):
            return spawn(["virt-manager", "--connect", self.uri, "--show-domain-console", m["domain"]])
        if shutil.which("virt-viewer"):
            return spawn(["virt-viewer", "--connect", self.uri, "--wait", m["domain"]])
        return False


class Session(Libvirt):
    """Your own QEMU machines (qemu:///session): GNOME Boxes from Fedora, or virt-manager's user session.
    Listed from their definitions; running ones from their QEMU process. virsh only to act."""
    kind = "session"
    uri = "qemu:///session"
    xml_dir = os.path.join(HOME, ".config/libvirt/qemu")

    def available(self):
        return bool(glob.glob(os.path.join(self.xml_dir, "*.xml")))

    def where(self):
        return "GNOME Boxes" if shutil.which("gnome-boxes") else "QEMU (your user)"

    def machines(self):
        out = []
        for path in sorted(glob.glob(os.path.join(self.xml_dir, "*.xml"))):
            d = _domain_xml(path)
            if not d:
                continue
            pid = _qemu_for(name=d["name"], uuid=d["uuid"])
            m = machine(self.kind, f"{self.kind}:{d['uuid'] or d['name']}", d["title"] or d["name"],
                        "running" if pid else "off", domain=d["name"], uuid=d["uuid"], mem_total=d["mem"],
                        where=self.where())
            if pid and self.kind == "session":  # its libvirt is up while one runs: ask if it's paused
                m["state"] = self.state_detail(m) or "running"
            out.append(m)
        return out

    def state_detail(self, m):
        """Paused or running (only virsh can tell): asked for the one that's expanded."""
        code, out, _ = run(self.virsh() + ["domstate", m["domain"]], timeout=6)
        s = out.strip().lower()
        return "paused" if s.startswith("paused") else ("running" if s.startswith("running") else None)

    def open(self, m):
        if shutil.which("gnome-boxes") and m.get("uuid"):
            return spawn(["gnome-boxes", "--open-uuid", m["uuid"]])
        return Libvirt.open(self, m)


class Boxes(Session):
    """GNOME Boxes from Flathub: its machines live in its sandbox. Listed from their definitions there;
    started, stopped and paused with the virsh that comes with it."""
    kind = "boxes"
    xml_dir = os.path.join(HOME, ".var/app", BOXES_APP, "config/libvirt/qemu")

    def available(self):
        return flatpak_installed(BOXES_APP) and bool(glob.glob(os.path.join(self.xml_dir, "*.xml")))

    def where(self):
        return "GNOME Boxes"

    def virsh(self):
        return ["flatpak", "run", "--command=virsh", BOXES_APP, "-c", self.uri]

    def open(self, m):
        return spawn(["flatpak", "run", BOXES_APP, "--open-uuid", m["uuid"]]) if m.get("uuid") else \
            spawn(["flatpak", "run", BOXES_APP])


# ------------------------------------------------------------------ VirtualBox
class VirtualBox:
    kind = "vbox"

    def available(self):
        return bool(shutil.which("VBoxManage"))

    def machines(self):
        code, out, err = run(["VBoxManage", "list", "vms"], timeout=8)
        if code != 0:
            raise RuntimeError((err or "VBoxManage failed").strip().splitlines()[-1])
        _c, running, _e = run(["VBoxManage", "list", "runningvms"], timeout=8)
        up = set(re.findall(r"\{([0-9a-f-]{36})\}", running))
        res = []
        for name, uuid in re.findall(r'^"(.*)" \{([0-9a-f-]{36})\}\s*$', out, re.M):
            m = machine("vbox", f"vbox:{uuid}", name, "running" if uuid in up else "off", uuid=uuid)
            if uuid in up:                     # "running" includes paused ones: ask which
                m["state"] = self.state_detail(m) or "running"
            res.append(m)
        return res

    def info(self, m):
        code, out, _ = run(["VBoxManage", "showvminfo", m["uuid"], "--machinereadable"], timeout=8)
        return dict(re.findall(r'^"?([\w/]+)"?="?(.*?)"?\s*$', out, re.M)) if code == 0 else {}

    def state_detail(self, m):
        st = self.info(m).get("VMState", "")
        return {"running": "running", "paused": "paused", "poweroff": "off", "saved": "saved",
                "aborted": "off", "starting": "starting", "stopping": "stopping"}.get(st)

    def _pids(self, m):
        return [pid for pid, comm, cmd in _procs()
                if comm in ("VBoxHeadless", "VirtualBoxVM", "VirtualBox") and m["uuid"] in cmd]

    def usage(self, m):
        pids = self._pids(m)
        u = PROC_USE(pids[0]) if pids else None
        if u is not None:
            try:
                u["mem_total"] = float(self.info(m).get("memory", 0)) * 1024 ** 2
            except ValueError:
                pass
        return u

    def act(self, m, action):
        cmd = {"start": ["VBoxManage", "startvm", m["uuid"], "--type", "gui"],
               "stop": ["VBoxManage", "controlvm", m["uuid"], "acpipowerbutton"],
               "pause": ["VBoxManage", "controlvm", m["uuid"], "pause"],
               "resume": ["VBoxManage", "controlvm", m["uuid"], "resume"]}[action]
        code, out, err = run(cmd, timeout=60)
        return code == 0, (err or out).strip()

    def open(self, m):
        gui = [pid for pid, comm, cmd in _procs() if comm == "VirtualBoxVM" and m["uuid"] in cmd]
        if gui:
            return raise_pids(gui)
        if m.get("state") in ("running", "paused"):
            return spawn(["VirtualBoxVM", "--startvm", m["uuid"], "--separate"])   # a window onto a headless one
        return spawn(["VBoxManage", "startvm", m["uuid"], "--type", "gui"])


# ------------------------------------------------------------------ VMware
def vmx_name(vmx):
    """A .vmx file's displayName, else its file name."""
    m = re.search(r'^displayName\s*=\s*"(.*)"', _read(vmx) or "", re.M)
    return m.group(1) if m else os.path.splitext(os.path.basename(vmx))[0]


def vbox_file(path):
    """(uuid, name) from a .vbox file, or (None, None)."""
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        return None, None
    for el in root.iter():
        if el.tag.endswith("Machine") and el.get("uuid"):
            return el.get("uuid").strip("{}"), el.get("name")
    return None, None


def vbox_register(path):
    """Register a .vbox file with VirtualBox (what its Add machine does): (machine, why)."""
    uuid, name = vbox_file(path)
    if not uuid:
        return None, "that isn't a VirtualBox machine file"
    code, out, err = run(["VBoxManage", "registervm", path], timeout=30)
    if code != 0 and "already" not in (err + out).lower():
        return None, (err or out).strip().splitlines()[-1] if (err or out).strip() else "VBoxManage failed"
    return machine("vbox", f"vbox:{uuid}", name or uuid, "off", uuid=uuid), ""


class VMware:
    kind = "vmware"
    inventory = os.path.join(HOME, ".vmware/inventory.vmls")

    def __init__(self):
        self.paused = set()           # vmrun can't say: remembered from what we did
        self.files = []               # .vmx files added by hand (not in VMware's library)

    def available(self):
        return bool(shutil.which("vmrun")) and (os.path.exists(self.inventory) or bool(self.files))

    def host(self):
        return ["-T", "ws"] if shutil.which("vmware") else ["-T", "player"]

    def machines(self):
        txt = _read(self.inventory) or ""
        items = {}
        for key, field, val in re.findall(r'^(vmlist\d+)\.(\w+)\s*=\s*"(.*)"\s*$', txt, re.M):
            items.setdefault(key, {})[field] = val
        code, out, _ = run(["vmrun"] + self.host() + ["list"], timeout=8)
        running = {line.strip() for line in out.splitlines()[1:] if line.strip().endswith(".vmx")}
        res = []
        listed = {it.get("config", "") for it in items.values()}
        for vmx in self.files:
            if vmx not in listed:
                items[vmx] = {"config": vmx, "DisplayName": vmx_name(vmx)}
        for it in items.values():
            vmx = it.get("config", "")
            if not vmx.endswith(".vmx"):
                continue                       # a folder in the library
            name = it.get("DisplayName") or os.path.splitext(os.path.basename(vmx))[0]
            state = ("paused" if vmx in self.paused else "running") if vmx in running else "off"
            if vmx not in running:
                self.paused.discard(vmx)
            res.append(machine("vmware", f"vmware:{vmx}", name, state if os.path.exists(vmx) else "missing", vmx=vmx))
        return res

    def usage(self, m):
        pids = [pid for pid, comm, cmd in _procs() if comm.startswith("vmware-vmx") and m["vmx"] in cmd]
        u = PROC_USE(pids[0]) if pids else None
        if u is not None:
            mm = re.search(r'^memsize\s*=\s*"(\d+)"', _read(m["vmx"]) or "", re.M)
            u["mem_total"] = int(mm.group(1)) * 1024 ** 2 if mm else 0
        return u

    def act(self, m, action):
        verb = {"start": ["start", m["vmx"], "gui"], "stop": ["stop", m["vmx"], "soft"],
                "pause": ["pause", m["vmx"]], "resume": ["unpause", m["vmx"]]}[action]
        code, out, err = run(["vmrun"] + self.host() + verb, timeout=120)
        if code == 0:
            (self.paused.add if action == "pause" else self.paused.discard)(m["vmx"])
        return code == 0, (err or out).strip()

    def open(self, m):
        for app in ("vmware", "vmplayer"):
            if shutil.which(app):
                return spawn([app, m["vmx"]])
        return False


# ------------------------------------------------------------------ Proxmox VE
SECRET_ATTRS = ("service", "orbs-proxmox", "server")


def secret_store(server_id, secret, label="Orbs: Proxmox API token"):
    """Into your keyring (KDE Wallet / Secret Service), handed over on stdin. Never written to a file."""
    code, out, err = run(["secret-tool", "store", "--label", label, *SECRET_ATTRS, server_id], input=secret, timeout=30)
    return code == 0, (err or out).strip()


def secret_lookup(server_id):
    code, out, _ = run(["secret-tool", "lookup", *SECRET_ATTRS, server_id], timeout=10)
    return out.rstrip("\n") if code == 0 and out else None


def secret_clear(server_id):
    run(["secret-tool", "clear", *SECRET_ATTRS, server_id], timeout=10)


def keyring_ready():
    return bool(shutil.which("secret-tool"))


class ProxmoxError(Exception):
    pass


def proxmox_call(server, method, path, secret=None, probe=False, timeout=6):
    """(json data, certificate fingerprint). The certificate must match server["fingerprint"], the one you
    trusted in Orb-it (Proxmox makes its own). probe=True only looks at the certificate: (None, fingerprint)."""
    host, port = server["host"], int(server.get("port") or 8006)
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE                   # checked by fingerprint below instead
    conn = http.client.HTTPSConnection(host, port, context=ctx, timeout=timeout)
    try:
        conn.connect()
        der = conn.sock.getpeercert(binary_form=True)
        fp = hashlib.sha256(der).hexdigest().upper()
        fp = ":".join(fp[i:i + 2] for i in range(0, len(fp), 2))
        if probe:
            return None, fp
        want = server.get("fingerprint") or ""
        if not want:
            raise ProxmoxError("its certificate hasn't been trusted in Orb-it yet")
        if want.upper() != fp:
            raise ProxmoxError("its certificate has changed since you trusted it")
        secret = secret if secret is not None else secret_lookup(server["id"])
        if not secret:
            raise ProxmoxError("no API token secret in your keyring")
        conn.request(method, "/api2/json" + path,
                     headers={"Authorization": f"PVEAPIToken={server['token_id']}={secret}"})
        r = conn.getresponse()
        body = r.read()
        if r.status == 401:
            raise ProxmoxError("the API token was refused")
        if r.status >= 400:
            raise ProxmoxError(f"{r.status} {r.reason}")
        return (json.loads(body or b"{}").get("data"), fp)
    except ProxmoxError:
        raise
    except (OSError, ssl.SSLError, http.client.HTTPException, ValueError) as e:
        raise ProxmoxError(str(e) or type(e).__name__)
    finally:
        conn.close()


class Proxmox:
    kind = "proxmox"

    def __init__(self, server):
        self.server = server
        self.cache = {}

    def available(self):
        return True

    def machines(self):
        data, _fp = proxmox_call(self.server, "GET", "/cluster/resources?type=vm")
        res = []
        for r in data or []:
            if r.get("template") or r.get("type") not in ("qemu", "lxc"):
                continue
            st = {"running": "running", "stopped": "off", "paused": "paused", "suspended": "paused"}.get(
                r.get("status"), "unknown")
            mid = f"proxmox:{self.server['id']}:{r.get('vmid')}"
            m = machine("proxmox", mid, r.get("name") or f"VM {r.get('vmid')}", st, node=r.get("node"),
                        vmtype=r.get("type"), vmid=r.get("vmid"), server=self.server["id"],
                        where=f"Proxmox · {r.get('node')}")
            self.cache[mid] = r
            res.append(m)
        return res

    def state_detail(self, m):
        if m.get("vmtype") != "qemu" or m.get("state") != "running":
            return None
        data, _ = proxmox_call(self.server, "GET", f"/nodes/{m['node']}/qemu/{m['vmid']}/status/current")
        return "paused" if (data or {}).get("qmpstatus") in ("paused", "suspended") else "running"

    def usage(self, m):
        r = self.cache.get(m["id"]) or {}
        if not r:
            return None
        return {"cpu": float(r.get("cpu") or 0) * 100, "cpu_of": int(r.get("maxcpu") or 0),
                "mem": float(r.get("mem") or 0), "mem_total": float(r.get("maxmem") or 0),
                "disk": float(r.get("disk") or 0), "disk_total": float(r.get("maxdisk") or 0)}

    def act(self, m, action):
        verb = {"start": "start", "stop": "shutdown", "pause": "suspend", "resume": "resume"}[action]
        try:
            proxmox_call(self.server, "POST", f"/nodes/{m['node']}/{m['vmtype']}/{m['vmid']}/status/{verb}",
                         timeout=15)
            return True, ""
        except ProxmoxError as e:
            return False, str(e)

    def open(self, m):
        s = self.server
        url = (f"https://{s['host']}:{int(s.get('port') or 8006)}/?console={'kvm' if m['vmtype'] == 'qemu' else 'lxc'}"
               f"&novnc=1&vmid={m['vmid']}&vmname={m['name']}&node={m['node']}&resize=off&cmd=")
        return spawn(["xdg-open", url])


# ------------------------------------------------------------------ all of them
LOCAL = [WinBoat, Libvirt, Session, Boxes, VirtualBox, VMware]


class Finder:
    """Looks for machines everywhere that's installed. Keeps one object per kind (VMware remembers what it
    paused), and the last problem each kind had."""
    def __init__(self):
        self.local = [cls() for cls in LOCAL]
        self.remote = {}
        self.problems = {}           # kind (or proxmox:id) -> why it couldn't be asked

    def backends(self, settings=None):
        settings = settings or load()
        for b in self.local:
            if b.kind == "vmware":
                b.files = list(settings.get("vmware_files") or [])
        out = [b for b in self.local if b.available()]
        hosts = list(settings.get("libvirt_hosts") or [])
        self.hosts = {u: self.hosts.get(u) or Libvirt(u) for u in hosts} if hasattr(self, "hosts") else \
            {u: Libvirt(u) for u in hosts}
        out += [b for b in self.hosts.values() if b.available()]
        servers = {s["id"]: s for s in settings["proxmox"]}
        for sid in list(self.remote):
            if sid not in servers:
                del self.remote[sid]
        for sid, s in servers.items():
            if sid not in self.remote or self.remote[sid].server != s:
                self.remote[sid] = Proxmox(s)
            out.append(self.remote[sid])
        return out

    def backend_for(self, m):
        if m["kind"] == "proxmox":
            return self.remote.get(m.get("server"))
        if m["kind"] == "libvirt" and m.get("uri") and m["uri"] in getattr(self, "hosts", {}):
            return self.hosts[m["uri"]]
        return next((b for b in self.local if b.kind == m["kind"]), None)

    def find(self, settings=None):
        """Every machine found: {id: machine}. Kinds that couldn't be asked are in self.problems."""
        found = {}
        for b in self.backends(settings):
            key = b.kind if b.kind != "proxmox" else f"proxmox:{b.server['id']}"
            if b.kind == "libvirt" and b.remote:
                key = f"libvirt:{b.uri}"
            try:
                for m in b.machines():
                    found[m["id"]] = m
                self.problems.pop(key, None)
            except Exception as e:
                self.problems[key] = str(e) or type(e).__name__
        return found

    def looked_at(self, settings=None):
        """(kinds that are installed, kinds that aren't): names, for telling what a search covered."""
        yes, no = [], []
        for b in self.local:
            (yes if b.available() else no).append(KIND_NAMES[b.kind])
        settings = settings or load()
        yes += [f"Proxmox {s.get('name') or s['host']}" for s in settings["proxmox"]]
        yes += [f"virt-manager on {Libvirt(u).host()}" for u in settings.get("libvirt_hosts") or []]
        return yes, no

    def exact_state(self, m):
        """Running or paused, for kinds whose list can't tell (Proxmox, GNOME Boxes from Flathub)."""
        b = self.backend_for(m)
        if b is None or m["state"] != "running" or m["kind"] not in ("proxmox", "boxes"):
            return m["state"]
        try:
            return b.state_detail(m) or m["state"]
        except Exception:
            return m["state"]

    def detail(self, m):
        """For the machine that's expanded: its exact state (paused?) and its use."""
        b = self.backend_for(m)
        if b is None:
            return m
        m = dict(m)
        try:
            if hasattr(b, "state_detail") and m["state"] in ("running", "paused", "off"):
                st = b.state_detail(m)
                if st:
                    m["state"] = st
        except Exception:
            pass
        try:
            m["usage"] = b.usage(m) if m["state"] in ("running", "paused") else None
        except Exception:
            m["usage"] = None
        return m

    def act(self, m, action):
        b = self.backend_for(m)
        if b is None:
            return False, "it can't be reached"
        try:
            return b.act(m, action)
        except Exception as e:
            return False, str(e)

    def open(self, m):
        b = self.backend_for(m)
        try:
            return bool(b and b.open(m))
        except Exception:
            return False


def report():
    """`orbs vms`: what's installed, what's found, and what you've chosen."""
    s = load()
    f = Finder()
    found = f.find(s)
    lines = []
    lines.append("Virtual machine software:")
    for b in f.local:
        lines.append(f"  {KIND_NAMES[b.kind]:<18} {'found' if b.available() else 'not installed / no machines'}")
    for sv in s["proxmox"]:
        lines.append(f"  Proxmox {sv.get('name') or sv['host']:<10} {sv['host']}:{sv.get('port', 8006)}")
    for k, why in f.problems.items():
        lines.append(f"  ! {KIND_NAMES.get(k.split(':')[0], k)}: {why}")
    added = {x["id"] for x in s["added"]}
    ignored = {x["id"] for x in s["ignored"]}
    lines.append("Machines:")
    for mid, m in found.items():
        mark = "in the panel" if mid in added else ("ignored" if mid in ignored else "not added yet")
        lines.append(f"  {m['name']:<24} {m['where']:<18} {STATE_NAMES.get(m['state'], m['state']):<10} {mark}")
    for x in s["added"]:
        if x["id"] not in found:
            lines.append(f"  {x['name']:<24} {KIND_NAMES.get(x['kind'], x['kind']):<18} not found right now")
    if not found and not s["added"]:
        lines.append("  none found")
    lines.append(f"Column in the panel: {'on' if s['show'] else 'off'} · ask about new ones: {'on' if s['ask'] else 'off'}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())

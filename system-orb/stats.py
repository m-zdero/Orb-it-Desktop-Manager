"""System and WinBoat statistics for the orb. Everything here is cheap file reads,
except WinBoat's HTTP call and the container stats command, which run off the
UI thread (see WinBoatProbe)."""
import glob
import json
import os
import re
import threading
import time
import urllib.request

PAGE = os.sysconf("SC_PAGE_SIZE")
NCPU = os.cpu_count() or 1


def _read(path, default=None):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return default


def _int(path, default=None):
    v = _read(path)
    try:
        return int(v.strip()) if v is not None else default
    except ValueError:
        return default


# ------------------------------------------------------------------ CPU
class Cpu:
    def __init__(self):
        self.prev = self._sample()

    @staticmethod
    def _sample():
        line = (_read("/proc/stat", "cpu 0 0 0 0") or "cpu 0").splitlines()[0]
        vals = [int(x) for x in line.split()[1:]]
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
        return sum(vals), idle

    def percent(self):
        total, idle = self._sample()
        pt, pi = self.prev
        self.prev = (total, idle)
        dt = total - pt
        return 0.0 if dt <= 0 else max(0.0, min(100.0, 100.0 * (dt - (idle - pi)) / dt))

    @staticmethod
    def total_jiffies():
        return Cpu._sample()[0]


def cpu_freq_ghz():
    vals = [_int(p) for p in glob.glob("/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq")]
    vals = [v for v in vals if v]
    if vals:
        return sum(vals) / len(vals) / 1e6
    mhz = re.findall(r"cpu MHz\s*:\s*([\d.]+)", _read("/proc/cpuinfo", "") or "")
    return sum(map(float, mhz)) / len(mhz) / 1000 if mhz else None


def _hwmon_by_name(names):
    for d in glob.glob("/sys/class/hwmon/hwmon*"):
        if (_read(os.path.join(d, "name"), "") or "").strip() in names:
            return d
    return None


def cpu_temp():
    """CPU temperature in °C, or None if no sensor can be found."""
    # 1. CPU driver sensors (AMD k10temp/zenpower, Intel coretemp, ARM)
    d = _hwmon_by_name({"k10temp", "zenpower", "coretemp", "cpu_thermal", "k8temp", "fam15h_power"})
    if d:
        preferred = ("Tctl", "Tdie", "Package id 0")
        best = None
        for lbl in sorted(glob.glob(os.path.join(d, "temp*_label"))):
            if (_read(lbl, "") or "").strip() in preferred:
                best = lbl.replace("_label", "_input")
                break
        v = _int(best or os.path.join(d, "temp1_input"))
        if v:
            return v / 1000
    # 2. kernel thermal zones (x86_pkg_temp on Intel, acpitz / k10temp zones elsewhere)
    zones = {}
    for z in glob.glob("/sys/class/thermal/thermal_zone*"):
        zones[(_read(os.path.join(z, "type"), "") or "").strip()] = z
    for t in ("x86_pkg_temp", "cpu-thermal", "cpu_thermal", "k10temp", "acpitz"):
        if t in zones:
            v = _int(os.path.join(zones[t], "temp"))
            if v and v > 0:
                return v / 1000
    # 3. any motherboard sensor that labels a CPU reading
    for lbl in glob.glob("/sys/class/hwmon/hwmon*/temp*_label"):
        if "cpu" in (_read(lbl, "") or "").lower():
            v = _int(lbl.replace("_label", "_input"))
            if v:
                return v / 1000
    return None


# ------------------------------------------------------------------ memory / disk / net / misc
def memory():
    m = {}
    for line in (_read("/proc/meminfo", "") or "").splitlines():
        k, _, rest = line.partition(":")
        try:
            m[k] = int(rest.split()[0]) * 1024
        except (IndexError, ValueError):
            pass
    total = m.get("MemTotal", 0)
    used = total - m.get("MemAvailable", m.get("MemFree", 0))
    return {"used": used, "total": total, "pct": 100 * used / total if total else 0,
            "swap_used": m.get("SwapTotal", 0) - m.get("SwapFree", 0), "swap_total": m.get("SwapTotal", 0)}


def disk(path="/"):
    try:
        s = os.statvfs(path)
    except OSError:
        return None
    total = s.f_blocks * s.f_frsize
    used = total - s.f_bfree * s.f_frsize
    return {"used": used, "total": total, "pct": 100 * used / total if total else 0}


SKIP_FS = {"squashfs", "iso9660", "tmpfs", "devtmpfs", "overlay", "udf"}


def skip_mount(path):
    """Boot partitions (/boot, /boot/efi, /efi) aren't drives you'd watch: never listed or given a ring."""
    return "/boot" in path or "/efi" in path
_fullest = [0.0, None]


def fullest_disk(max_age=15):
    """The fullest real drive: {"pct", "used", "total", "path"}, or None. A drive mounted in several places
    (btrfs subvolumes, bind mounts) counts once. Kept for max_age seconds: drives fill slowly."""
    import time as _t
    if _fullest[1] is not None and _t.monotonic() - _fullest[0] < max_age:
        return _fullest[1]
    best, seen = None, set()
    for line in (_read("/proc/mounts", "") or "").splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        dev, path, fs = parts[0], parts[1].replace("\\040", " "), parts[2]
        if not dev.startswith("/dev/") or dev.startswith(("/dev/loop", "/dev/zram")) or fs in SKIP_FS:
            continue
        if skip_mount(path) or dev in seen:
            continue
        seen.add(dev)
        d = disk(path)
        if d and d["total"] > 0 and (best is None or d["pct"] > best["pct"]):
            best = dict(d, path=path)
    _fullest[:] = [_t.monotonic(), best]
    return best


def _label_of(dev):
    """A drive's name (its filesystem label), if it has one."""
    try:
        real = os.path.realpath(dev)
        for link in glob.glob("/dev/disk/by-label/*"):
            if os.path.realpath(link) == real:
                return os.path.basename(link).encode().decode("unicode_escape")
    except OSError:
        pass
    return None


def drives():
    """Every real drive that's mounted (a drive mounted in several places counts once, at its first place):
    [{"path", "device", "label", "pct", "used", "total"}], by place."""
    out, seen = [], set()
    for line in (_read("/proc/mounts", "") or "").splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        dev, path, fs = parts[0], parts[1].replace("\\040", " "), parts[2]
        if not dev.startswith("/dev/") or dev.startswith(("/dev/loop", "/dev/zram")) or fs in SKIP_FS or dev in seen:
            continue
        if skip_mount(path):
            continue
        seen.add(dev)
        d = disk(path)
        if d and d["total"] > 0:
            out.append(dict(d, path=path, device=dev, label=_label_of(dev)))
    return sorted(out, key=lambda d: (d["path"] != "/", d["path"]))


def drive_at(path):
    """How full the drive mounted at path is, or None while it isn't mounted (unplugged)."""
    if not path or not os.path.ismount(path):
        return None
    d = disk(path)
    return dict(d, path=path) if d and d["total"] > 0 else None


def hottest_temp():
    """The hottest temperature sensor: (°C, its name), or (None, None)."""
    best = (None, None)
    for inp in glob.glob("/sys/class/hwmon/hwmon*/temp*_input"):
        v = _int(inp)
        if not v or not 1000 <= v <= 130000:          # unplugged or nonsense readings
            continue
        c = v / 1000
        if best[0] is None or c > best[0]:
            d = os.path.dirname(inp)
            chip = (_read(os.path.join(d, "name"), "") or "").strip()
            lbl = (_read(inp.replace("_input", "_label"), "") or "").strip()
            best = (c, " ".join(x for x in (chip, lbl) if x) or "sensor")
    return best


class Net:
    SKIP = ("lo", "veth", "docker", "br-", "virbr", "podman", "cni", "tun", "tap")

    def __init__(self):
        self.prev = (self._sample(), time.monotonic())

    def _sample(self):
        rx = tx = 0
        for line in (_read("/proc/net/dev", "") or "").splitlines()[2:]:
            name, _, rest = line.partition(":")
            name = name.strip()
            if name.startswith(self.SKIP):
                continue
            f = rest.split()
            if len(f) >= 9:
                rx += int(f[0]); tx += int(f[8])
        return rx, tx

    def rates(self):
        (prx, ptx), pt = self.prev
        (rx, tx), now = self._sample(), time.monotonic()
        self.prev = ((rx, tx), now)
        dt = max(now - pt, 1e-3)
        return max(0, rx - prx) / dt, max(0, tx - ptx) / dt


def uptime_seconds():
    v = _read("/proc/uptime", "0")
    try:
        return float(v.split()[0])
    except (ValueError, IndexError):
        return 0


# ------------------------------------------------------------------ GPU
class Gpu:
    """AMD through sysfs (no extra tools); NVIDIA through nvidia-smi, run async by the UI."""
    def __init__(self):
        self.amd = None
        best = -1
        for busy in glob.glob("/sys/class/drm/card[0-9]*/device/gpu_busy_percent"):
            dev = os.path.dirname(busy)
            vram = _int(os.path.join(dev, "mem_info_vram_total"), 0)
            if vram > best:                       # the card with most VRAM is the discrete one
                best, self.amd = vram, dev
        self.nvidia = None if self.amd else (os.path.exists("/usr/bin/nvidia-smi") or None)
        self.nv_last = None

    @property
    def present(self):
        return bool(self.amd or self.nvidia)

    def read(self):
        if self.amd:
            d = self.amd
            temp = None
            for t in glob.glob(os.path.join(d, "hwmon", "hwmon*", "temp1_input")):
                v = _int(t)
                temp = v / 1000 if v else None
            return {"pct": _int(os.path.join(d, "gpu_busy_percent"), 0),
                    "vram_used": _int(os.path.join(d, "mem_info_vram_used"), 0),
                    "vram_total": _int(os.path.join(d, "mem_info_vram_total"), 0),
                    "temp": temp}
        return self.nv_last

    @staticmethod
    def parse_nvidia(out):
        try:
            pct, used, total, temp = [float(x) for x in out.strip().splitlines()[0].split(",")]
            return {"pct": pct, "vram_used": used * 1024 * 1024, "vram_total": total * 1024 * 1024, "temp": temp}
        except Exception:
            return None

    NVIDIA_CMD = ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu",
                  "--format=csv,noheader,nounits"]


# ------------------------------------------------------------------ processes
class Procs:
    def __init__(self):
        self.prev = {}
        self.prev_total = Cpu.total_jiffies()

    def top(self, n=3):
        """Busiest programs since the last call, grouped by name: [(name, cpu%, rss_bytes)]."""
        total = Cpu.total_jiffies()
        dtotal = max(total - self.prev_total, 1)
        self.prev_total = total
        cur, by_name = {}, {}
        for p in os.listdir("/proc"):
            if not p.isdigit():
                continue
            raw = _read(f"/proc/{p}/stat")
            if not raw:
                continue
            try:
                name = raw[raw.index("(") + 1:raw.rindex(")")]
                f = raw[raw.rindex(")") + 2:].split()
                jiffies = int(f[11]) + int(f[12])
                rss = int(f[21]) * PAGE
            except (ValueError, IndexError):
                continue
            cur[p] = jiffies
            d = jiffies - self.prev.get(p, jiffies)
            agg = by_name.setdefault(name, [0, 0])
            agg[0] += d
            agg[1] += rss
        self.prev = cur
        rows = [(name, 100.0 * d / dtotal, rss) for name, (d, rss) in by_name.items()]
        rows.sort(key=lambda r: (r[1], r[2]), reverse=True)
        return rows[:n]


def rdp_windows():
    """How many WinBoat app windows (FreeRDP sessions) are open on this PC."""
    n = 0
    for p in os.listdir("/proc"):
        if p.isdigit() and (_read(f"/proc/{p}/comm", "") or "").strip() in ("xfreerdp", "xfreerdp3", "sdl-freerdp", "sdl-freerdp3", "wlfreerdp"):
            n += 1
    return n


# ------------------------------------------------------------------ WinBoat
WINDOWS_NAMES = {"11": "Windows 11 Pro", "11l": "Windows 11 LTSC", "11e": "Windows 11 Enterprise",
                 "10": "Windows 10 Pro", "10l": "Windows 10 LTSC", "10e": "Windows 10 Enterprise"}


class WinBoat:
    """Reads WinBoat's own guest API (the numbers on WinBoat's Home screen)."""
    def __init__(self):
        home = os.path.expanduser("~")
        data = os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local/share")
        self.dirs = [os.path.join(data, "winboat-app"), os.path.join(home, ".winboat")]
        self.reload_config()
        self.metrics = None
        self.online = False
        self.container = None          # {"cpu": % of this PC, "mem": bytes}
        self.busy = False

    def reload_config(self):
        self.port, self.cores, self.version, self.runtime, self.name = 47271, None, None, None, "WinBoat"
        self.candidates = [47271]
        self.port_ok = False
        self.token = None
        for d in self.dirs:
            for rt in ("docker", "podman"):
                txt = _read(os.path.join(d, f"{rt}-compose.yml"))
                if not txt:
                    continue
                self.runtime = rt
                # "47271:7148", or a range like "47280-47289:7148" (Docker picks one at start-up)
                m = re.search(r"(\d+)(?:-(\d+))?:7148\b", txt)
                if m:
                    lo = int(m.group(1))
                    hi = int(m.group(2)) if m.group(2) else lo
                    self.candidates = list(range(lo, hi + 1))
                    self.port = lo
                m = re.search(r"CPU_CORES['\"]?\s*[:=]\s*['\"]?(\d+)", txt)
                self.cores = int(m.group(1)) if m else None
                m = re.search(r"\bVERSION['\"]?\s*[:=]\s*['\"]?([0-9a-z]+)", txt)
                self.version = WINDOWS_NAMES.get(m.group(1), f"Windows {m.group(1)}") if m else None
                m = re.search(r"container_name['\"]?\s*:\s*['\"]?([\w.-]+)", txt)
                if m:
                    self.name = m.group(1)
                break
            tok = _read(os.path.join(d, "guest_token"))
            if tok and not self.token:
                self.token = tok.strip()
            if self.runtime:
                break

    def _get(self, path, timeout=1.5):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}")
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()

    def _published_port(self):
        """Ask Docker/Podman which host port the running container gave the guest API."""
        if not self.runtime:
            return None
        import subprocess
        try:
            out = subprocess.run([self.runtime, "port", self.name, "7148/tcp"], capture_output=True,
                                 text=True, timeout=2).stdout
        except Exception:
            return None
        m = re.search(r":(\d+)\s*$", out.strip().splitlines()[0]) if out.strip() else None
        return int(m.group(1)) if m else None

    def _find_port(self):
        """Port actually serving the API: what the container reports, else the first one that answers."""
        p = self._published_port()
        tries = ([p] if p else []) + [c for c in self.candidates if c != p]
        for port in tries:
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=0.4).read()
                self.port, self.port_ok = port, True
                return True
            except Exception:
                continue
        return False

    @staticmethod
    def app_running():
        """True while the WinBoat app itself is open. Its Windows container can keep running
        after the app is quit, and the column should follow the app, not the container."""
        for pid in os.listdir("/proc"):
            if not pid.isdigit():
                continue
            try:
                with open(f"/proc/{pid}/comm") as f:
                    if f.read().strip().lower() == "winboat":
                        return True
            except OSError:
                continue
        return False

    def poll_async(self, done):
        """Fetch /metrics in a thread; `done()` is called on the GTK thread afterwards."""
        if self.busy:
            return
        self.busy = True

        def work():
            if not self.app_running():
                self.online, self.metrics = False, None
                self.busy = False
                from gi.repository import GLib
                GLib.idle_add(lambda: (done(), False)[1])
                return
            try:
                if not self.port_ok and not self._find_port():
                    raise OSError("guest API not reachable")
                self.metrics = json.loads(self._get("/metrics"))
                self.online = True
            except Exception:
                try:                                   # API up but metrics refused (older guest / no token)
                    self._get("/health", timeout=1.0)
                    self.online = True
                except Exception:
                    self.online = False
                    self.metrics = None
                    self.port_ok = False          # look for the port again next time (it can change on restart)
            finally:
                self.busy = False
                from gi.repository import GLib
                GLib.idle_add(lambda: (done(), False)[1])
        threading.Thread(target=work, daemon=True).start()

    def stats_cmd(self):
        if not self.runtime:
            return None
        return [self.runtime, "stats", "--no-stream", "--format", "{{.CPUPerc}}|{{.MemUsage}}", self.name]

    def parse_stats(self, out):
        try:
            cpu, mem = out.strip().splitlines()[0].split("|")
            cpu = float(cpu.strip().rstrip("%")) / NCPU          # docker/podman: 100% = one core
            used = mem.split("/")[0].strip()
            m = re.match(r"([\d.]+)\s*([KMGT]?i?B)", used, re.I)
            mult = {"b": 1, "kb": 1e3, "kib": 1024, "mb": 1e6, "mib": 1024 ** 2, "gb": 1e9, "gib": 1024 ** 3,
                    "tb": 1e12, "tib": 1024 ** 4}
            self.container = {"cpu": cpu, "mem": float(m.group(1)) * mult.get(m.group(2).lower(), 1)}
        except Exception:
            self.container = None


# ------------------------------------------------------------------ formatting
def fmt_bytes(n, digits=1):
    for unit, size in (("TB", 1e12), ("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
        if n >= size:
            return f"{n / size:.{digits}f} {unit}"
    return f"{int(n)} B"


def fmt_gib(n):
    return f"{n / 1024 ** 3:.1f}"


def fmt_rate(n):
    return fmt_bytes(n, 1 if n >= 1e6 else 0) + "/s"


def fmt_uptime(s):
    d, s = divmod(int(s), 86400)
    h, s = divmod(s, 3600)
    m = s // 60
    if d:
        return f"Up {d} d {h} h"
    return f"Up {h} h {m} min" if h else f"Up {m} min"

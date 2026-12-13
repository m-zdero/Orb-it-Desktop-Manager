// Workspace orb helper
// Sends the workspace orb (a small GTK app) the windows of every virtual desktop:
// where they are, which desktops they're on, and whether they're minimised, so it
// can draw its previews. It only reads; it never changes anything.

const SERVICE = "org.customizations.WorkspaceOrb";
const PATH = "/WorkspaceOrb";
const IFACE = "org.customizations.WorkspaceOrb";

function list(x) {
    const out = [];
    if (!x) return out;
    for (let i = 0; i < x.length; i++) out.push(x[i]);
    return out;
}

function snapshot() {
    const active = workspace.activeWindow;
    const wins = [];
    for (const w of list(workspace.stackingOrder)) {          // bottom to top
        if (!w || !w.normalWindow || w.skipTaskbar) continue;
        const g = w.frameGeometry;
        wins.push({
            cap: String(w.caption || ""),
            cls: String(w.resourceClass || ""),
            app: String(w.desktopFileName || ""),
            all: !!w.onAllDesktops,
            desks: list(w.desktops).map(function (d) { return String(d.id); }),
            x: g.x, y: g.y, w: g.width, h: g.height,
            min: !!w.minimized,
            act: w === active
        });
    }
    const sg = workspace.virtualScreenGeometry;
    return JSON.stringify({
        cur: workspace.currentDesktop ? String(workspace.currentDesktop.id) : "",
        desks: list(workspace.desktops).map(function (d) { return { id: String(d.id), name: String(d.name) }; }),
        screen: { x: sg.x, y: sg.y, w: sg.width, h: sg.height },
        wins: wins
    });
}

function push() {
    try {
        callDBus(SERVICE, PATH, IFACE, "Update", snapshot());
    } catch (e) {
        print("workspace-orb: " + e);
    }
}

// many changes arrive in bursts (dragging a window); send once things settle
const pending = new QTimer();
pending.singleShot = true;
pending.interval = 150;
pending.timeout.connect(push);
function later() { pending.start(); }

function watch(w) {
    if (!w) return;
    ["frameGeometryChanged", "desktopsChanged", "minimizedChanged", "captionChanged"].forEach(function (s) {
        try { if (w[s]) w[s].connect(later); } catch (e) {}
    });
}

list(workspace.stackingOrder).forEach(watch);
workspace.windowAdded.connect(function (w) { watch(w); later(); });
workspace.windowRemoved.connect(later);
workspace.windowActivated.connect(later);
workspace.currentDesktopChanged.connect(later);
workspace.desktopsChanged.connect(later);
try { workspace.virtualScreenGeometryChanged.connect(later); } catch (e) {}

// also every 5 s, so the orb catches up if it (re)starts after KWin
const beat = new QTimer();
beat.interval = 5000;
beat.timeout.connect(push);
beat.start();
push();

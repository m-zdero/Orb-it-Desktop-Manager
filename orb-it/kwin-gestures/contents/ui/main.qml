// Orb-it's touchpad gestures, in KWin. Which ones, and what each does, is in kwinrc: [Script-orbit-gestures] Gestures,
// as FINGERS:DIRECTION:COMPONENT:SHORTCUT, with | between them. Each presses one of KDE's global shortcuts.
import QtQuick
import QtQml
import org.kde.kwin

Item {
    id: all

    readonly property var wanted: String(KWin.readConfig("Gestures", "")).split("|").map(g => g.split(":"))
        .filter(g => g.length === 4 && Number(g[0]) >= 2 && Number(g[0]) <= 5)
        .map(g => ({ fingers: Number(g[0]), way: g[1], path: "/component/" + g[2].replace(/[^A-Za-z0-9]/g, "_"), name: g[3] }))

    function those(way) { return wanted.filter(g => g.way === way) }
    function go(g) {
        press.path = g.path
        press.arguments = [g.name]
        press.call()
    }

    DBusCall {
        id: press
        service: "org.kde.kglobalaccel"
        dbusInterface: "org.kde.kglobalaccel.Component"
        method: "invokeShortcut"
    }

    // (one for each direction, as KWin wants it known from the start)
    Instantiator {
        model: all.those("down")
        delegate: SwipeGestureHandler {
            required property var modelData
            direction: SwipeGestureHandler.Direction.Down
            fingerCount: modelData.fingers
            onActivated: all.go(modelData)
        }
    }
    Instantiator {
        model: all.those("left")
        delegate: SwipeGestureHandler {
            required property var modelData
            direction: SwipeGestureHandler.Direction.Left
            fingerCount: modelData.fingers
            onActivated: all.go(modelData)
        }
    }
    Instantiator {
        model: all.those("up")
        delegate: SwipeGestureHandler {
            required property var modelData
            direction: SwipeGestureHandler.Direction.Up
            fingerCount: modelData.fingers
            onActivated: all.go(modelData)
        }
    }
    Instantiator {
        model: all.those("right")
        delegate: SwipeGestureHandler {
            required property var modelData
            direction: SwipeGestureHandler.Direction.Right
            fingerCount: modelData.fingers
            onActivated: all.go(modelData)
        }
    }
    Instantiator {
        model: all.those("pinchout")
        delegate: PinchGestureHandler {
            required property var modelData
            direction: PinchGestureHandler.Direction.Expanding
            fingerCount: modelData.fingers
            onActivated: all.go(modelData)
        }
    }
    Instantiator {
        model: all.those("pinchin")
        delegate: PinchGestureHandler {
            required property var modelData
            direction: PinchGestureHandler.Direction.Contracting
            fingerCount: modelData.fingers
            onActivated: all.go(modelData)
        }
    }
}

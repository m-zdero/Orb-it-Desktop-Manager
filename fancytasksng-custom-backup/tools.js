/* eslint-disable */
// @ts-nocheck
/*
    SPDX-FileCopyrightText: 2026 Vitaliy Elin <daydve@smbit.pro>
    SPDX-FileCopyrightText: 2023-2024 Fushan Wen <qydwhotmail@gmail.com>
    SPDX-FileCopyrightText: 2024 ivan tkachenko <me@ratijas.tk>
    SPDX-FileCopyrightText: 2020-2023 Nate Graham <nate@kde.org>
    SPDX-FileCopyrightText: 2022-2023 Alexandra <alexankitty@gmail.com>
    SPDX-FileCopyrightText: 2023 Marco Martin <notmart@gmail.com>
    SPDX-FileCopyrightText: 2012-2016 Eike Hein <hein@kde.org>

    SPDX-License-Identifier: GPL-2.0-or-later
*/

.pragma library
.import org.kde.taskmanager as TaskManager
.import org.kde.plasma.core as PlasmaCore // Needed by TaskManager

// Can't be `let`, or else QML counterpart won't be able to assign to it.
var taskManagerInstanceCount = 0;

// ---------------------------------------------------------------------------
// Split dock: two Fancy Tasks widgets in one panel share the running apps.
//
// The left/right assignment is worked out in ONE place (splitRecompute) and
// stored; each dock's filter only reads it (splitAccepts). Filters must not
// change shared state, because Qt calls them in no guaranteed order.
// Groups are per containment (panel), so docks on other screens don't mix.
// ---------------------------------------------------------------------------
var splitGroups = {};

function _splitGroup(cid) {
    if (!splitGroups[cid]) {
        splitGroups[cid] = { instances: {}, side: {}, orderL: [], orderR: [], pinned: {}, pending: false,
                             rules: _splitRules("") };
    }
    return splitGroups[cid];
}

// "applications:org.kde.kate.desktop", "file:///…/org.kde.kate.desktop?iconData=…",
// "org.kde.kate" -> "org.kde.kate"
function splitNormalize(value) {
    let s = String(value || "");
    if (!s) return "";
    const q = s.indexOf("?");
    if (q !== -1) s = s.substring(0, q);
    if (s.indexOf("applications:") === 0) s = s.substring("applications:".length);
    const slash = s.lastIndexOf("/");
    if (slash !== -1) s = s.substring(slash + 1);
    if (s.length > 8 && s.substring(s.length - 8) === ".desktop") s = s.substring(0, s.length - 8);
    try { s = decodeURIComponent(s); } catch (e) {}
    return s.toLowerCase();
}

// ---- layout rules (set in Orb-it: Launchpad → Dock; kept in each dock's splitRules setting) ----------
//   sides:   {app: "L" | "R"}   running apps that always go to that side
//   place:   where a new app goes: "shorter" (the side with fewer icons), "left", "right" or "kind"
//   kinds:   {app: "L" | "R"}   with place "kind": each app's side from its kind (Orb-it works it out)
//   balance: true: keep the two sides within one icon (moving the newest across); false: an app stays put
//   order:   "edge": a new app goes at the outer end of its side; "centre": next to the middle
function _splitRules(text) {
    let r = {};
    try { r = JSON.parse(String(text || "")) || {}; } catch (e) { r = {}; }
    const side = v => (v === "L" || v === "R") ? v : null;
    const map = m => {
        const out = {};
        if (m && typeof m === "object") {
            for (const k in m) { const s = side(m[k]); if (s) out[splitNormalize(k)] = s; }
        }
        return out;
    };
    return {
        sides: map(r.sides),
        place: ["shorter", "left", "right", "kind"].indexOf(r.place) !== -1 ? r.place : "shorter",
        kinds: map(r.kinds),
        balance: r.balance !== false,
        order: r.order === "centre" ? "centre" : "edge"
    };
}

function splitSetRules(cid, text) {
    const g = _splitGroup(cid);
    const was = JSON.stringify(g.rules);
    g.rules = _splitRules(text);
    if (JSON.stringify(g.rules) !== was) splitScheduleRecompute(cid);
}

function splitRegister(cid, pid, inst) {
    _splitGroup(cid).instances[pid] = inst;
}

function splitUnregister(cid, pid) {
    const g = splitGroups[cid];
    if (!g) return;
    delete g.instances[pid];
    delete g.pinned[pid];
}

// Left/right by on-screen position, not by creation order.
function _splitOrdered(g) {
    const ids = Object.keys(g.instances);
    ids.sort((a, b) => {
        let xa = 0, xb = 0;
        try { xa = g.instances[a].x(); } catch (e) {}
        try { xb = g.instances[b].x(); } catch (e) {}
        return xa === xb ? (Number(a) - Number(b)) : (xa - xb);
    });
    return ids;
}

// ---- keyboard focus across the split docks (Meta+Space) --------------------
// The stops the arrow keys walk through, left to right on screen: each dock, plus
// the app launcher (Kickoff) in the same panel, slotted in by its position.
// Any dock can find the launcher; the first one that does provides its stop.
function _splitFocusStops(g) {
    const ids = _splitOrdered(g);
    const stops = ids.map(id => ({ id: id, inst: g.instances[id] }));
    for (const id of ids) {
        let l = null;
        try { l = g.instances[id].launcher(); } catch (e) {}
        if (!l) continue;
        let lx = NaN;
        try { lx = l.x(); } catch (e) {}
        if (isNaN(lx)) continue;
        let k = stops.findIndex(s => { try { return s.inst.x() > lx; } catch (e) { return false; } });
        if (k < 0) k = stops.length;
        stops.splice(k, 0, { id: "launcher", inst: l });
        break;
    }
    return stops;
}
// Focus the left-most stop: first icon of the left dock (unless something already has focus).
function splitFocusFirst(cid) {
    const g = splitGroups[cid];
    if (!g) return false;
    const stops = _splitFocusStops(g);
    for (const s of stops) {
        try { if (s.inst.hasFocus()) return true; } catch (e) {}
    }
    for (const s of stops) {
        try { if (s.inst.focusEdge(1)) return true; } catch (e) {}
    }
    return false;
}

// Which half of the dock asked for the keyboard (Meta+Space), so either half can give it back.
function splitSetKeyboardOwner(cid, pid) {
    _splitGroup(cid).keyboardOwner = pid;
}
// While the launcher's menu is open from the keyboard, keyboard mode stays on so the
// (auto-hiding) panel stays up; it ends when the menu closes.
function splitSetLauncherOpen(cid, open) {
    _splitGroup(cid).launcherOpen = !!open;
}
function splitLauncherOpen(cid) {
    const g = splitGroups[cid];
    return !!(g && g.launcherOpen);
}
function splitExitKeyboard(cid) {
    const g = splitGroups[cid];
    if (!g || !g.keyboardOwner) return;
    const inst = g.instances[g.keyboardOwner];
    g.keyboardOwner = null;
    try { if (inst) inst.exitKeyboard(); } catch (e) {}
}

// Arrow keys ran off the end of one dock: continue in the next dock that way.
function splitFocusNeighbor(cid, pid, dir) {
    const g = splitGroups[cid];
    if (!g) return false;
    const stops = _splitFocusStops(g);
    const from = stops.findIndex(s => s.id === pid);
    for (let i = from + dir; from >= 0 && i >= 0 && i < stops.length; i += dir) {
        try { if (stops[i].inst.focusEdge(dir)) return true; } catch (e) {}
    }
    return false;
}

function _rowKeys(model, r) {
    const idx = model.index(r, 0);
    const launcher = splitNormalize(model.data(idx, TaskManager.AbstractTasksModel.LauncherUrlWithoutIcon));
    const app = splitNormalize(model.data(idx, TaskManager.AbstractTasksModel.AppId));
    const isLauncher = model.data(idx, TaskManager.AbstractTasksModel.IsLauncher) === true;
    const display = String(model.data(idx, Qt.DisplayRole) || "");
    return { launcher: launcher, app: app, isLauncher: isLauncher, key: app || launcher || display };
}

function _isPinnedIn(set, rk) {
    return !!((rk.launcher && set[rk.launcher]) || (rk.app && set[rk.app]));
}

function splitRecompute(cid) {
    const g = splitGroups[cid];
    if (!g) return;
    g.pending = false;
    const ids = _splitOrdered(g);
    g.leftId = ids.length >= 2 ? ids[0] : null;
    g.rightId = ids.length >= 2 ? ids[ids.length - 1] : null;

    // pinned launchers per dock, normalized for exact comparison
    for (const id of ids) {
        const set = {};
        const list = g.instances[id].launchers() || [];
        for (let i = 0; i < list.length; i++) {
            const n = splitNormalize(list[i]);
            if (n) set[n] = true;
        }
        g.pinned[id] = set;
    }

    if (ids.length >= 2) {
        const pinnedAny = Object.assign({}, g.pinned[g.leftId], g.pinned[g.rightId]);
        // every running, unpinned app across both docks' models
        const present = {};
        const ordered = [];
        for (const id of ids) {
            const model = g.instances[id].model;
            if (!model) continue;
            const n = model.rowCount();
            for (let r = 0; r < n; r++) {
                const rk = _rowKeys(model, r);
                if (rk.isLauncher || _isPinnedIn(pinnedAny, rk) || !rk.key || present[rk.key]) continue;
                present[rk.key] = true;
                ordered.push(rk.key);
            }
        }
        // forget apps that closed
        for (const k in g.side) {
            if (!present[k]) delete g.side[k];
        }
        g.orderL = g.orderL.filter(k => g.side[k] === "L");
        g.orderR = g.orderR.filter(k => g.side[k] === "R");

        const pinL = Object.keys(g.pinned[g.leftId]).length;
        const pinR = Object.keys(g.pinned[g.rightId]).length;
        const totalL = () => pinL + g.orderL.length;
        const totalR = () => pinR + g.orderR.length;
        const rules = g.rules || _splitRules("");
        const fixed = k => rules.sides[k] || null;      // an app with a side of its own: never moved across
        const put = (k, s) => {
            if (g.side[k] === s) return;
            if (g.side[k] === "L") g.orderL = g.orderL.filter(x => x !== k);
            if (g.side[k] === "R") g.orderR = g.orderR.filter(x => x !== k);
            g.side[k] = s;
            (s === "L" ? g.orderL : g.orderR).push(k);
        };
        const fresh = [];

        // an app given a side (in Orb-it) goes there, even if it was running already
        for (const k of ordered) {
            if (fixed(k) && g.side[k] && g.side[k] !== fixed(k)) { put(k, fixed(k)); fresh.push(k); }
        }
        // new apps: their own side, else where the rules say (by default the shorter side)
        for (const k of ordered) {
            if (g.side[k]) continue;
            let s = fixed(k);
            if (!s && rules.place === "left") s = "L";
            if (!s && rules.place === "right") s = "R";
            if (!s && rules.place === "kind") s = rules.kinds[k] || null;
            if (!s) s = totalL() <= totalR() ? "L" : "R";
            put(k, s);
            fresh.push(k);
        }
        // keep the two sides within one icon of each other (the newest that may move goes across)
        if (rules.balance) {
            const across = (from, to) => {
                const list = from === "L" ? g.orderL : g.orderR;
                for (let i = list.length - 1; i >= 0; i--) {
                    if (!fixed(list[i])) { put(list[i], to); return true; }
                }
                return false;
            };
            while (totalL() - totalR() >= 2 && across("L", "R")) {}
            while (totalR() - totalL() >= 2 && across("R", "L")) {}
        }
        // "centre": each new app next to the middle of the dock, rather than at its outer end
        if (rules.order === "centre") {
            for (const k of fresh) {
                const inst = g.instances[g.side[k] === "L" ? g.leftId : g.rightId];
                try { if (inst && inst.toCentre) inst.toCentre(k); } catch (e) {}
            }
        }
    }

    for (const id of ids) {
        const proxy = g.instances[id].proxy;
        if (proxy) proxy.invalidateFilter();
    }
}

function splitScheduleRecompute(cid) {
    const g = splitGroups[cid];
    if (!g || g.pending) return;
    g.pending = true;
    Qt.callLater(() => splitRecompute(cid));
}

// Read-only: does this row belong in dock `pid`?
function splitAccepts(cid, pid, launcherNorm, appNorm, isLauncher, display) {
    const g = splitGroups[cid];
    if (!g || !g.leftId || !g.rightId) return true;           // only one dock: show everything
    if (isLauncher) return true;                               // a launcher row only exists in its own dock
    if (pid !== g.leftId && pid !== g.rightId) return true;
    const mine = g.pinned[pid] || {};
    const other = g.pinned[pid === g.leftId ? g.rightId : g.leftId] || {};
    const rk = { launcher: launcherNorm, app: appNorm };
    if (_isPinnedIn(mine, rk)) return true;
    if (_isPinnedIn(other, rk)) return false;
    const key = appNorm || launcherNorm || display;
    const side = g.side[key];
    if (side === undefined) {
        splitScheduleRecompute(cid);                           // new app: assign it, then re-filter
        return pid === g.leftId;
    }
    return side === (pid === g.leftId ? "L" : "R");
}

function activateNextPrevTask(anchor, next, wheelSkipMinimized, tasks, groupOnly) {
    let taskIndexList = [];
    const activeTaskIndex = tasks.tasksModel.activeTask;

    const collectTasksFromGroup = (modelIndex) => {
        for (let j = 0; j < tasks.tasksModel.rowCount(modelIndex); ++j) {
            const childModelIndex = tasks.tasksModel.makeModelIndex(modelIndex.row, j);
            const childHidden = tasks.tasksModel.data(childModelIndex, TaskManager.AbstractTasksModel.IsHidden);
            if (!wheelSkipMinimized || !childHidden) {
                taskIndexList.push(childModelIndex);
            }
        }
    };

    if (groupOnly) {
        if (anchor && anchor.model && anchor.model.IsGroupParent) {
            collectTasksFromGroup(anchor.modelIndex());
        } else {
            return;
        }
    } else {
        // We subtract 1 from length because the last child is usually an invisible spacer or highlight item
        for (let i = 0; i < tasks.taskList.children.length - 1; ++i) {
            const task = tasks.taskList.children[i];
            if (!task.model || task.model.IsLauncher || task.model.IsStartup) {
                continue;
            }
            if (task.model.IsGroupParent) {
                collectTasksFromGroup(task.modelIndex());
            } else if (!wheelSkipMinimized || !task.model.IsHidden) {
                taskIndexList.push(task.modelIndex());
            }
        }
    }

    if (!taskIndexList.length) {
        return;
    }

    let target = taskIndexList[0];

    for (let i = 0; i < taskIndexList.length; ++i) {
        // Compare model indices. In QML/JS they might need special comparison or use a key
        if (tasks.tasksModel.data(taskIndexList[i], TaskManager.AbstractTasksModel.AppId) === tasks.tasksModel.data(activeTaskIndex, TaskManager.AbstractTasksModel.AppId) &&
            tasks.tasksModel.data(taskIndexList[i], TaskManager.AbstractTasksModel.WinIdList)[0] === tasks.tasksModel.data(activeTaskIndex, TaskManager.AbstractTasksModel.WinIdList)[0]) {
            
            if (next) {
                target = taskIndexList[(i + 1) % taskIndexList.length];
            } else {
                target = taskIndexList[(i - 1 + taskIndexList.length) % taskIndexList.length];
            }
            break;
        }
    }

    tasks.tasksModel.requestActivate(target);
}

function activateTask(index, model, modifiers, task, plasmoid, tasks, windowViewAvailable) {
    if (modifiers & Qt.ShiftModifier) {
        tasks.tasksModel.requestNewInstance(index);
        return;
    }
    // Publish delegate geometry again if there are more than one task manager instance
    if (taskManagerInstanceCount >= 2) {
        tasks.tasksModel.requestPublishDelegateGeometry(task.modelIndex(), task.getGlobalRect(), task);
    }

    if (model.IsGroupParent) {
        // Option 1 (default): Cycle through this group's tasks
        // ====================================================
        // If the grouped task does not include the currently active task, bring
        // forward the most recently used task in the group according to the
        // Stacking order.
        // Otherwise cycle through all tasks in the group without paying attention
        // to the stacking order, which otherwise would change with every click
        if (plasmoid.configuration.groupedTaskVisualization === 0) {
            let childTaskList = [];
            let highestStacking = -1;
            let lastUsedTask = undefined;

            // Build list of child tasks and get stacking order data for them
            for (let i = 0; i < tasks.tasksModel.rowCount(index); ++i) {
                const childTaskModelIndex = tasks.tasksModel.makeModelIndex(index.row, i);
                childTaskList.push(childTaskModelIndex);
                const stacking = tasks.tasksModel.data(childTaskModelIndex, TaskManager.AbstractTasksModel.StackingOrder);
                if (stacking > highestStacking) {
                    highestStacking = stacking;
                    lastUsedTask = childTaskModelIndex;
                }
            }

            // If the active task is from a different app from the group that
            // was clicked on switch to the last-used task from that app.
            if (!childTaskList.some(index => tasks.tasksModel.data(index, TaskManager.AbstractTasksModel.IsActive))) {
                tasks.tasksModel.requestActivate(lastUsedTask);
            } else {
                // If the active task is already among in the group that was
                // activated, cycle through all tasks according to the order of
                // the immutable model index so the order doesn't change with
                // every click.
                for (let j = 0; j < childTaskList.length; ++j) {
                    const childTask = childTaskList[j];
                    if (tasks.tasksModel.data(childTask, TaskManager.AbstractTasksModel.IsActive)) {
                        // Found the current task. Activate the next one
                        let nextTask = j + 1;
                        if (nextTask >= childTaskList.length) {
                            nextTask = 0;
                        }
                        tasks.tasksModel.requestActivate(childTaskList[nextTask]);
                        break;
                    }
                }
            }
        }

        // Option 2: show tooltips for all child tasks
        // ===========================================
        else if (plasmoid.configuration.groupedTaskVisualization === 1) {
            if (tasks.toolTipOpenedByClick) {
                tasks.toolTipOpenedByClick.closeTooltip();
            } else {
                tasks.toolTipOpenedByClick = task;
                tasks.currentHoveredTask = task;
                task.toolTipOpen = true;
                tasks.toolTipAreaItem = task;
            }
        }

        // Option 3: show Window View for all child tasks
        // ==================================================
        // Make sure the Window View effect is  are actually enabled though;
        // if not, fall through to the next option.
        else if (plasmoid.configuration.groupedTaskVisualization === 2 && windowViewAvailable) {
            task.closeTooltip();
            tasks.activateWindowView(model.WinIdList);
        }

        // Option 4: show textual list (now using text tooltips instead of GroupDialog)
        // ========================================
        // This is also the final fallback option if Window View
        // is chosen but not actually available
        else {
            if (tasks.toolTipOpenedByClick) {
                tasks.toolTipOpenedByClick.closeTooltip();
            } else {
                tasks.toolTipOpenedByClick = task;
                tasks.currentHoveredTask = task;
                task.toolTipOpen = true;
                tasks.toolTipAreaItem = task;
            }
        }
    } else {
        if (model.IsMinimized) {
            tasks.tasksModel.requestToggleMinimized(index);
            tasks.tasksModel.requestActivate(index);
        } else if (model.IsActive && plasmoid.configuration.minimizeActiveTaskOnClick) {
            tasks.tasksModel.requestToggleMinimized(index);
        } else {
            tasks.tasksModel.requestActivate(index);
        }
    }
}

function taskPrefix(prefix, location) {
    let effectivePrefix;

    switch (location) {
        case PlasmaCore.Types.LeftEdge:
            effectivePrefix = "west-" + prefix;
            break;
        case PlasmaCore.Types.TopEdge:
            effectivePrefix = "north-" + prefix;
            break;
        case PlasmaCore.Types.RightEdge:
            effectivePrefix = "east-" + prefix;
            break;
        default:
            effectivePrefix = "south-" + prefix;
    }
    return [effectivePrefix, prefix];
}

function taskPrefixHovered(prefix, location, config) {
    return [
        ...taskPrefix((prefix || "launcher") + "-hover", location, config),
        ...prefix ? taskPrefix("hover", location, config) : [],
        ...taskPrefix(prefix, location, config),
    ];
}

/**
 * Resolve the base indicator color based on configuration flags.
 * Shared between production Indicators.qml and config LivePreview.qml.
 *
 * @param {bool} useAccent - indicatorAccentColor config flag
 * @param {bool} useDominant - indicatorDominantColor config flag
 * @param {color} accentColor - Kirigami.Theme.highlightColor (or equivalent)
 * @param {color} dominantColor - tinted icon dominant color
 * @param {color} customColor - indicatorCustomColor config value
 * @returns {color} The resolved base color
 */
function resolveIndicatorBaseColor(useAccent, useDominant, accentColor, dominantColor, customColor) {
    if (useAccent) {
        return accentColor;
    } else if (useDominant) {
        return dominantColor;
    }
    return customColor;
}

/**
 * Calculate the average color based on the Kirigami ImageColors palette swatches weighted by their ratios.
 * Falls back to the raw image average if palette is empty or ratios are zero.
 *
 * @param {list} palette - The palette array from Kirigami.ImageColors
 * @param {color} fallbackAvg - The average property from Kirigami.ImageColors
 * @returns {color} The calculated palette-weighted average color
 */
function getAveragePaletteColor(palette, fallbackAvg) {
    if (!palette || palette.length === 0) {
        return fallbackAvg;
    }
    
    let totalRatio = 0;
    let r = 0, g = 0, b = 0;
    
    for (let i = 0; i < palette.length; ++i) {
        let swatch = palette[i];
        let c = Qt.color(swatch.color);
        let ratio = swatch.ratio;
        
        r += c.r * ratio;
        g += c.g * ratio;
        b += c.b * ratio;
        totalRatio += ratio;
    }
    
    if (totalRatio === 0) {
        return fallbackAvg;
    }
    
    return Qt.rgba(r / totalRatio, g / totalRatio, b / totalRatio, 1.0);
}

/**
 * Harmonize a raw icon color (whether average or dominant) with the theme background.
 * Adjusts saturation and limits lightness to fit perfectly in dark/light panels.
 *
 * @param {color} iconColor - The color to harmonize (e.g. average or dominant)
 * @param {color} dominantColor - The dominant color from Kirigami.ImageColors
 * @param {color} themeBgColor - Kirigami.Theme.backgroundColor
 * @param {bool} isAverageMode - True if using the average color mode
 * @returns {color} The harmonized color
 */
function harmonizeIconColor(iconColor, dominantColor, themeBgColor, isAverageMode) {
    let c = Qt.color(iconColor);
    let dom = Qt.color(dominantColor);
    let bg = Qt.color(themeBgColor);
    
    // Check if the current theme is dark
    let isDark = (bg.r + bg.g + bg.b) / 3 < 0.5;
    
    let targetHue = c.hslHue;
    let targetSat = c.hslSaturation;
    let targetLight = c.hslLightness;
    
    let blendHue = dom.hslHue >= 0 ? dom.hslHue : targetHue;
    let blendSat = dom.hslSaturation >= 0 ? dom.hslSaturation : targetSat;
    
    if (isAverageMode) {
        // Average mode can yield muddy/desaturated mixtures due to linear RGB mixing.
        // We restore pure hue definition by using the dominant hue, which is highly clean.
        if (blendHue >= 0) {
            targetHue = blendHue;
            targetSat = Math.max(targetSat, blendSat * 0.8);
        }
    }
    
    // Cap/adjust lightness based on whether the theme is dark or light
    if (isDark) {
        // Dark theme: cap lightness so the card forms a deep, elegant dark tint.
        // Warm colors (red, orange, yellow, magenta/pink) need a slightly higher lightness
        // limit (up to 30%) to prevent them from becoming an ugly muddy brown/olive.
        let maxLight = 0.22;
        let hueDegrees = targetHue * 360;
        if (hueDegrees >= 0 && (hueDegrees < 75 || hueDegrees > 315)) {
            maxLight = 0.30;
        }
        
        if (targetLight > maxLight) {
            targetLight = maxLight;
        } else if (targetLight < 0.12) {
            targetLight = 0.12;
        }
    } else {
        // Light theme: boost lightness to 88% - 95% and limit saturation for soft, clean pastel tints
        if (targetLight < 0.88) {
            targetLight = 0.88;
        } else if (targetLight > 0.95) {
            targetLight = 0.95;
        }
        if (targetSat > 0.30) {
            targetSat = 0.30;
        }
    }
    
    return Qt.hsla(targetHue, targetSat, targetLight, 1.0);
}

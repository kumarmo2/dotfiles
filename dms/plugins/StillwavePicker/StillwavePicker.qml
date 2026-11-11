import QtQuick
import Quickshell
import Quickshell.Io
import qs.Services

Item {
    id: root

    property var pluginService: null
    property var entries: ({})
    property double lastScan: 0
    readonly property string pluginId: "stillwavePicker"
    readonly property string defaultVideoDirectory: Quickshell.env("HOME") + "/dev/kumarmo2/wallpaper-engine-zig/dbz"
    property string videoDirectory: defaultVideoDirectory
    // resolvedUrl keeps the helper next to the plugin, even when deployed via symlink.
    readonly property string catalogPath: decodeURIComponent(String(Qt.resolvedUrl("catalog.py")).replace(/^file:\/\//, ""))

    function reloadVideoDirectory() {
        const saved = pluginService ? pluginService.loadPluginData(pluginId, "videoDirectory", "") : "";
        const directory = (saved || "").trim() || defaultVideoDirectory;
        if (directory === videoDirectory)
            return;
        videoDirectory = directory;
        entries = {};
        lastScan = 0;
        if (catalog.running)
            catalog.running = false;
        refreshLauncher();
    }

    onPluginServiceChanged: reloadVideoDirectory()
    Component.onCompleted: reloadVideoDirectory()

    Connections {
        target: root.pluginService
        function onPluginDataChanged(changedPluginId) {
            if (changedPluginId === root.pluginId)
                root.reloadVideoDirectory();
        }
    }

    function getItems(query) {
        // Refresh on subsequent openings/searches, without recursively restarting
        // a scan when asynchronous thumbnail updates refresh the launcher.
        if (!catalog.running && Date.now() - lastScan > 10000) {
            lastScan = Date.now();
            entries = {};
            catalog.scanDirectory = videoDirectory;
            catalog.command = ["python3", root.catalogPath, videoDirectory];
            catalog.running = true;
        }
        const needle = (query || "").trim().toLowerCase();
        return Object.values(entries).filter(item =>
            !needle || (item.name + " " + item.comment).toLowerCase().includes(needle)
        );
    }

    function executeItem(item) {
        if (!item || !item.action || selection.running)
            return;
        selection.command = [Quickshell.env("HOME") + "/.local/bin/stillwave", "set-video", "--", item.action];
        selection.running = true;
    }

    function refreshLauncher() {
        if (pluginService)
            pluginService.requestLauncherUpdate(pluginId);
    }

    // Batch rapid catalog updates instead of rerendering once per entry.
    Timer {
        id: refreshTimer
        interval: 150
        onTriggered: root.refreshLauncher()
    }

    Process {
        id: catalog
        property string scanDirectory: ""
        stdout: SplitParser {
            splitMarker: "\n"
            onRead: line => {
                if (catalog.scanDirectory !== root.videoDirectory)
                    return;
                try {
                    const item = JSON.parse(line);
                    root.entries[item.id] = item;
                    if (!refreshTimer.running)
                        refreshTimer.start();
                } catch (error) {
                    console.warn("Stillwave picker: invalid catalog entry:", error);
                }
            }
        }
        stderr: SplitParser {
            splitMarker: "\n"
            onRead: line => console.warn("Stillwave picker:", line)
        }
        onExited: (exitCode, exitStatus) => {
            const stale = scanDirectory !== root.videoDirectory;
            root.lastScan = stale ? 0 : Date.now();
            root.refreshLauncher();
            if (!stale && exitCode !== 0)
                ToastService.showError("Stillwave picker", "Could not load wallpapers; see DMS logs.");
        }
    }

    Process {
        id: selection
        property string errors: ""
        stderr: SplitParser {
            splitMarker: "\n"
            onRead: line => { selection.errors += line + " "; }
        }
        onStarted: errors = ""
        onExited: (exitCode, exitStatus) => {
            if (exitCode !== 0)
                ToastService.showError("Stillwave picker", errors.trim() || "Could not change wallpaper.");
        }
    }
}

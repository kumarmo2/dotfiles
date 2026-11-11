import QtQuick
import Quickshell
import qs.Common
import qs.DCommon.Widgets
import qs.Modals.FileBrowser
import qs.Modules.Plugins

PluginSettings {
    id: settings
    pluginId: "stillwavePicker"

    Column {
        id: directorySetting
        width: parent.width
        spacing: Theme.spacingS
        property string directory: ""

        // PluginSettings calls loadValue after its service is injected and on updates.
        function loadValue() {
            directory = settings.loadValue("videoDirectory", "");
        }

        StyledText {
            text: "Wallpaper directory"
            font.pixelSize: Theme.fontSizeMedium
            font.weight: Font.Medium
            color: Theme.surfaceText
        }

        StyledText {
            width: parent.width
            text: directorySetting.directory || "Using the default wallpaper directory"
            font.pixelSize: Theme.fontSizeSmall
            color: Theme.surfaceVariantText
            wrapMode: Text.WrapAnywhere
        }

        Row {
            spacing: Theme.spacingS

            DButton {
                text: "Choose folder"
                iconName: "folder_open"
                onClicked: {
                    folderBrowser.active = true;
                    if (!folderBrowser.item)
                        return;
                    const path = directorySetting.directory;
                    folderBrowser.item.startPath = path.startsWith("~/")
                        ? Quickshell.env("HOME") + path.substring(1) : path;
                    folderBrowser.item.open();
                }
            }

            DButton {
                text: "Use default"
                visible: directorySetting.directory !== ""
                onClicked: settings.saveValue("videoDirectory", "")
            }
        }
    }

    LazyLoader {
        id: folderBrowser
        active: false

        FileBrowserModal {
            browserTitle: "Choose wallpaper directory"
            bucket: "stillwavePicker"
            mode: "openFolder"
            showHiddenFiles: true
            onAccepted: paths => {
                if (paths.length > 0) {
                    // Saving reloads launcher plugins; let the picker close first.
                    const selected = paths[0];
                    Qt.callLater(() => settings.saveValue("videoDirectory", selected));
                }
            }
        }
    }
}

import QtQuick 2.15
import QtQuick.Window 2.15

// The Headline's settings in a window of their own, from the line at the top edge (its tools on
// the way up). From the taskbar the panel shows them on its back instead (Panel.qml).
Window {
    id: settingsWindow
    objectName: "headlineSettings"
    property var theme: ({})
    property int baseFont: 13

    flags: Qt.Dialog | Qt.WindowStaysOnTopHint
    title: qsTr("SEITON - Settings")
    color: theme.panel || "#202124"
    width: 440
    height: page.implicitHeight + 32

    function read() { page.read() }
    function openCentered() {
        read()
        x = Screen.virtualX + (Screen.width - width) / 2
        y = Screen.virtualY + (Screen.height - height) / 3
        show()
        raise()
        requestActivate()
    }

    SettingsPage {
        id: page
        x: 16
        y: 16
        width: settingsWindow.width - 32
        theme: settingsWindow.theme
        baseFont: settingsWindow.baseFont
        onDone: settingsWindow.close()
    }
}

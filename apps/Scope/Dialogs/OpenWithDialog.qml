import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../js/PathUtils.js" as PathUtils

// Open with: the programs the system names for this kind of file (the same list every file
// browser shows), optionally as the default from now on; or a command of one's own.
Dialog {
    id: root
    objectName: "openWithDialog"
    required property var window
    property var found: ({ mime: "", apps: [] })
    title: qsTr("Open with ...")
    modal: true
    focus: true
    standardButtons: Dialog.Ok | Dialog.Cancel
    anchors.centerIn: Overlay.overlay
    width: Math.max(460, Math.round(window.width * 0.34))
    height: Math.min(implicitHeight, Math.round(window.height * 0.85))
    Overlay.modal: Rectangle {
        color: "black"
        opacity: 0.38
    }
    background: Rectangle {
        radius: 16
        color: window.dialogPanelBg
        border.color: window.dialogPanelBorder
        border.width: 2
    }
    onAboutToShow: {
        found = window.hasBackend() ? backend.appsForEntry(window.pendingOpenWithPath) : ({ mime: "", apps: [] })
        var apps = found.apps || []
        appList.picked = apps.length > 0 ? apps[0].id : ""
        alwaysBox.checked = false
        ownCommand.text = ""
    }
    onOpened: window._setDialogButtonText(root, Dialog.Ok, qsTr("Open"))
    onAccepted: {
        var path = window.pendingOpenWithPath
        var command = ownCommand.text.trim()
        if (command !== "") {
            if (!window.performOpenWith(path, command))
                window.showReport(qsTr("Could not open the file with the chosen program."))
        } else if (appList.picked !== "") {
            if (alwaysBox.checked) {
                var made = backend.setDefaultApp(path, appList.picked)
                if (!made.ok) window.showReport(qsTr("Could not make it the default."))
            }
            var done = backend.openWithApp(path, appList.picked)
            if (!done.ok)
                window.showReport(done.reason === "permission"
                    ? qsTr("The rights of this project do not allow opening it.")
                    : qsTr("Could not open the file with the chosen program."))
        }
        window.pendingOpenWithPath = ""
    }
    onRejected: window.pendingOpenWithPath = ""

    contentItem: ScrollView {
        id: scroller
        clip: true
        contentWidth: availableWidth
        implicitHeight: body.implicitHeight
        ColumnLayout {
            id: body
            width: scroller.availableWidth
            spacing: 8
            Label {
                Layout.fillWidth: true
                text: qsTr("Open “%1” with:").arg(PathUtils.basename(window.pendingOpenWithPath))
                wrapMode: Text.WordWrap
                color: window.dialogTextStrong
            }
            AppList {
                id: appList
                objectName: "appList"
                Layout.fillWidth: true
                window: root.window
                apps: root.found.apps || []
                onActivated: root.accept()
            }
            CheckBox {
                id: alwaysBox
                objectName: "alwaysBox"
                visible: (root.found.apps || []).length > 0
                text: qsTr("Always open %1 files with it").arg(root.found.mime || "")
            }
            Label {
                text: qsTr("Or a command of your own:")
                color: window.dialogTextMuted
            }
            TextField {
                id: ownCommand
                objectName: "ownCommand"
                Layout.fillWidth: true
                placeholderText: qsTr("e.g. code, kate, libreoffice")
                selectByMouse: true
                color: window.dialogInputText
                placeholderTextColor: window.dialogInputPlaceholder
                background: Rectangle {
                    radius: 12
                    color: window.dialogInputBg
                    border.color: window.dialogInputBorder
                    border.width: 2
                }
                Keys.onReturnPressed: root.accept()
                Keys.onEnterPressed: root.accept()
            }
        }
    }
}

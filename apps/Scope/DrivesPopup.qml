import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "js/FormatUtils.js" as FormatUtils

// The drive list from the button next to C ("Designdocument File browser.md", step 3):
// USB sticks, disks and network places with free space and an eject button, then
// "Connect to server …". A click opens a drive (mounting it first when needed).
Popup {
    id: root
    objectName: "drivesPopup"
    required property var window
    property var drives: []
    padding: 8
    width: Math.max(360, Math.round(window.width * 0.3))
    background: Rectangle {
        radius: 12
        color: window.dialogPanelBg
        border.color: window.dialogPanelBorder
        border.width: 1
    }
    onAboutToShow: if (window.hasBackend()) backend.refreshDrives()

    contentItem: ColumnLayout {
        spacing: 4
        Repeater {
            model: root.drives
            delegate: Rectangle {
                id: row
                Layout.fillWidth: true
                implicitHeight: rowLayout.implicitHeight + 10
                radius: 8
                color: rowArea.containsMouse ? window.dialogInputBg : "transparent"
                Component.onCompleted: objectName = "drive_" + index
                MouseArea {
                    id: rowArea
                    anchors.fill: parent
                    hoverEnabled: true
                    onClicked: { root.close(); window.openDrive(modelData) }
                }
                RowLayout {
                    id: rowLayout
                    anchors.fill: parent
                    anchors.leftMargin: 6
                    anchors.rightMargin: 4
                    spacing: 8
                    Image {
                        source: "image://theme/" + ((modelData.icons || [])[0] || "drive-harddisk")
                        sourceSize.width: 24
                        sourceSize.height: 24
                        Layout.preferredWidth: 24
                        Layout.preferredHeight: 24
                        opacity: modelData.mounted ? 1.0 : 0.5
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        Label {
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                            text: modelData.name
                            color: window.dialogTextStrong
                        }
                        Rectangle {  // free space as a thin bar
                            visible: modelData.total > 0
                            Layout.fillWidth: true
                            height: 4
                            radius: 2
                            color: window.dialogInputBorder
                            Rectangle {
                                height: parent.height
                                radius: 2
                                width: parent.width * Math.min(1, Math.max(0, 1 - modelData.free / modelData.total))
                                color: (modelData.free / modelData.total) < 0.1 ? "#c0392b" : window.dialogTextMuted
                            }
                        }
                        Label {
                            text: modelData.total > 0
                                ? qsTr("%1 free of %2").arg(FormatUtils.formatBytes(modelData.free)).arg(FormatUtils.formatBytes(modelData.total))
                                : (modelData.mounted ? "" : qsTr("not mounted"))
                            visible: text !== ""
                            color: window.dialogTextMuted
                            font.pixelSize: Math.round(window.baseFont * 0.85)
                        }
                    }
                    ToolButton {
                        objectName: "eject"
                        visible: modelData.mounted && (modelData.canEject || modelData.canUnmount)
                        text: "⏏"
                        ToolTip.visible: hovered
                        ToolTip.text: modelData.canEject ? qsTr("Eject") : qsTr("Unmount")
                        onClicked: { root.close(); window.ejectDrive(modelData) }
                    }
                }
            }
        }
        Label {
            visible: root.drives.length === 0
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: window.drivesAvailable ? qsTr("No drives connected.")
                                         : qsTr("Drives need GIO (python3-gi) on this computer.")
            color: window.dialogTextMuted
        }
        Rectangle { Layout.fillWidth: true; height: 1; color: window.dialogPanelBorder }
        ItemDelegate {
            Layout.fillWidth: true
            text: qsTr("Connect to server …")
            enabled: window.drivesAvailable
            onClicked: { root.close(); window.openConnectServer() }
        }
    }
}

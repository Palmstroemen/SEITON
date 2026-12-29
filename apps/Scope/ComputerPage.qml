import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "js/FormatUtils.js" as FormatUtils

// "This computer" above the first folder of the path ("Designdocument File browser.md",
// step 3): the home folder, the projects and every drive as tiles, and "Connect to server".
Rectangle {
    id: root
    objectName: "computerPage"
    required property var window
    property var drives: []
    property string homePath: ""
    property string projectsPath: ""
    property int tile: 150
    // The file list's colours (it lies over it).
    property color textColor: window.dialogTextStrong
    property color mutedColor: window.dialogTextMuted
    property color lineColor: window.dialogPanelBorder
    property color hoverColor: window.dialogInputBg
    color: window.dialogPanelBg
    radius: 12

    readonly property var places: {
        var out = []
        if (homePath) out.push({ name: homePath.split("/").pop(), path: homePath, icons: ["user-home"],
                                 mounted: true, total: -1, place: true })
        if (projectsPath && projectsPath !== homePath)
            out.push({ name: projectsPath.split("/").pop(), path: projectsPath, icons: ["folder"],
                       mounted: true, total: -1, place: true })
        return out.concat(drives)
    }

    Label {
        id: heading
        x: 16
        y: 12
        text: qsTr("This computer")
        color: root.textColor
        font.pixelSize: Math.round(window.baseFont * 1.2)
        font.bold: true
    }

    Flow {
        anchors.top: heading.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: 16
        spacing: 12
        Repeater {
            model: root.places
            delegate: Rectangle {
                width: root.tile
                height: Math.round(root.tile * 0.8)
                radius: 10
                color: tileArea.containsMouse ? root.hoverColor : "transparent"
                border.color: root.lineColor
                Component.onCompleted: objectName = "tile_" + index
                MouseArea {
                    id: tileArea
                    anchors.fill: parent
                    hoverEnabled: true
                    onClicked: modelData.place ? window.goIntoFolder(modelData.path) : window.openDrive(modelData)
                }
                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 8
                    spacing: 4
                    Image {
                        Layout.alignment: Qt.AlignHCenter
                        source: "image://theme/" + ((modelData.icons || [])[0] || "drive-harddisk")
                        sourceSize.width: 40
                        sourceSize.height: 40
                        opacity: modelData.mounted ? 1.0 : 0.5
                    }
                    Label {
                        Layout.fillWidth: true
                        horizontalAlignment: Text.AlignHCenter
                        elide: Text.ElideMiddle
                        text: modelData.name
                        color: root.textColor
                    }
                    Rectangle {
                        visible: modelData.total > 0
                        Layout.fillWidth: true
                        height: 4
                        radius: 2
                        color: root.lineColor
                        Rectangle {
                            height: parent.height
                            radius: 2
                            width: parent.width * Math.min(1, Math.max(0, 1 - modelData.free / modelData.total))
                            color: (modelData.free / modelData.total) < 0.1 ? "#c0392b" : root.mutedColor
                        }
                    }
                    Label {
                        Layout.fillWidth: true
                        horizontalAlignment: Text.AlignHCenter
                        visible: text !== ""
                        text: modelData.total > 0 ? qsTr("%1 free").arg(FormatUtils.formatBytes(modelData.free))
                                                  : (modelData.mounted ? "" : qsTr("not mounted"))
                        color: root.mutedColor
                        font.pixelSize: Math.round(window.baseFont * 0.85)
                    }
                }
                ToolButton {
                    visible: !modelData.place && modelData.mounted && (modelData.canEject || modelData.canUnmount)
                    anchors.top: parent.top
                    anchors.right: parent.right
                    text: "⏏"
                    ToolTip.visible: hovered
                    ToolTip.text: modelData.canEject ? qsTr("Eject") : qsTr("Unmount")
                    onClicked: window.ejectDrive(modelData)
                }
            }
        }
        Rectangle {
            objectName: "connectTile"
            visible: window.drivesAvailable
            width: root.tile
            height: Math.round(root.tile * 0.8)
            radius: 10
            color: connectArea.containsMouse ? root.hoverColor : "transparent"
            border.color: root.lineColor
            MouseArea {
                id: connectArea
                anchors.fill: parent
                hoverEnabled: true
                onClicked: window.openConnectServer()
            }
            ColumnLayout {
                anchors.centerIn: parent
                Image {
                    Layout.alignment: Qt.AlignHCenter
                    source: "image://theme/network-server"
                    sourceSize.width: 40
                    sourceSize.height: 40
                }
                Label {
                    text: qsTr("Connect to server …")
                    color: root.textColor
                }
            }
        }
    }
}

import QtQuick 2.15
import QtQuick.Controls 2.15

// The drives button next to C ("Designdocument File browser.md", step 3): opens the drive
// list; a dot while a removable drive or a network place is there.
Rectangle {
    id: root
    objectName: "drivesButton"
    property int size: 32
    property color pill: "#333"
    property color pillBorder: "#555"
    property color dot: "#d9a441"
    property bool hasRemovable: false
    signal activated(var anchor)
    width: size
    height: size
    radius: 6
    color: pill
    border.color: pillBorder
    Image {
        anchors.centerIn: parent
        width: Math.round(root.size * 0.62)
        height: width
        sourceSize.width: width
        sourceSize.height: height
        source: "image://theme/drive-harddisk"
    }
    Rectangle {
        visible: root.hasRemovable
        width: Math.max(6, Math.round(root.size * 0.22))
        height: width
        radius: width / 2
        color: root.dot
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 2
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        onClicked: root.activated(root)
    }
    ToolTip.visible: area.containsMouse
    ToolTip.delay: 600
    ToolTip.text: qsTr("Drives")
}

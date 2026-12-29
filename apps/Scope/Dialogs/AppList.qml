import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

// The programs for a kind of file, as the system lists them for every file browser
// (core/mime_apps.py): the default first, then those made for the kind, then related ones.
// One row can be picked; actionText adds a button per row (e.g. "Make default").
ColumnLayout {
    id: root
    required property var window
    property var apps: []
    property string picked: ""
    property string actionText: ""
    signal activated(string appId)
    signal action(string appId)
    spacing: 2

    Repeater {
        model: root.apps
        delegate: Rectangle {
            id: row
            Layout.fillWidth: true
            implicitHeight: rowLayout.implicitHeight + 8
            radius: 8
            readonly property bool related: modelData.fits === "related"
            color: root.picked === modelData.id ? window.dialogInputBg : "transparent"
            border.color: root.picked === modelData.id ? window.dialogInputBorder : "transparent"
            Component.onCompleted: objectName = "app_" + modelData.id
            RowLayout {
                id: rowLayout
                anchors.fill: parent
                anchors.leftMargin: 6
                anchors.rightMargin: 6
                spacing: 8
                Image {
                    source: modelData.icon ? "image://theme/" + modelData.icon : ""
                    sourceSize.width: 22
                    sourceSize.height: 22
                    Layout.preferredWidth: 22
                    Layout.preferredHeight: 22
                }
                Label {
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    text: modelData.name
                    color: row.related ? window.dialogTextMuted : window.dialogTextStrong
                    font.bold: !!modelData.isDefault
                }
                Label {
                    visible: !!modelData.isDefault
                    text: qsTr("default")
                    color: window.dialogTextMuted
                }
                Button {
                    visible: root.actionText !== "" && !modelData.isDefault
                    text: root.actionText
                    onClicked: root.action(modelData.id)
                }
            }
            MouseArea {
                anchors.fill: parent
                z: -1
                onClicked: root.picked = modelData.id
                onDoubleClicked: { root.picked = modelData.id; root.activated(modelData.id) }
            }
        }
    }
    Label {
        visible: root.apps.length === 0
        text: qsTr("The system knows no program for this kind of file.")
        color: window.dialogTextMuted
        wrapMode: Text.WordWrap
        Layout.fillWidth: true
    }
}

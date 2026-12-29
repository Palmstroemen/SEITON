import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

// Names that already exist where something is pasted ("Designdocument File browser.md",
// step 1): one answer for the whole paste. Replace puts the old one into the trash.
Dialog {
    id: root
    objectName: "transferConflictDialog"
    required property var window
    property var names: []
    signal chosen(string policy)
    title: qsTr("Already there")
    modal: true
    focus: true
    anchors.centerIn: Overlay.overlay
    width: Math.max(460, Math.round(window.width * 0.35))
    Overlay.modal: Rectangle { color: "black"; opacity: 0.38 }
    background: Rectangle {
        radius: 16
        color: window.dialogPanelBg
        border.color: window.dialogPanelBorder
        border.width: 2
    }
    closePolicy: Popup.CloseOnEscape

    contentItem: ColumnLayout {
        spacing: 10
        Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            color: window.dialogTextStrong
            text: root.names.length === 1
                ? qsTr("“%1” is already here.").arg(root.names[0])
                : qsTr("%1 names are already here:").arg(root.names.length)
        }
        Label {
            Layout.fillWidth: true
            visible: root.names.length > 1
            wrapMode: Text.WordWrap
            color: window.dialogTextMuted
            text: root.names.slice(0, 6).join(", ") + (root.names.length > 6 ? " …" : "")
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            color: window.dialogTextMuted
            font.pixelSize: Math.round(window.baseFont * 0.9)
            text: qsTr("Replacing puts the old one into the trash.")
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 8
            Button {
                objectName: "conflictKeepBoth"
                text: qsTr("Keep both")
                highlighted: true
                onClicked: { root.close(); root.chosen("keep_both") }
            }
            Button {
                objectName: "conflictSkip"
                text: qsTr("Skip")
                onClicked: { root.close(); root.chosen("skip") }
            }
            Button {
                objectName: "conflictReplace"
                text: qsTr("Replace")
                onClicked: { root.close(); root.chosen("replace") }
            }
            Button {
                text: qsTr("Cancel")
                onClicked: { root.close(); root.chosen("") }
            }
        }
    }
}

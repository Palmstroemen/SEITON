import QtQuick 2.15
import QtQuick.Controls 2.15

// Before a Markdown file is built where more people read than its source (seiton render,
// docs/Designdokument.md "Exporting fixes what the exporter sees ... But it says what is in
// it"): a note, not a question of permission - one click goes on.
Dialog {
    id: root
    required property var window
    property string sourcePath: ""
    property string format: ""
    property string note: ""

    title: qsTr("Before it is made")
    modal: true
    focus: true
    standardButtons: Dialog.Ok | Dialog.Cancel
    anchors.centerIn: Overlay.overlay
    width: Math.max(480, Math.round(window.width * 0.36))
    Overlay.modal: Rectangle { color: "black"; opacity: 0.38 }
    background: Rectangle {
        radius: 16
        color: window.dialogPanelBg
        border.color: window.dialogPanelBorder
        border.width: 2
    }

    function openFor(path, fmt, text) {
        sourcePath = path
        format = fmt
        note = text
        open()
    }

    onOpened: {
        window._setDialogButtonText(root, Dialog.Ok, qsTr("Make it anyway"))
        window._setDialogButtonText(root, Dialog.Cancel, qsTr("Cancel"))
    }
    onAccepted: window.startRender(sourcePath, format)

    contentItem: Text {
        width: Math.max(120, root.width - 32)
        text: root.note
        wrapMode: Text.WordWrap
        color: window.dialogTextStrong
        font.pixelSize: window.baseFont
    }
}

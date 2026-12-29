import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

// Connect to a server (step 3): one address, then the desktop does the rest (GIO/gvfs);
// a password is asked by the desktop's own dialog. The place then shows under the drives.
Dialog {
    id: root
    objectName: "connectServerDialog"
    required property var window
    title: qsTr("Connect to server")
    modal: true
    focus: true
    standardButtons: Dialog.Ok | Dialog.Cancel
    anchors.centerIn: Overlay.overlay
    width: Math.max(460, Math.round(window.width * 0.34))
    Overlay.modal: Rectangle { color: "black"; opacity: 0.38 }
    background: Rectangle {
        radius: 16
        color: window.dialogPanelBg
        border.color: window.dialogPanelBorder
        border.width: 2
    }
    readonly property bool valid: /^(smb|sftp|ssh|ftp|ftps|dav|davs|nfs|afp):\/\/[^\s\/]+/.test(address.text.trim())
    onOpened: {
        window._setDialogButtonText(root, Dialog.Ok, qsTr("Connect"))
        address.forceActiveFocus()
        address.selectAll()
    }
    onAccepted: {
        if (!valid) return
        window.connectToServer(address.text.trim())
    }
    contentItem: ColumnLayout {
        spacing: 8
        TextField {
            id: address
            objectName: "serverAddress"
            Layout.fillWidth: true
            placeholderText: "smb://nas/share  ·  sftp://user@host/  ·  davs://cloud.example.org/"
            selectByMouse: true
            color: window.dialogInputText
            placeholderTextColor: window.dialogInputPlaceholder
            background: Rectangle {
                radius: 12
                color: window.dialogInputBg
                border.color: window.dialogInputBorder
                border.width: 2
            }
            Keys.onReturnPressed: if (root.valid) root.accept()
            Keys.onEnterPressed: if (root.valid) root.accept()
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: qsTr("Windows shares (smb), SSH (sftp), WebDAV (davs), FTP. A password is asked by the desktop.")
            color: window.dialogTextMuted
            font.pixelSize: Math.round(window.baseFont * 0.9)
        }
    }
}

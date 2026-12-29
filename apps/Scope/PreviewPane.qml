import QtQuick 2.15
import QtQuick.Controls 2.15

// The preview pane at the right of the file list ("Designdocument File browser.md", step 4;
// F7 as in Nemo). It shows what core/file_preview.describe found of the selected entry:
// a picture, the first page of a PDF, Markdown rendered, a text file, a folder's count.
// The left edge is dragged to make it wider or narrower.
Rectangle {
    id: root
    objectName: "previewPane"

    property var preview: ({})          // core/file_preview.describe, or {} without selection
    property bool loading: false        // asked for, not there yet
    property color textColor: "#e0e0e0"
    property color mutedColor: "#9aa0aa"
    property color lineColor: "#3a3f4a"
    property int baseFont: 14
    property int minWidth: 200
    property int maxWidth: 900

    signal widthEdited(int width)

    readonly property string kind: preview && preview.kind ? String(preview.kind) : ""
    readonly property bool showsText: kind === "text" || kind === "markdown"
    // For a look from outside (tests): Markdown rendered, picture loaded.
    readonly property bool rendersMarkdown: textBody.textFormat === TextEdit.MarkdownText
    readonly property bool pictureReady: picture.status === Image.Ready

    color: "transparent"
    clip: true

    function sizeText(bytes) {
        if (bytes === undefined || bytes < 0) return ""
        if (bytes < 1024) return qsTr("%1 bytes").arg(bytes)
        var units = ["KB", "MB", "GB", "TB"]
        var value = bytes / 1024
        var i = 0
        while (value >= 1024 && i < units.length - 1) { value /= 1024; i++ }
        return value.toLocaleString(Qt.locale(), "f", value < 10 ? 1 : 0) + " " + units[i]
    }

    // The left edge: a line, dragged to resize.
    Rectangle {
        id: edge
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        width: 1
        color: root.lineColor
    }
    MouseArea {
        objectName: "previewResizeHandle"
        anchors.left: parent.left
        anchors.leftMargin: -4
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        width: 9
        cursorShape: Qt.SizeHorCursor
        property real startX: 0
        property int startWidth: 0
        onPressed: function(mouse) {
            startX = mapToItem(null, mouse.x, 0).x
            startWidth = root.width
        }
        onPositionChanged: function(mouse) {
            if (!pressed) return
            var moved = mapToItem(null, mouse.x, 0).x - startX
            root.widthEdited(Math.max(root.minWidth, Math.min(root.maxWidth, Math.round(startWidth - moved))))
        }
    }

    Column {
        id: head
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.leftMargin: 14
        anchors.rightMargin: 6
        spacing: 2
        visible: root.kind.length > 0 && root.kind !== "missing"
        Text {
            objectName: "previewName"
            width: parent.width
            text: root.preview && root.preview.name ? root.preview.name : ""
            color: root.textColor
            font.pixelSize: root.baseFont
            font.bold: true
            elide: Text.ElideMiddle
        }
        Text {
            width: parent.width
            text: root.kind === "folder"
                ? (root.preview.items === 1 ? qsTr("1 item") : qsTr("%1 items").arg(Math.max(0, root.preview.items || 0)))
                : root.sizeText(root.preview ? root.preview.size : -1)
            color: root.mutedColor
            font.pixelSize: root.baseFont - 2
        }
    }

    Item {
        id: body
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: head.bottom
        anchors.bottom: parent.bottom
        anchors.leftMargin: 14
        anchors.rightMargin: 6
        anchors.topMargin: 10

        // A picture, or the first page of a PDF.
        Image {
            id: picture
            objectName: "previewImage"
            anchors.fill: parent
            anchors.bottomMargin: 6
            visible: (root.kind === "image" || root.kind === "pdf") && status !== Image.Error
            source: (root.kind === "image" || root.kind === "pdf") ? (root.preview.image || "") : ""
            fillMode: Image.PreserveAspectFit
            horizontalAlignment: Image.AlignHCenter
            verticalAlignment: Image.AlignTop
            asynchronous: true
            autoTransform: true
            smooth: true
            mipmap: true
            sourceSize.width: Math.max(1, Math.round(width * 2))
            sourceSize.height: Math.max(1, Math.round(height * 2))
        }

        // Markdown rendered, or a text file as it is.
        Flickable {
            id: textFlick
            objectName: "previewTextFlick"
            anchors.fill: parent
            visible: root.showsText
            contentWidth: width
            contentHeight: textBody.implicitHeight + (cutNote.visible ? cutNote.implicitHeight + 12 : 0) + 8
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

            TextEdit {
                id: textBody
                objectName: root.kind === "markdown" ? "previewMarkdown" : "previewText"
                width: textFlick.width - 12
                readOnly: true
                selectByMouse: true
                wrapMode: TextEdit.Wrap
                textFormat: root.kind === "markdown" ? TextEdit.MarkdownText : TextEdit.PlainText
                baseUrl: root.preview && root.preview.baseUrl ? root.preview.baseUrl : ""
                text: root.showsText ? (root.preview.text || "") : ""
                color: root.textColor
                selectionColor: root.lineColor
                font.pixelSize: root.kind === "markdown" ? root.baseFont : root.baseFont - 1
                font.family: root.kind === "markdown" ? Qt.application.font.family : "monospace"
                onLinkActivated: function(link) { Qt.openUrlExternally(link) }
            }
            Text {
                id: cutNote
                objectName: "previewCutNote"
                anchors.top: textBody.bottom
                anchors.topMargin: 12
                width: textBody.width
                visible: !!(root.preview && root.preview.truncated)
                text: qsTr("… only the beginning is shown.")
                color: root.mutedColor
                font.pixelSize: root.baseFont - 2
                font.italic: true
                wrapMode: Text.Wrap
            }
        }
    }

    // Nothing to show: why.
    Text {
        objectName: "previewMessage"
        anchors.centerIn: parent
        width: parent.width - 32
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        color: root.mutedColor
        font.pixelSize: root.baseFont - 1
        visible: text.length > 0
        text: {
            if (root.loading && root.kind.length === 0) return ""
            if (root.kind.length === 0) return qsTr("Select a file to see it here.")
            if (root.kind === "missing") return qsTr("This entry is gone.")
            if (root.kind === "other") return qsTr("No preview for this kind of file.")
            if ((root.kind === "image" || root.kind === "pdf") && picture.status === Image.Error)
                return qsTr("This picture cannot be shown.")
            return ""
        }
    }
}

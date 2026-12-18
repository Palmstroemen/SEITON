import QtQuick 2.15
import QtQuick.Controls 2.15
import "../Scope"

// The Headline's search (2026-12-13): as Scope's, a field that filters what one sees by name -
// here: the folders of where one is, the projects worked on last - and below it the projects of
// every root whose name holds the text (core/project_index.py). Folders only, never files.
// Enter goes to the first hit, Escape gives up. In the panel in place of its lists
// (Panel.qml), from the line in a small window below it (SearchWindow.qml).
Column {
    id: box
    objectName: "searchBox"
    property var theme: ({})
    property int baseFont: 13
    property int rowHeight: 28
    property var here: []          // [{name, path, project, embryo}]: what one sees, to filter
    readonly property string query: field.text
    property var projectHits: []
    signal chosen(string path)
    signal cancelled()
    spacing: 4

    function start() {
        field.text = ""
        projectHits = []
        field.forceActiveFocus()
    }
    readonly property var hereHits: {
        var wanted = query.trim().toLowerCase()
        if (!wanted) return []
        var seen = {}
        return here.filter(function(item) {
            if (seen[item.path] || item.name.toLowerCase().indexOf(wanted) < 0) return false
            seen[item.path] = true
            return true
        })
    }
    onQueryChanged: {
        var hereNow = {}
        for (var i = 0; i < hereHits.length; i++) hereNow[hereHits[i].path] = true
        projectHits = query.trim() ? headline.searchProjects(query).filter(function(p) { return !hereNow[p.path] }) : []
    }
    function first() {
        var all = hereHits.filter(function(h) { return !h.embryo }).concat(projectHits)
        return all.length > 0 ? all[0].path : ""
    }

    component Heading: Text {
        color: box.theme.textMuted || box.theme.setupMuted || "#9aa0ad"
        font.pixelSize: box.baseFont - 1
        font.bold: true
        topPadding: 6
    }

    TextField {
        id: field
        objectName: "searchField"
        width: box.width
        placeholderText: qsTr("Search projects and folders")
        color: box.theme.text || "#e6e6e6"
        placeholderTextColor: box.theme.textMuted || box.theme.setupMuted || "#9aa0ad"
        font.pixelSize: box.baseFont
        background: Rectangle {
            radius: 5
            color: box.theme.pill || "#2c3040"
            border.color: field.activeFocus ? (box.theme.accentSecondary || "#6cabcd") : (box.theme.pillBorder || "#3a3f52")
        }
        Keys.onEscapePressed: function(event) { event.accepted = true; box.cancelled() }
        onAccepted: { var path = box.first(); if (path) box.chosen(path) }
    }

    Heading { text: qsTr("Here"); visible: box.hereHits.length > 0 }
    Repeater {
        model: box.hereHits
        delegate: FolderItem {
            objectName: "searchHere"
            hitAreaFullButton: true
            width: box.width
            label: modelData.name
            style: "smallIcon"
            compactHeight: box.rowHeight
            iconSource: "image://theme/folder"
            iconSourceHover: "image://theme/folder#active"
            projectBadge: !!modelData.project
            smallProjectP: true
            opacity: modelData.embryo ? 0.4 : 1.0
            fillColor: box.theme.pill || "#2c3040"
            strokeColor: box.theme.pillBorder || "#3a3f52"
            textColor: box.theme.text || "#e6e6e6"
            textSize: box.baseFont
            onActivate: if (!modelData.embryo) box.chosen(modelData.path)
        }
    }
    Heading { text: qsTr("Projects"); visible: box.projectHits.length > 0 }
    Repeater {
        model: box.projectHits
        delegate: FolderItem {
            objectName: "searchProject"
            hitAreaFullButton: true
            width: box.width
            label: modelData.name
            style: "smallIcon"
            compactHeight: box.rowHeight
            iconSource: "image://theme/folder"
            iconSourceHover: "image://theme/folder#active"
            projectBadge: true
            smallProjectP: true
            fillColor: box.theme.pill || "#2c3040"
            strokeColor: box.theme.pillBorder || "#3a3f52"
            textColor: box.theme.text || "#e6e6e6"
            textSize: box.baseFont
            onActivate: box.chosen(modelData.path)
            Text {  // where it lies, after its name
                anchors.right: parent.right
                anchors.rightMargin: 8
                anchors.verticalCenter: parent.verticalCenter
                text: modelData.way
                color: box.theme.textMuted || box.theme.setupMuted || "#9aa0ad"
                font.pixelSize: box.baseFont - 2
                elide: Text.ElideLeft
                width: Math.min(implicitWidth, parent.width * 0.45)
                horizontalAlignment: Text.AlignRight
            }
        }
    }
    Text {
        objectName: "searchNothing"
        visible: box.query.trim() !== "" && box.hereHits.length === 0 && box.projectHits.length === 0
        text: qsTr("No project or folder of that name.")
        color: box.theme.textMuted || box.theme.setupMuted || "#9aa0ad"
        font.pixelSize: box.baseFont - 1
        topPadding: 4
    }
}

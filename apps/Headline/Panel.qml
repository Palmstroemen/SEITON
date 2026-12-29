import QtQuick 2.15
import QtQuick.Window 2.15
import "../Scope"

// The Headline's panel (apps/Scope/Designdocument Headline.md, 2): the same model as the line, as a
// list - the path to where one is, the standard folders, the perspectives, a row of buttons.
// Opened from the taskbar (above its button, upwards) or at the pointer, towards the room;
// a click outside closes it (it loses the focus), so do Escape and a second click on the button.
// Not a Qt popup: under Cinnamon it was never told of a click outside and stayed (2026-12-13).
Window {
    id: panel
    objectName: "panel"
    property var view: ({})
    property var perspectives: []
    property var widgets: []
    // The widgets with an icon (the clock's stopwatch), beside the CWD as in the line.
    readonly property var iconWidgets: widgets.filter(function(w) { return !!w.icon })
    property var subfolders: []  // the project's folders that are no standard folders
    property var recent: []      // the projects worked on last (the clock's list), not this one
    property int flashes: 0      // the dead man's key: the stopwatch flashes
    // Searching (the magnifier, 2026-12-13): the search in place of its lists, filtering what it
    // shows and finding projects under every root.
    property bool searching: false
    function startSearch() {
        searching = true
        searchBox.here = recent.map(function(r) { return { name: r.name, path: r.path, project: true } })
                         .concat(view.folders || []).concat(subfolders)
        searchBox.start()
    }
    function stopSearch() { searching = false }
    property var theme: ({})
    property real embryoOpacity: 0.4
    // An embryo's pill pale, its name less so: faded as a whole, the name was hardly legible in
    // the dark (2026-12-29). Its colours carry the paleness (as in Scope's FolderBrowser).
    readonly property real embryoTextOpacity: embryoOpacity + (1 - embryoOpacity) * 0.5
    function faded(value, alpha) {
        var c = Qt.lighter(value, 1.0)
        return Qt.rgba(c.r, c.g, c.b, alpha)
    }
    // The line's counting (main.qml): a widget's counter to the second, as in the line.
    property var counted: null
    signal dropped(string payload, string path)  // something dropped onto one of its folders (H9)
    signal cwdHovered(Item item)  // the CWD button: the line opens the way up beside it
    // The pointer over the panel; onStep: over a step of the path - only then the line keeps
    // its cascade open (main.qml): elsewhere in the panel it goes as from the line (2026-12-13).
    property bool pointerInside: false
    property int stepsHovered: 0
    readonly property bool onStep: stepsHovered > 0
    property int baseFont: 13
    readonly property int rowHeight: 28
    readonly property int panelWidth: 460  // two columns of folders (2026-12-13)

    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
    // When it closed by losing the focus: the click that took it may be the one on the button,
    // which then must not open it again at once.
    property real closedAt: 0
    // Cinnamon gives the focus back to its taskbar right after the click on the button: losing it
    // just after opening is not a click outside. Then it takes the focus again (2026-12-13).
    property real openedAt: 0
    onActiveChanged: if (!active && visible) lostFocus()
    function lostFocus() {
        if (Date.now() - openedAt < 700) return
        closedAt = Date.now()
        close()
    }
    Timer {
        id: takeFocus
        interval: 300
        onTriggered: if (panel.visible) { panel.raise(); panel.requestActivate() }
    }
    // From the button (the applet, the launcher, the shortcut): open, or close when open.
    function toggleAt(anchor) {
        if (visible) { close(); return }
        if (Date.now() - closedAt < 500) return
        openAt(anchor)
    }
    HoverHandler { onHoveredChanged: panel.pointerInside = hovered }
    // Clicking in a cascade beside it must not count as a click outside.
    onVisibleChanged: if (!visible) {
        stepClosed()
        searching = false
        flipAnimation.stop()  // closed on its back: it opens on its front again
        flip.angle = 0
        setupShown = false
    }
    signal stepClosed()
    Shortcut {
        sequences: ["Esc"]
        onActivated: if (panel.searching) panel.stopSearch(); else panel.close()  // searching: back first
    }
    color: theme.panel || "#202124"
    width: panelWidth
    // Cut to the room when too tall (popup_place), kept apart from the natural height.
    property int cutHeight: 0
    property var anchorRect: null  // where it was opened: placed there again when it changes
    height: cutHeight > 0 ? cutHeight : Math.min(naturalHeight(), maximumHeight)
    // The front's height, on its back too: turned over it stays as large as it is (2026-12-13);
    // a longer back scrolls.
    function naturalHeight() { return content.implicitHeight + 16 }

    // While the way up and its cascades are open beside it, the panel steps back: its own folders
    // do not shine right beside those of the cascade (2026-12-13).
    property bool dimmed: false

    // Setup on its back, flipped over as Scope shows its Setup (2026-12-13), not a window of its own.
    property bool setupShown: false
    Rotation {
        id: flip
        origin.x: panel.width / 2
        origin.y: panel.height / 2
        axis { x: 0; y: 1; z: 0 }
        angle: 0
    }
    Component.onCompleted: panel.contentItem.transform = [flip]
    SequentialAnimation {
        id: flipAnimation
        property bool toBack: true
        NumberAnimation { target: flip; property: "angle"; from: 0; to: -90; duration: 300; easing.type: Easing.InQuad }
        ScriptAction { script: panel.setupShown = flipAnimation.toBack }
        NumberAnimation { target: flip; property: "angle"; from: 90; to: 0; duration: 300; easing.type: Easing.OutQuad }
    }
    function flipSetup(toBack) {
        if (flipAnimation.running || setupShown === toBack) return
        if (toBack) settingsBack.read()
        flipAnimation.toBack = toBack
        flipAnimation.start()
    }
    maximumHeight: Screen.desktopAvailableHeight * 0.8

    function refresh() {
        view = headline.view()
        perspectives = headline.perspectives()
        widgets = headline.widgets()
        var standard = (view.folders || []).map(function(f) { return f.name })
        subfolders = view.cwd ? headline.children(view.cwd).filter(function(f) { return standard.indexOf(f.name) < 0 }) : []
        recent = recentOf(widgets)
    }
    // The projects worked on last, from the widgets' lists, without times and without where one is.
    function recentOf(list) {
        var recentCount = Number(headline.setting("Headline/recentCount") || 4)
        var seen = {}, found = []
        for (var i = 0; i < list.length; i++) {
            var items = list[i].items || []
            for (var j = 0; j < items.length && found.length < recentCount; j++) {
                var path = items[j].path
                if (!path || seen[path] || path === view.cwd || path === view.project) continue
                seen[path] = true
                found.push({ path: path, name: path.split("/").pop() })
            }
        }
        return found
    }
    // anchor: {x, y, width, height} on the screen (the applet's button), or null: the pointer.
    function openAt(anchor) {
        refresh()
        anchorRect = anchor || headline.pointerRect()
        place()
        openedAt = Date.now()
        show()
        raise()
        requestActivate()
        takeFocus.restart()
    }

    // Towards the room from its anchor, cut to it when too tall; again whenever what it
    // shows changes while open, so it keeps growing away from the taskbar (review 2026-11-18, H3).
    function place() {
        if (!anchorRect) return
        // Laid out now, not later: its height decides where it goes (upwards above a taskbar).
        recentFlow.forceLayout()
        standardColumn.forceLayout()
        otherColumn.forceLayout()
        folderColumns.forceLayout()
        content.forceLayout()
        cutHeight = 0
        var placed = headline.placeDrop(anchorRect, width, Math.min(naturalHeight(), maximumHeight))
        x = placed.x
        y = placed.y
        cutHeight = placed.height !== undefined ? placed.height : 0
    }

    Connections {
        target: headline
        function onChanged() { if (panel.visible) { panel.refresh(); panel.place() } }
        function onWidgetsChanged() { if (panel.visible) { panel.widgets = headline.widgets(); panel.recent = panel.recentOf(panel.widgets); panel.place() } }
    }

    component Heading: Text {
        color: panel.theme.textMuted || panel.theme.setupMuted || "#9aa0ad"
        font.pixelSize: panel.baseFont - 1
        font.bold: true
        topPadding: 6
    }

    Flickable {  // the back: its settings
        anchors.fill: parent
        anchors.margins: 16
        contentHeight: settingsBack.implicitHeight
        clip: true
        visible: panel.setupShown
        SettingsPage {
            id: settingsBack
            width: parent.width
            title: qsTr("Settings")
            theme: panel.theme
            baseFont: panel.baseFont
            onDone: panel.flipSetup(false)
        }
    }

    Flickable {  // the front
        anchors.fill: parent
        anchors.margins: 8
        contentHeight: content.implicitHeight
        clip: true
        visible: !panel.setupShown

        Column {
            id: content
            width: parent.width
            spacing: 4
            // Laid out late (the two columns, the wrapped projects): placed anew, so it keeps
            // standing right above the taskbar's button (2026-12-13: a gap opened below it).
            onImplicitHeightChanged: if (panel.visible) panel.place()

            Row {  // where one is: one button, as the line's CWD, the stopwatch at its end; the
                   // tools right beside it (2026-12-13: not at the foot, nor on the way up)
                width: parent.width
                spacing: 8
                FolderItem {
                    id: panelCwd
                    objectName: "panelCwd"
                    label: panel.view.name || ""
                    style: "smallIcon"
                    centerName: true
                    compactHeight: panel.rowHeight
                    iconSource: "image://theme/folder-open"
                    projectBadge: !!panel.view.project
                    smallProjectP: true
                    batchSource: panel.view.batch || ""
                    batchText: panel.view.batchText || ""
                    fillColor: panel.theme.smallButtonActiveBg || "#2c3a55"
                    strokeColor: panel.theme.smallButtonActiveBorder || "#4a5675"
                    textColor: panel.theme.text || "#e6e6e6"
                    textSize: panel.baseFont
                    textBold: true
                    trailingSpace: panelIcons.implicitWidth > 0 ? panelIcons.implicitWidth + 4 : 0
                    allowDrops: true
                    onDropReceived: function(payload) { panel.dropped(payload, panel.view.cwd) }
                    // The way back up, as from the line's CWD button (2026-12-13): there one
                    // chooses another project.
                    onActivate: panel.cwdHovered(panelCwd)
                    onHoverActiveChanged: {
                        panel.stepsHovered = Math.max(0, panel.stepsHovered + (hoverActive ? 1 : -1))
                        if (hoverActive) panel.cwdHovered(panelCwd)
                    }
                    Row {  // the widgets with an icon (the clock's stopwatch)
                        id: panelIcons
                        anchors.right: parent.right
                        anchors.rightMargin: 8
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 6
                        Repeater {
                            model: panel.iconWidgets
                            delegate: WidgetIcon {
                                objectName: "panelWidgetIcon"
                                kind: modelData.icon
                                widgetId: modelData.id
                                beating: modelData.state === "active"
                                warn: !!modelData.warn
                                light: modelData.light || ""
                                flashes: panel.flashes
                                off: modelData.state === "off"
                                color: panel.theme.text || "#e6e6e6"
                                onOpened: function(widgetId) { headline.widgetOpen(widgetId); panel.close() }
                            }
                        }
                    }
                }
                Tools {  // Scope, Setup, search, clipboard, light / dark
                    objectName: "panelTools"
                    anchors.verticalCenter: panelCwd.verticalCenter
                    theme: panel.theme
                    // Setup turns the panel over (main.qml), the magnifier searches in it: it stays open.
                    onUsed: if (!flipAnimation.running && !panel.setupShown && !panel.searching) panel.close()
                    onSearchWanted: panel.startSearch()
                }
            }

            SearchBox {
                id: searchBox
                visible: panel.searching
                width: parent.width
                theme: panel.theme
                baseFont: panel.baseFont
                rowHeight: panel.rowHeight
                onChosen: function(path) { panel.stopSearch(); headline.go(path) }
                onCancelled: panel.stopSearch()
            }

            Repeater {  // a widget's question ("Still working on ...?") with its answers, while it asks
                model: panel.widgets.filter(function(w) { return !!w.question })
                delegate: Column {
                    id: asking
                    readonly property var entry: modelData
                    width: content.width
                    spacing: 2
                    Text {
                        objectName: "panelQuestion"
                        text: asking.entry.question.text
                        color: panel.theme.text || "#e6e6e6"
                        font.pixelSize: panel.baseFont
                        wrapMode: Text.WordWrap
                        width: content.width
                        topPadding: 4
                    }
                    Row {
                        spacing: 4
                        Repeater {
                            model: asking.entry.question.answers
                            delegate: FolderItem {
                                objectName: "panelWidgetAnswer"
                                label: modelData.label
                                style: "text"
                                compactHeight: panel.rowHeight
                                fillColor: panel.theme.smallButtonBg || "#2c3040"
                                strokeColor: panel.theme.lensFrame || "#d97706"
                                textColor: panel.theme.text || "#e6e6e6"
                                textSize: panel.baseFont
                                onActivate: headline.widgetTell(asking.entry.id, modelData.id)
                            }
                        }
                    }
                }
            }

            Heading { text: qsTr("Recently worked on"); visible: panel.recent.length > 0 && !panel.searching }
            Flow {  // side by side, left aligned, without times; a click goes there
                id: recentFlow
                width: parent.width
                spacing: 4
                visible: panel.recent.length > 0 && !panel.searching
                Repeater {
                    model: panel.recent
                    delegate: FolderItem {
                        objectName: "panelRecent"
                        label: modelData.name
                        style: "text"
                        textLeftInset: 8
                        compactHeight: panel.rowHeight - 2
                        fillColor: panel.theme.pill || "#2c3040"
                        strokeColor: panel.theme.pillBorder || "#3a3f52"
                        textColor: panel.theme.text || "#e6e6e6"
                        textSize: panel.baseFont
                        onActivate: headline.go(modelData.path)
                    }
                }
            }

            Heading { text: qsTr("Folders"); visible: !panel.searching }  // over both columns: they begin level
            Row {  // the folders: the standard ones at the left, the project's others at the right
                id: folderColumns
                visible: !panel.searching
                width: parent.width
                spacing: 8
                readonly property real columnWidth: (width - spacing) / 2
                Column {
                    id: standardColumn
                    width: parent.columnWidth
                    spacing: 4
                    Repeater {  // the standard folders: born ones, and suggested ones pale
                        model: panel.view.folders || []
                        delegate: FolderItem {
                            objectName: "panelFolder"
                            hitAreaFullButton: true
                            width: parent.width
                            label: modelData.name
                            style: "smallIcon"
                            compactHeight: panel.rowHeight
                            iconSource: "image://theme/folder"
                            iconSourceHover: "image://theme/folder#active"
                            batchSource: modelData.batch || ""
                            batchText: modelData.batchText || ""
                            badgeOpacity: modelData.embryo ? panel.embryoOpacity : 1.0
                            fillColor: modelData.embryo ? panel.faded(panel.theme.pill || "#2c3040", panel.embryoOpacity) : (panel.theme.pill || "#2c3040")
                            strokeColor: modelData.embryo ? panel.faded(panel.theme.pillBorder || "#3a3f52", panel.embryoOpacity) : (panel.theme.pillBorder || "#3a3f52")
                            textColor: modelData.embryo ? panel.faded(panel.theme.text || "#e6e6e6", panel.embryoTextOpacity) : (panel.theme.text || "#e6e6e6")
                            textSize: panel.baseFont
                            // A click alone bears no embryo (Designdocument Headline.md, 3); a drop does.
                            allowDrops: true
                            onDropReceived: function(payload) { panel.dropped(payload, modelData.path) }
                            onActivate: if (!modelData.embryo) headline.go(modelData.path)
                        }
                    }
                }
                Column {
                    id: otherColumn
                    width: parent.columnWidth
                    spacing: 4
                    Repeater {  // the project's other folders, subprojects with their P
                        model: panel.subfolders
                        delegate: FolderItem {
                            objectName: "panelSubfolder"
                            hitAreaFullButton: true
                            width: parent.width
                            label: modelData.name
                            style: "smallIcon"
                            compactHeight: panel.rowHeight
                            iconSource: "image://theme/folder"
                            iconSourceHover: "image://theme/folder#active"
                            projectBadge: !!modelData.project
                            smallProjectP: true
                            batchSource: modelData.batch || ""
                            batchText: modelData.batchText || ""
                            fillColor: panel.theme.pill || "#2c3040"
                            strokeColor: panel.theme.pillBorder || "#3a3f52"
                            textColor: panel.theme.text || "#e6e6e6"
                            textSize: panel.baseFont
                            allowDrops: true
                            onDropReceived: function(payload) { panel.dropped(payload, modelData.path) }
                            onActivate: headline.go(modelData.path)
                        }
                    }
                }
            }

            Heading {
                text: qsTr("Perspectives")
                visible: panel.perspectives.length > 0 && !panel.searching
            }
            Repeater {  // a click puts the lens on there, on the one worn takes it off
                model: panel.searching ? [] : panel.perspectives
                delegate: FolderItem {
                    objectName: "panelPerspective"
                    hitAreaFullButton: true
                    width: content.width
                    label: modelData.name
                    style: "smallIcon"
                    centerName: true
                    compactHeight: panel.rowHeight
                    iconSource: "image://theme/folder-saved-search"
                    fillColor: panel.theme.pill || "#2c3040"
                    strokeColor: modelData.active ? (panel.theme.lensFrame || "#d97706") : (panel.theme.pillBorder || "#3a3f52")
                    textColor: panel.theme.text || "#e6e6e6"
                    textSize: panel.baseFont
                    textBold: modelData.active
                    onActivate: headline.wear(modelData.lens)
                }
            }

        }
    }

    Rectangle {  // the step back while the cascades are open (dimmed)
        objectName: "panelDim"
        anchors.fill: parent
        color: "#000000"
        opacity: 0.5
        visible: panel.dimmed && !panel.setupShown
    }
}

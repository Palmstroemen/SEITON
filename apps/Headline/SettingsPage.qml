import QtQuick 2.15
import "../Scope"

// The Headline's settings (2026-11-18: a program of its own, SEITON's master): where it sits, how
// it sits there, how many projects worked on last the panel offers, light or dark. Shown in a
// window of its own from the line (SettingsWindow.qml) and on the back of the panel (Panel.qml,
// 2026-12-13: flipped over as Scope shows its Setup). What is SEITON-wide beyond that stays in
// Scope's Setup for now ("More settings in Scope").
Item {
    id: page
    objectName: "settingsPage"
    property var theme: ({})
    property int baseFont: 13
    property string title: ""  // a heading of its own (on the back of the panel)
    property string place: "top"
    property string dock: "keep"
    property bool dark: true
    property string recentCount: "4"
    signal done()  // Done, or More settings in Scope: the window closes, the panel turns back
    implicitHeight: content.implicitHeight

    function read() {
        place = String(headline.setting("Headline/place"))
        dock = String(headline.setting("Headline/dock"))
        dark = headline.setting("General/darkTheme") === true
        recentCount = String(headline.setting("Headline/recentCount"))
    }
    function keep(key, value) {
        if (headline.setSetting(key, value)) read()
    }
    Component.onCompleted: read()

    component Heading: Text {
        color: page.theme.textMuted || page.theme.setupMuted || "#9aa0ad"
        font.pixelSize: page.baseFont - 1
        font.bold: true
        topPadding: 6
    }
    component Choices: Row {
        id: choices
        property string prefix: ""   // objectName prefix: <prefix>_<value>
        property var options: []     // [{ value, label }]
        property string current: ""
        property int buttonWidth: 0  // > 0: short labels in buttons nearly square (the numbers)
        signal chosen(string value)
        spacing: 3
        Repeater {
            model: choices.options
            delegate: FolderItem {
                objectName: choices.prefix + "_" + modelData.value
                readonly property bool on: choices.current === modelData.value
                label: modelData.label
                style: "text"
                compactHeight: 28
                width: choices.buttonWidth > 0 && modelData.label.length <= 2 ? choices.buttonWidth : implicitWidth
                fillColor: on ? (page.theme.smallButtonActiveBg || "#2c3a55") : (page.theme.pill || "#2c3040")
                strokeColor: on ? (page.theme.smallButtonActiveBorder || "#4a5675") : (page.theme.pillBorder || "#3a3f52")
                textColor: page.theme.text || "#e6e6e6"
                textSize: page.baseFont
                textBold: on
                onActivate: choices.chosen(modelData.value)
            }
        }
    }

    Column {
        id: content
        width: page.width
        spacing: 8

        Text {  // on the back of the panel: what this side is
            objectName: "settingsTitle"
            visible: page.title !== ""
            text: page.title
            color: page.theme.text || "#e6e6e6"
            font.pixelSize: page.baseFont + 3
            font.bold: true
        }

        Heading { text: qsTr("Where") }
        Choices {
            // A line at the top edge, or a panel from the taskbar (as the start menu).
            prefix: "settingsPlace"
            // Both: the line at the top and the button in the taskbar (2026-12-13).
            options: [{ value: "top", label: qsTr("Top edge") }, { value: "taskbar", label: qsTr("From the taskbar") },
                      { value: "both", label: qsTr("Both") }]
            current: page.place
            onChosen: function(value) { page.keep("Headline/place", value) }
        }
        Heading { text: qsTr("At the top edge"); visible: page.place !== "taskbar" }
        Choices {
            visible: page.place !== "taskbar"
            // As a taskbar can: always there, keeping its room, or hiding itself until the
            // pointer touches the edge.
            prefix: "settingsDock"
            options: [{ value: "keep", label: qsTr("Always there") }, { value: "hide", label: qsTr("Hides itself") }]
            current: page.dock
            onChosen: function(value) { page.keep("Headline/dock", value) }
        }
        Text {
            visible: page.place !== "taskbar"
            width: parent.width
            text: page.dock === "keep" ? qsTr("Windows stop below the line.")
                                                 : qsTr("The line comes when the pointer touches the top edge.")
            color: page.theme.textMuted || page.theme.setupMuted || "#9aa0ad"
            font.pixelSize: page.baseFont - 1
            wrapMode: Text.WordWrap
        }
        Heading { text: qsTr("Recently worked on, in the panel") }
        Choices {
            // How many projects worked on last the panel offers above its folders (2026-12-13).
            prefix: "settingsRecent"
            buttonWidth: 30
            options: [{ value: "0", label: qsTr("None") }].concat([3, 4, 5, 6, 7, 8, 9, 10].map(function(n) {
                return { value: String(n), label: String(n) } }))
            current: page.recentCount
            onChosen: function(value) { page.keep("Headline/recentCount", value) }
        }
        Heading { text: qsTr("Look") }
        Choices {
            // SEITON's look: Scope and SunTree follow it.
            prefix: "settingsLook"
            options: [{ value: "light", label: qsTr("Light") }, { value: "dark", label: qsTr("Dark") }]
            current: page.dark ? "dark" : "light"
            onChosen: function(value) { page.keep("General/darkTheme", value === "dark") }
        }
        Item { width: 1; height: 8 }
        Text {
            // Which SEITON runs: an installed version or the repository (docs/Designdokument.md,
            // "Installation: where SEITON lives").
            objectName: "settingsVersion"
            property var info: typeof headline !== "undefined" && headline.versionInfo ? headline.versionInfo() : ({})
            text: info.mode === "installed" ? qsTr("Version %1").arg(info.version)
                                            : qsTr("Development mode: runs from the repository")
            color: page.theme.textMuted || page.theme.setupMuted || "#9aa0ad"
            font.pixelSize: page.baseFont - 2
        }
        Row {
            spacing: 6
            anchors.right: parent.right
            FolderItem {
                objectName: "settingsMoreInScope"
                label: qsTr("More settings in Scope")
                style: "text"
                compactHeight: 28
                fillColor: page.theme.smallButtonBg || "#2c3040"
                strokeColor: page.theme.pillBorder || "#3a3f52"
                textColor: page.theme.text || "#e6e6e6"
                textSize: page.baseFont
                onActivate: { headline.openScope("setup"); page.done() }
            }
            FolderItem {
                objectName: "settingsDone"
                label: qsTr("Done")
                style: "text"
                compactHeight: 28
                fillColor: page.theme.smallButtonActiveBg || "#2c3a55"
                strokeColor: page.theme.smallButtonActiveBorder || "#4a5675"
                textColor: page.theme.text || "#e6e6e6"
                textSize: page.baseFont
                onActivate: page.done()
            }
        }
    }
}

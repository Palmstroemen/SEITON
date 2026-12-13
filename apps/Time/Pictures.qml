import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

// The pictures of the overview (core/Dokumentation/Designdocument Time.md, 5; numbers from
// core/time_pictures.py through apps/Time/model.py): a year as squares, a week as bars stacked
// by project, a day as a ribbon. The buffer is red and hatched, Freizeit pale; a click on a
// buffered stretch asks where it belongs (4.7), a click on a square opens its day.
ColumnLayout {
    id: pictures
    objectName: "pictures"
    property var theme: ({})
    property string project: ""        // "" : the active project
    property string mode: "week"       // "year", "week", "day"
    property string day: ""            // the day the week and the ribbon are about
    property var yearDays: []
    property var weekDays: []
    property var ribbon: ({ stretches: [], untimed: [], from: 480, to: 1080 })
    property var choices: []           // where buffered time may go
    readonly property color green: "#b2e3bb"
    readonly property color bufferColor: "#e2402b"
    readonly property color muted: theme.setupMuted || "#9aa0ad"
    readonly property color ink: theme.text || "#e6e6e6"
    spacing: 6

    function hours(minutes) {
        return Math.floor(minutes / 60) + ":" + ("0" + Math.round(minutes % 60)).slice(-2)
    }
    function shiftDay(days) {
        var d = new Date(pictures.day + "T12:00:00")
        d.setDate(d.getDate() + days)
        pictures.day = d.toISOString().slice(0, 10)
        refresh()
    }
    function refresh() {
        if (pictures.day === "") pictures.day = timeScreen.today()
        if (mode === "year") yearDays = timeScreen.year(project)
        else if (mode === "week") weekDays = timeScreen.week(project, pictures.day)
        else { ribbon = timeScreen.day(project, pictures.day); choices = timeScreen.bufferChoices() }
    }
    onModeChanged: refresh()
    onProjectChanged: refresh()
    Component.onCompleted: refresh()

    RowLayout {  // which picture, and where in time
        spacing: 6
        Repeater {
            model: [{ value: "year", label: qsTr("Year") }, { value: "week", label: qsTr("Week") },
                    { value: "day", label: qsTr("Day") }]
            delegate: Button {
                objectName: "picture_" + modelData.value
                text: modelData.label
                checkable: true
                checked: pictures.mode === modelData.value
                onClicked: pictures.mode = modelData.value
            }
        }
        Item { Layout.fillWidth: true }
        Button {
            visible: pictures.mode !== "year"
            text: "‹"
            onClicked: pictures.shiftDay(pictures.mode === "week" ? -7 : -1)
        }
        Text {
            objectName: "pictureWhen"
            visible: pictures.mode !== "year"
            color: pictures.ink
            text: pictures.mode === "week" && pictures.weekDays.length === 7
                  ? qsTr("%1 to %2").arg(pictures.weekDays[0].day).arg(pictures.weekDays[6].day) : pictures.day
        }
        Button {
            visible: pictures.mode !== "year"
            text: "›"
            onClicked: pictures.shiftDay(pictures.mode === "week" ? 7 : 1)
        }
    }

    // --- a year as squares -----------------------------------------------------------------------
    Item {
        objectName: "yearPicture"
        visible: pictures.mode === "year"
        Layout.fillWidth: true
        Layout.preferredHeight: visible ? 7 * cell + 2 : 0
        readonly property real cell: Math.max(6, Math.min(13, Math.floor(width / 53)))
        Repeater {
            model: pictures.yearDays
            delegate: Rectangle {
                objectName: "yearSquare"
                readonly property var d: modelData
                x: d.week * parent.cell
                y: d.weekday * parent.cell
                width: parent.cell - 2
                height: parent.cell - 2
                radius: 2
                visible: !d.future
                // The darker the more hours: on a dark face the green comes forward with them.
                color: d.minutes > 0 ? pictures.green : (pictures.theme.panel || "#1b1d24")
                opacity: d.minutes > 0 ? 0.25 + 0.75 * Math.min(1, d.minutes / 480) : 1
                border.width: d.minutes > 0 ? 0 : 1
                border.color: pictures.theme.pillBorder || "#3a3f52"
                ToolTip.visible: squareMouse.containsMouse
                ToolTip.text: d.day + "  " + pictures.hours(d.minutes) + " h"
                MouseArea {
                    id: squareMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: { pictures.day = parent.d.day; pictures.mode = "day"; pictures.refresh() }
                }
            }
        }
    }

    // --- a week as bars -----------------------------------------------------------------------------
    Row {
        id: weekRow
        objectName: "weekPicture"
        visible: pictures.mode === "week"
        Layout.fillWidth: true
        Layout.preferredHeight: visible ? 150 : 0
        spacing: 8
        readonly property real most: Math.max(240, Math.max.apply(null, pictures.weekDays.map(function(d) { return d.minutes }).concat([0])))
        readonly property real barHeight: 112
        Repeater {
            model: pictures.weekDays
            delegate: Column {
                objectName: "weekBar"
                readonly property var d: modelData
                width: (weekRow.width - 6 * weekRow.spacing) / 7
                spacing: 2
                Item {  // the bar, stacked from the bottom
                    width: parent.width
                    height: weekRow.barHeight
                    Column {
                        anchors.bottom: parent.bottom
                        width: parent.width
                        Repeater {
                            model: d.parts.slice().reverse()
                            delegate: Rectangle {
                                objectName: "weekPart"
                                width: parent.width
                                height: Math.max(1, modelData.minutes / weekRow.most * weekRow.barHeight)
                                color: modelData.buffer ? pictures.bufferColor : modelData.color
                                opacity: modelData.leisure ? 0.4 : 0.9
                                Canvas {  // the buffer hatched
                                    anchors.fill: parent
                                    visible: !!modelData.buffer
                                    onPaint: {
                                        var g = getContext("2d"); g.reset()
                                        g.strokeStyle = "#16130f"; g.lineWidth = 1.5
                                        for (var x = -height; x < width; x += 6) { g.beginPath(); g.moveTo(x, height); g.lineTo(x + height, 0); g.stroke() }
                                    }
                                }
                                ToolTip.visible: partMouse.containsMouse
                                ToolTip.text: modelData.name + "  " + pictures.hours(modelData.minutes) + " h"
                                MouseArea {
                                    id: partMouse
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    onClicked: { pictures.day = d.day; pictures.mode = "day"; pictures.refresh() }
                                }
                            }
                        }
                    }
                }
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    color: pictures.ink
                    font.pixelSize: 11
                    text: Qt.locale().dayName(new Date(d.day + "T12:00:00").getDay(), Locale.ShortFormat)
                }
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    color: pictures.muted
                    font.pixelSize: 11
                    text: d.minutes > 0 ? pictures.hours(d.minutes) : ""
                }
            }
        }
    }

    // --- a day as a ribbon ----------------------------------------------------------------------------
    Column {
        objectName: "dayPicture"
        visible: pictures.mode === "day"
        Layout.fillWidth: true
        spacing: 4
        Item {
            id: ribbonBox
            width: parent.width
            height: 54
            readonly property real span: Math.max(60, pictures.ribbon.to - pictures.ribbon.from)
            function xOf(minute) { return (minute - pictures.ribbon.from) / span * width }
            Rectangle {  // the day's time line
                y: 6; width: parent.width; height: 26; radius: 3
                color: pictures.theme.panel || "#1b1d24"
                border.color: pictures.theme.pillBorder || "#3a3f52"
            }
            Repeater {  // the hours
                model: Math.floor(ribbonBox.span / 60) + 1
                delegate: Text {
                    readonly property int minute: pictures.ribbon.from + index * 60
                    x: ribbonBox.xOf(minute) - width / 2
                    y: 34
                    visible: index % (ribbonBox.span > 12 * 60 ? 2 : 1) === 0
                    color: pictures.muted
                    font.pixelSize: 10
                    text: Math.floor(minute / 60)
                }
            }
            Repeater {
                model: pictures.ribbon.stretches
                delegate: Rectangle {
                    objectName: "ribbonStretch"
                    readonly property var s: modelData
                    x: ribbonBox.xOf(s.start)
                    y: 8
                    width: Math.max(2, ribbonBox.xOf(s.start + s.minutes) - x)
                    height: 22
                    radius: 2
                    color: s.buffer ? pictures.bufferColor : s.color
                    opacity: s.leisure ? 0.4 : 0.9
                    ToolTip.visible: stretchMouse.containsMouse
                    ToolTip.text: s.name + "  " + pictures.hours(s.start) + " · " + pictures.hours(s.minutes) + " h"
                                  + (s.buffer ? "\n" + qsTr("Where did it belong? Click.") : "")
                    MouseArea {
                        id: stretchMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: parent.s.buffer ? Qt.PointingHandCursor : Qt.ArrowCursor
                        onClicked: if (parent.s.buffer && parent.s.row) { moveMenu.row = parent.s.row; moveMenu.popup() }
                    }
                }
            }
        }
        Flow {  // what has no beginning, and which colour is which project
            width: parent.width
            spacing: 10
            Repeater {
                model: {
                    var seen = {}, keys = []
                    var all = pictures.ribbon.stretches.concat(pictures.ribbon.untimed)
                    for (var i = 0; i < all.length; i++) {
                        var item = all[i]
                        if (!seen[item.path]) { seen[item.path] = { name: item.name, color: item.buffer ? pictures.bufferColor : item.color, minutes: 0 }; keys.push(item.path) }
                        seen[item.path].minutes += item.minutes
                    }
                    return keys.map(function(k) { return seen[k] })
                }
                delegate: Row {
                    objectName: "ribbonLegend"
                    spacing: 4
                    Rectangle { width: 10; height: 10; radius: 2; color: modelData.color; anchors.verticalCenter: parent.verticalCenter }
                    Text { color: pictures.ink; font.pixelSize: 11; text: modelData.name + " " + pictures.hours(modelData.minutes) }
                }
            }
        }
        Text {
            visible: pictures.ribbon.untimed.length > 0
            color: pictures.muted
            font.pixelSize: 11
            text: qsTr("Without a time of day: %1 h").arg(pictures.hours(pictures.ribbon.untimed.reduce(function(a, s) { return a + s.minutes }, 0)))
        }
        Menu {  // the gathered question, right at the red stretch (4.7)
            id: moveMenu
            objectName: "moveMenu"
            property var row: ({})
            Repeater {
                model: pictures.choices
                delegate: MenuItem {
                    text: qsTr("Move to %1").arg(modelData.name)
                    onTriggered: { timeScreen.moveFromBuffer(moveMenu.row, modelData.path); pictures.refresh() }
                }
            }
        }
    }
}

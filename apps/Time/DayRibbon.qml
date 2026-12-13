import QtQuick 2.15
import QtQuick.Controls 2.15

// A day as a ribbon (core/Dokumentation/Designdocument Time.md, 5): the stretches on a time
// line, coloured by project, the legend under it with each project's time, and what has no time
// of day. The buffer is red; a click on a buffered stretch asks where it belongs (4.7). The piece
// under way (on Now) is outlined. Used by the overview (Pictures.qml) and on Now.
Column {
    id: day
    property var theme: ({})
    property var ribbon: ({ stretches: [], untimed: [], from: 480, to: 1080 })
    property var choices: []           // where buffered time may go
    signal moved()
    readonly property color bufferColor: "#e2402b"
    readonly property color muted: theme.setupMuted || "#9aa0ad"
    readonly property color ink: theme.text || "#e6e6e6"
    spacing: 4

    function hours(minutes) {
        return Math.floor(minutes / 60) + ":" + ("0" + Math.round(minutes % 60)).slice(-2)
    }

    Item {
        id: ribbonBox
        width: parent.width
        height: 54
        readonly property real span: Math.max(60, day.ribbon.to - day.ribbon.from)
        function xOf(minute) { return (minute - day.ribbon.from) / span * width }
        Rectangle {  // the day's time line
            y: 6; width: parent.width; height: 26; radius: 3
            color: day.theme.panel || "#1b1d24"
            border.color: day.theme.pillBorder || "#3a3f52"
        }
        Repeater {  // the hours
            model: Math.floor(ribbonBox.span / 60) + 1
            delegate: Text {
                readonly property int minute: day.ribbon.from + index * 60
                x: ribbonBox.xOf(minute) - width / 2
                y: 34
                visible: index % (ribbonBox.span > 12 * 60 ? 2 : 1) === 0
                color: day.muted
                font.pixelSize: 10
                text: Math.floor(minute / 60)
            }
        }
        Repeater {
            model: day.ribbon.stretches
            delegate: Rectangle {
                objectName: "ribbonStretch"
                readonly property var s: modelData
                x: ribbonBox.xOf(s.start)
                y: 8
                width: Math.max(2, ribbonBox.xOf(s.start + s.minutes) - x)
                height: 22
                radius: 2
                color: s.buffer ? day.bufferColor : s.color
                opacity: s.leisure ? 0.4 : 0.9
                border.width: s.running ? 2 : 0  // under way, not written yet
                border.color: day.ink
                ToolTip.visible: stretchMouse.containsMouse
                ToolTip.text: s.name + "  " + day.hours(s.start) + " · " + day.hours(s.minutes) + " h"
                              + (s.running ? "\n" + qsTr("under way") : "")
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
    Flow {  // which colour is which project, with its time that day
        width: parent.width
        spacing: 10
        Repeater {
            model: {
                var seen = {}, keys = []
                var all = day.ribbon.stretches.concat(day.ribbon.untimed)
                for (var i = 0; i < all.length; i++) {
                    var item = all[i]
                    if (!seen[item.path]) { seen[item.path] = { name: item.name, color: item.buffer ? day.bufferColor : item.color, minutes: 0 }; keys.push(item.path) }
                    seen[item.path].minutes += item.minutes
                }
                return keys.map(function(k) { return seen[k] })
            }
            delegate: Row {
                objectName: "ribbonLegend"
                spacing: 4
                Rectangle { width: 10; height: 10; radius: 2; color: modelData.color; anchors.verticalCenter: parent.verticalCenter }
                Text { color: day.ink; font.pixelSize: 11; text: modelData.name + " " + day.hours(modelData.minutes) }
            }
        }
    }
    Text {
        visible: day.ribbon.untimed.length > 0
        color: day.muted
        font.pixelSize: 11
        text: qsTr("Without a time of day: %1 h").arg(day.hours(day.ribbon.untimed.reduce(function(a, s) { return a + s.minutes }, 0)))
    }
    Menu {  // the gathered question, right at the red stretch (4.7)
        id: moveMenu
        objectName: "moveMenu"
        property var row: ({})
        Repeater {
            model: day.choices
            delegate: MenuItem {
                text: qsTr("Move to %1").arg(modelData.name)
                onTriggered: { timeScreen.moveFromBuffer(moveMenu.row, modelData.path); day.moved() }
            }
        }
    }
}

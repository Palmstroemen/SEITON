import QtQuick 2.15
import QtQuick.Window 2.15

// The search from the line at the top edge (2026-12-13): a small window of its own below the
// CWD button, so it can take the keys (a dock line may not). It closes at Escape, when it loses
// the focus, and when one has gone somewhere.
Window {
    id: search
    objectName: "searchWindow"
    property var theme: ({})
    property int baseFont: 13
    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
    color: theme.panel || "#202124"
    width: 380
    height: Math.min(box.implicitHeight + 16, Screen.desktopAvailableHeight * 0.7)
    property real openedAt: 0
    onActiveChanged: if (!active && visible && Date.now() - openedAt > 700) close()

    // What one sees where one is: its standard folders and its other folders.
    function openBelow(anchor, band) {
        var view = headline.view()
        var standard = (view.folders || []).map(function(f) { return f.name })
        box.here = (view.folders || []).concat(headline.children(view.cwd).filter(function(f) {
            return standard.indexOf(f.name) < 0 }))
        var p = anchor.mapToGlobal(0, 0)
        x = Math.round(p.x)
        y = band ? band.y + band.height : Math.round(p.y + anchor.height)
        openedAt = Date.now()
        show()
        raise()
        requestActivate()
        box.start()
    }

    Flickable {
        anchors.fill: parent
        anchors.margins: 8
        contentHeight: box.implicitHeight
        clip: true
        SearchBox {
            id: box
            width: parent.width
            theme: search.theme
            baseFont: search.baseFont
            onChosen: function(path) { headline.go(path); search.close() }
            onCancelled: search.close()
        }
    }
}

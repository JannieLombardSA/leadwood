// GPU Dashboard panel widget for KDE Plasma 6.
// Runs the panel reader every few seconds and shows its text. All words
// come from the reader (the app's words file); colours come from the
// Plasma theme. @READER@, @OPENER@ and @INTERVAL@ are filled in when
// GPU Dashboard installs the widget.
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.plasma5support as Plasma5Support
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root

    property string shown: "…"
    property string level: "good"
    readonly property string readerCommand: @READER@
    readonly property string openerCommand: @OPENER@

    preferredRepresentation: compactRepresentation
    toolTipMainText: "GPU Dashboard"
    toolTipSubText: ""

    // Status colours come from the Plasma theme, so they match the desktop.
    function levelColour() {
        if (root.level === "critical") {
            return Kirigami.Theme.negativeTextColor;
        }
        if (root.level === "warning") {
            return Kirigami.Theme.neutralTextColor;
        }
        return Kirigami.Theme.textColor;
    }

    Plasma5Support.DataSource {
        id: runner
        engine: "executable"
        connectedSources: []
        onNewData: function (source, data) {
            disconnectSource(source);
            if (source !== root.readerCommand) {
                return;
            }
            try {
                const reading = JSON.parse(data["stdout"]);
                root.shown = reading.text;
                root.level = reading.level;
                root.toolTipMainText = reading.title;
                root.toolTipSubText = reading.tooltip;
            } catch (error) {
                root.shown = "…";
            }
        }
    }

    Timer {
        interval: @INTERVAL@
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: runner.connectSource(root.readerCommand)
    }

    compactRepresentation: MouseArea {
        Layout.minimumWidth: label.implicitWidth + Kirigami.Units.smallSpacing * 2
        onClicked: runner.connectSource(root.openerCommand)

        PlasmaComponents.Label {
            id: label
            anchors.centerIn: parent
            text: root.shown
            color: root.levelColour()
        }
    }
}

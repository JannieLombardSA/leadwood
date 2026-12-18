// GPU Dashboard panel widget for KDE Plasma 6.
// Runs the panel reader every few seconds and shows its text. All words
// come from the reader (the app's words file); colours come from the
// Plasma theme. GPU Dashboard fills in the reader and opener commands
// and the update interval when it installs the widget.
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.plasma5support as Plasma5Support
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root

    property string shown: ""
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
            if (source === root.readerCommand) {
                root.showReading(data);
            }
        }
    }

    // Show one reading; if the reader failed, show a dash and put its
    // error in the tooltip so the problem can be seen by hovering.
    function showReading(data) {
        try {
            const reading = JSON.parse(data["stdout"]);
            root.shown = reading.text;
            root.level = reading.level;
            root.toolTipMainText = reading.title;
            root.toolTipSubText = reading.tooltip;
        } catch (error) {
            root.shown = "–";
            root.level = "good";
            root.toolTipSubText = (data["stderr"] || String(error)).trim();
        }
    }

    Timer {
        interval: @INTERVAL@
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: runner.connectSource(root.readerCommand)
    }

    // The icon and figures, used both on a panel and on the desktop.
    // The app's icon is always shown, so the widget can never be an
    // invisible gap; the figures follow it once they have been read.
    component Figures: RowLayout {
        spacing: Kirigami.Units.smallSpacing

        Kirigami.Icon {
            source: "gpu-dashboard"
            fallback: "video-display"
            Layout.preferredWidth: Kirigami.Units.iconSizes.small
            Layout.preferredHeight: Kirigami.Units.iconSizes.small
        }

        PlasmaComponents.Label {
            text: root.shown
            visible: root.shown !== ""
            color: root.levelColour()
        }
    }

    // Plasma sizes a widget from these Layout values, so they must be
    // set explicitly; without them the widget is drawn zero pixels wide.
    compactRepresentation: MouseArea {
        readonly property int padding: Kirigami.Units.smallSpacing
        implicitWidth: figures.implicitWidth + padding * 2
        implicitHeight: figures.implicitHeight
        Layout.minimumWidth: implicitWidth
        Layout.preferredWidth: implicitWidth
        Layout.minimumHeight: implicitHeight
        hoverEnabled: true
        onClicked: runner.connectSource(root.openerCommand)

        Figures {
            id: figures
            anchors.centerIn: parent
        }
    }

    fullRepresentation: MouseArea {
        implicitWidth: figures.implicitWidth
        implicitHeight: figures.implicitHeight
        Layout.minimumWidth: implicitWidth
        Layout.minimumHeight: implicitHeight
        Layout.preferredWidth: implicitWidth
        Layout.preferredHeight: implicitHeight
        onClicked: runner.connectSource(root.openerCommand)

        Figures {
            id: figures
            anchors.centerIn: parent
        }
    }
}

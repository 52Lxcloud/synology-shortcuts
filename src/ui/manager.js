Ext.define("SYNO.SDS.DesktopShortcuts.Application", {
    extend: "SYNO.SDS.AppInstance",
    appWindowName: "SYNO.SDS.DesktopShortcuts.MainWindow"
});

Ext.define("SYNO.SDS.DesktopShortcuts.MainWindow", {
    extend: "SYNO.SDS.AppWindow",
    constructor: function (a) {
        this.appInstance = a.appInstance;
        SYNO.SDS.DesktopShortcuts.MainWindow.superclass.constructor.call(this, Ext.apply({
            layout: "fit",
            resizable: true,
            cls: "syno-app-win",
            maximizable: true,
            minimizable: true,
            width: 920,
            height: 640,
            // Timestamp keeps the iframe from being served from cache.
            html: '<iframe src="webman/3rdparty/DesktopShortcuts/manage.html?t=' + new Date().getTime() +
                '" style="width:100%;height:100%;border:none;margin:0"></iframe>'
        }, a));
    }
});

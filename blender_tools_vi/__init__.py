def register():
    from . import browser, ui
    browser.register()
    ui.register()


def unregister():
    from . import browser, ui
    ui.unregister()
    browser.unregister()

from . import browser, ui


def register():
    browser.register()
    ui.register()


def unregister():
    ui.unregister()
    browser.unregister()

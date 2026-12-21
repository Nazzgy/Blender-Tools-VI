def register():
    from . import browser, ui, shader_ui
    browser.register()
    ui.register()
    shader_ui.register()


def unregister():
    from . import browser, ui, shader_ui
    shader_ui.unregister()
    ui.unregister()
    browser.unregister()

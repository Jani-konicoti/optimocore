"""Exercise keyboard access to the thumbnail menu and focus after Split/Merge at 900x620."""

from tkinter import Tk
from unittest.mock import patch

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.ui import ValidationApp


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create(grouped=True)
    batch_id = workspace.batch_id
    print(f'Testing thumbnail keyboard menu on {batch_id}.', flush=True)
    root = Tk()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        root.geometry('900x620')
        app.open_button.invoke()
        app.value.set('4321')  # Unsaved draft on document 1.
        app.review_tabs.select(app.thumbnail_tab)
        root.update()
        canvas, menu = app.thumbnail_grid.master, app.thumbnail_menu

        def visible(key):
            button = app.thumbnail_buttons[key]
            top = button.winfo_rooty()
            return (button.winfo_viewable() and top >= canvas.winfo_rooty() and
                    top + button.winfo_height() <= canvas.winfo_rooty() + canvas.winfo_height())

        def keyboard_menu(key, shortcut='<Shift-F10>'):
            button = app.thumbnail_buttons[key]
            button.focus_set()
            root.update()
            with patch.object(menu, 'tk_popup') as popup:  # A patched popup behaves like Escape.
                button.event_generate(shortcut)
                root.update()
            (x, y), = [call.args for call in popup.call_args_list]
            assert button.winfo_rootx() <= x < button.winfo_rootx() + button.winfo_width()
            assert button.winfo_rooty() <= y < button.winfo_rooty() + button.winfo_height()
            assert root.focus_lastfor() is button
            return menu.entrycget(0, 'state'), menu.entrycget(1, 'state')

        def focused(key):
            root.update()
            assert visible(key), (key, canvas.yview())
            assert root.focus_lastfor() is app.thumbnail_buttons[key]
            return True

        working = workspace.request('read')['documents']
        assert keyboard_menu((1, 0)) == ('disabled', 'disabled')
        assert keyboard_menu((1, 1), '<App>') == ('normal', 'disabled')
        assert workspace.request('read')['documents'] == working and app.value.get() == '4321'

        menu.invoke(0)  # Split before page 2 of document 1.
        assert [doc['page_group'] for doc in app.records] == [['1:0'], ['3:0'], ['2:0']], app.note.cget('text')
        assert (app.position, app.page_index) == (2, 0) and focused((2, 0))

        # Document 3 sits below the fold at 900x620 once the view returns to the top.
        canvas.yview_moveto(0)
        root.update()
        assert canvas.yview()[1] < 1 and not visible((3, 0)), canvas.yview()
        assert keyboard_menu((3, 0)) == ('disabled', 'normal')
        with patch('datavalidation_app.ui.messagebox.askyesno', return_value=False):
            menu.invoke(1)
        assert len(app.records) == 3 and (app.position, app.page_index) == (3, 0) and focused((3, 0))

        canvas.yview_moveto(0)
        root.update()
        keyboard_menu((3, 0))
        with patch('datavalidation_app.ui.messagebox.askyesno', return_value=True):
            menu.invoke(1)
        assert [doc['page_group'] for doc in app.records] == [['1:0'], ['3:0', '2:0']], app.note.cget('text')
        assert (app.position, app.page_index) == (2, 1) and focused((2, 1))

        app.first_document.invoke()
        assert app.value.get() == '4321'
        grouping = workspace.request('read')['batch']['grouping']
        app.pause_button.invoke()
        reopened = LegacyWorkspace(batch_id)
        assert reopened.request('published')['batch']['grouping'] == grouping
    finally:
        root.destroy()
        assert fingerprint_source() == source, 'Source batch 1001 changed.'
    print(f'PASS: {batch_id} Shift+F10 and Menu key, Escape, disabled actions, cancelled Merge, '
          'focus and scroll after Split/Merge at 900x620, draft kept, grouping published.')


if __name__ == '__main__':
    exercise()

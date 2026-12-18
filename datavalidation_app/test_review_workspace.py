"""Review view transitions and menu workflows, including failed publication."""

from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import Tk
import unittest
from unittest.mock import patch

from datavalidation_app.store import WorkflowError, Workspace
from datavalidation_app.ui import ValidationApp


def check_view_round_trip(app):
    """A view change must not select a different page or reconstruct inputs."""
    root = app.root
    app.review_tabs.select(app.scan_tab)
    root.update()
    page = (app.position, app.page_index, tuple(app.scan_pages), app.thumbnail_selection.get())
    inputs = dict(app.field_inputs)
    drafts = {key: value.get() for key, value in inputs.items()} or {0: app.value.get()}
    if app.customer_review:
        width = app.review_split.sashpos(0)
    else:
        width = app.review_content.sashpos(0)
    app.review_tabs.select(app.thumbnail_tab)
    root.update()
    assert app.thumbnail_tab.winfo_viewable()
    assert not app.preview.winfo_viewable()
    assert not app.single_editor.winfo_viewable() and not app.multi_editor.winfo_viewable()
    assert app.thumbnail_tab.winfo_width() >= app.review_content.winfo_width() - 30
    assert app.thumbnail_tab.winfo_height() > 150
    assert (not app.note.cget('text') or app.note.winfo_viewable()) and app.scan_status.winfo_viewable()
    if app.customer_review:
        assert not app.review_form.winfo_viewable()
    else:
        assert str(app.queue_panel) not in app.review_content.panes()
    app.review_tabs.select(app.scan_tab)
    root.update()
    assert app.preview.winfo_viewable()
    assert (app.position, app.page_index, tuple(app.scan_pages), app.thumbnail_selection.get()) == page
    assert dict(app.field_inputs) == inputs
    assert ({key: value.get() for key, value in inputs.items()} or {0: app.value.get()}) == drafts
    if app.customer_review:
        assert app.review_form.winfo_viewable() and app.review_split.sashpos(0) == width
    else:
        assert app.queue_panel.winfo_viewable() and app.review_content.sashpos(0) == width


def invoke(app, label):
    app.sync_review_menus()  # Native menu posting calls the same callback.
    menu, index, _ = app.menu_actions[label]
    menu.invoke(index)
    app.root.update()


class ReviewWorkspaceTest(unittest.TestCase):
    def test_views_and_menu_pause_recovery(self):
        with TemporaryDirectory() as folder:
            root = Tk()
            try:
                app = ValidationApp(root, Workspace(Path(folder) / 'review.sqlite'))
                root.geometry('900x620')
                invoke(app, 'Open batch')
                root.update()
                app.value.set('2468')
                for geometry in ('900x620', '1120x720'):
                    root.geometry(geometry)
                    check_view_round_trip(app)
                for _, _, control in app.menu_actions.values():
                    self.assertFalse(control.winfo_manager())
                app.review_tabs.select(app.thumbnail_tab)
                root.update()
                with patch.object(app.workspace, 'pause', side_effect=WorkflowError('Publication blocked')):
                    invoke(app, 'Pause batch')
                self.assertTrue(app.active)
                self.assertEqual(app.value.get(), '2468')
                self.assertIn('Publication blocked', app.note.cget('text'))
                self.assertTrue(app.note.winfo_viewable())
                menu, index, _ = app.menu_actions['Pause batch']
                self.assertEqual(str(menu.entrycget(index, 'state')), 'normal')
                invoke(app, 'Pause batch')
                self.assertFalse(app.active)
                self.assertEqual(str(menu.entrycget(index, 'state')), 'disabled')
                self.assertEqual(app.file_menu.entrycget(0, 'label'), 'Resume batch')
                invoke(app, 'Open batch')
                self.assertTrue(app.active)
            finally:
                root.destroy()

    def test_menu_completion_gate_and_preferences(self):
        with TemporaryDirectory() as folder:
            root = Tk()
            try:
                app = ValidationApp(root, Workspace(Path(folder) / 'review.sqlite'))
                invoke(app, 'Open batch')
                with patch.object(app.workspace, 'finish') as finish:
                    invoke(app, 'Complete batch')
                    finish.assert_not_called()
                with patch('datavalidation_app.ui.ReviewPreferencesDialog') as dialog:
                    dialog.return_value.result = None
                    invoke(app, 'Review preferences…')
                    dialog.assert_called_once()
                for value in ('1234', '5678'):
                    app.value.set(value)
                    # Keep the existing keyboard confirmation path.
                    app.entry.focus_force()
                    root.update()
                    app.entry.event_generate('<Return>')
                    root.update()
                    if app.position == 1:
                        app.next.invoke()
                self.assertEqual(app.workspace.batches()[0]['confirmed'], 2)
                invoke(app, 'Complete batch')
                self.assertFalse(app.active)
                menu, index, _ = app.menu_actions['Complete batch']
                self.assertEqual(str(menu.entrycget(index, 'state')), 'disabled')
                self.assertIn('Batch complete', app.note.cget('text'))
            finally:
                root.destroy()


if __name__ == '__main__':
    unittest.main()

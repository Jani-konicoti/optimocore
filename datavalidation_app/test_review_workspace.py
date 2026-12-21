"""Review view transitions and menu workflows, including failed publication."""

from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import Tk
import unittest
from unittest.mock import patch

from PIL import Image

from datavalidation_app.review_preferences import IMAGE_FITS, load_preferences
from datavalidation_app.store import WorkflowError, Workspace
from datavalidation_app.ui import ValidationApp


def view_option_selected(app, label):
    menu = app.view_menu
    return app.root.getvar(menu.entrycget(label, 'variable')) == menu.entrycget(label, 'value')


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
    app.view_menu.invoke('Thumbnails')
    root.update()
    assert view_option_selected(app, 'Thumbnails')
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
    app.view_menu.invoke('Scan')
    root.update()
    assert view_option_selected(app, 'Scan')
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
    def test_view_menu_tracks_tabs_fit_zoom_and_ruler(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            Image.new('RGB', (288, 224), 'white').save(folder / 'reference.tif')
            with patch('datavalidation_app.ui.FIXTURE_IMAGES', folder), patch(
                'datavalidation_app.review_preferences.PREFERENCES_PATH', folder / 'preferences.json'
            ):
                root = Tk()
                try:
                    app = ValidationApp(root, Workspace(folder / 'review.sqlite'))
                    root.geometry('900x620')
                    root.update()
                    menu = app.view_menu
                    self.assertEqual(str(app.menubar.entrycget('View', 'underline')), '0')
                    image_actions = (*IMAGE_FITS, 'Zoom in', 'Zoom out', 'Reading ruler')
                    for label in image_actions:
                        self.assertEqual(str(menu.entrycget(label, 'state')), 'disabled')
                        menu.invoke(label)
                    self.assertFalse(app.ruler_visible.get())
                    self.assertTrue(view_option_selected(app, 'Fit page'))
                    self.assertTrue(view_option_selected(app, 'Scan'))
                    invoke(app, 'Open batch')
                    app.value.set('2468')
                    app.review_tabs.select(app.thumbnail_tab)
                    root.update()
                    self.assertTrue(view_option_selected(app, 'Thumbnails'))
                    menu.invoke('Scan')
                    root.update()
                    self.assertTrue(view_option_selected(app, 'Scan'))
                    self.assertTrue(app.preview.winfo_viewable())

                    menu.invoke('Fit width')
                    self.assertTrue(view_option_selected(app, 'Fit width'))
                    self.assertEqual(app.fit_selector.get(), 'Fit width')
                    self.assertEqual(load_preferences().image_fit, 'Fit width')
                    app.fit_height.invoke()
                    self.assertTrue(view_option_selected(app, 'Fit height'))
                    with patch('datavalidation_app.ui.save_preferences', side_effect=OSError('read-only settings')):
                        menu.invoke('Fit page')
                    self.assertTrue(view_option_selected(app, 'Fit height'))
                    self.assertEqual(load_preferences().image_fit, 'Fit height')
                    self.assertIn('Could not save review preferences.', app.note.cget('text'))

                    for _ in range(24):
                        menu.invoke('Zoom in')
                    self.assertEqual(str(menu.entrycget('Zoom in', 'state')), 'disabled')
                    self.assertFalse(any(view_option_selected(app, fit) for fit in IMAGE_FITS))
                    self.assertEqual(app.fit_selector.get(), 'Manual zoom')
                    for _ in range(24):
                        menu.invoke('Zoom out')
                    self.assertEqual(str(menu.entrycget('Zoom out', 'state')), 'disabled')
                    self.assertEqual(load_preferences().image_fit, 'Fit height')
                    menu.invoke('Fit height')
                    self.assertTrue(view_option_selected(app, 'Fit height'))
                    self.assertIsNone(app.manual_zoom)

                    menu.invoke('Reading ruler')
                    self.assertTrue(app.ruler_button.instate(('selected',)))
                    self.assertTrue(app.preview.find_withtag('reading-ruler'))
                    app.ruler_button.invoke()
                    checked = root.getvar(menu.entrycget('Reading ruler', 'variable'))
                    self.assertFalse(root.getboolean(checked))
                    self.assertFalse(app.preview.find_withtag('reading-ruler'))
                    self.assertTrue(app.previous.instate(('disabled',)))
                    app.next.invoke()
                    root.update()
                    self.assertTrue(app.next.instate(('disabled',)))
                    for label in image_actions:
                        self.assertEqual(str(menu.entrycget(label, 'state')), 'disabled')
                    app.previous.invoke()
                    self.assertEqual(app.value.get(), '2468')
                    self.assertEqual(app.workspace.documents(1001)[0]['value'], 'ABCD')
                finally:
                    root.destroy()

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

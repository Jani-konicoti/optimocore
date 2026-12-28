"""Optimo Monitor: the supervisor application, separate from DataValidation."""

from argparse import ArgumentParser
from tkinter import Tk

from datavalidation_app.monitor import MonitorPanel


def open_monitor():
    root = Tk()
    root.title('Optimo Monitor')
    root.geometry('1236x662')
    root.minsize(900, 520)
    panel = MonitorPanel(root)
    panel.pack(fill='both', expand=True)
    panel.refresh()
    return root


if __name__ == '__main__':
    ArgumentParser(prog='python -m monitor_app',
                   description='Optimo Monitor for the isolated SQL fixture').parse_args()
    open_monitor().mainloop()

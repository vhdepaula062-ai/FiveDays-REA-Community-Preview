"""FiveDays REA R39: native frameless window chrome, without altering the app routes."""
from __future__ import annotations
import sys
from pathlib import Path
import webview

TITLE = "FiveDays REA - R39 (Agentes + Pentest)"
ROOT = Path(sys._MEIPASS) if getattr(sys,"frozen",False) else Path(__file__).resolve().parent
ICON = ROOT / "fivedays-hydra.ico"

def bind_window(window):
    """Expose only window controls, retaining the existing page and JS API."""
    state={"maximized":bool(getattr(window,"maximized",False))}
    def mark_maximized(*_):
        state["maximized"]=True
    def mark_restored(*_):
        state["maximized"]=False
    window.events.maximized += mark_maximized
    window.events.restored += mark_restored
    def window_state():
        return dict(state)
    def window_minimize():
        window.minimize()
        return True
    def window_toggle_maximize():
        if state["maximized"]:
            window.restore()
            state["maximized"]=False
        else:
            window.maximize()
            state["maximized"]=True
        return dict(state)
    def window_close():
        window.destroy()
        return True
    def window_control(action):
        if action == 'minimize':
            return window_minimize()
        if action == 'maximize':
            return window_toggle_maximize()
        if action == 'close':
            return window_close()
        return False
    window.expose(window_state,window_minimize,window_toggle_maximize,window_close,window_control)
    return state

def install(module=webview):
    """Call once, before desktop.main(). Uses pywebview's documented native window API."""
    if getattr(module,"_five_days_rea_installed",False):
        return
    original_window=module.create_window
    original_start=module.start
    def create_window(_title,*args,**kwargs):
        kwargs["frameless"]=True
        kwargs["easy_drag"]=False
        kwargs["shadow"]=True
        kwargs["background_color"]="#07080a"
        window=original_window(TITLE,*args,**kwargs)
        if window is None:
            raise RuntimeError("NÃ£o foi possÃ­vel criar a janela FiveDays REA.")
        bind_window(window)
        return window
    def start(*args,**kwargs):
        if ICON.is_file():
            kwargs["icon"]=str(ICON)
        return original_start(*args,**kwargs)
    module.create_window=create_window
    module.start=start
    module._five_days_rea_installed=True



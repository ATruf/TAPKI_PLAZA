from nicegui import app, ui

from .config import ASSETS
from .auth_page import register_auth_page
from .constructor_page import register_constructor_page
from .profile_page import register_profile_page
from .manager_page import register_manager_page


def register_pages():
    app.add_static_files('/parts', ASSETS)
    ui.add_head_html('''<style>
      html, body { margin:0; min-height:100%; }
      body { min-height:100vh; min-height:100dvh; }
      body:has(.auth-screen) { overflow:hidden; }
      .auth-screen {
        position:fixed; inset:0; z-index:0; isolation:isolate;
        width:100%; height:100vh; height:100dvh;
        box-sizing:border-box; overflow:hidden;
        display:flex; align-items:center; justify-content:center;
        padding:clamp(14px, 3vw, 28px);
        background:radial-gradient(circle at top left, rgba(255,255,255,.82), transparent 34%),
                   linear-gradient(135deg,#eef2f7 0%,#dce5ee 55%,#d3dde8 100%);
      }
      .auth-card {
        position:relative; z-index:2;
        width:min(100%, 32rem);
        max-height:calc(100dvh - 2 * clamp(14px, 3vw, 28px));
        overflow-y:auto;
        background:rgba(255,255,255,.94);
        backdrop-filter:blur(12px);
        border-radius:24px;
        box-shadow:0 20px 50px rgba(15,23,42,.14);
      }
      .auth-marquee, .marquee-line { animation:none !important; }
      .auth-marquee {
        position:absolute; inset:-50vmax; z-index:1;
        display:flex; flex-direction:column; justify-content:center;
        gap:clamp(12px, 2vmin, 30px); transform:rotate(-18deg);
        pointer-events:none; user-select:none; opacity:.11; overflow:hidden;
      }
      .marquee-line {
        flex:none; white-space:nowrap; width:max-content;
        font-family:Inter, ui-sans-serif, system-ui, sans-serif;
        font-size:clamp(2rem, 8vmax, 8rem);
        line-height:1.02; font-weight:950; letter-spacing:-.065em;
        color:#15283c; text-transform:uppercase;
      }
      .marquee-line:nth-child(2n) { transform:translateX(-1.5em); }
      @media (max-width:640px) {
        .auth-card { border-radius:20px; }
      }
    </style>''', shared=True)
    register_auth_page()
    register_constructor_page()
    register_profile_page()
    register_manager_page()

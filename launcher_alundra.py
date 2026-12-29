import os
import sys
import subprocess
import tkinter as tk
from tkinter import messagebox, filedialog
from pathlib import Path
from PIL import Image, ImageDraw, ImageTk
import customtkinter as ctk

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent

GAME_WORK_DIR = BASE_DIR
if not (GAME_WORK_DIR / "game.toml").exists() and (BASE_DIR / "build-v11" / "game.toml").exists():
    GAME_WORK_DIR = BASE_DIR / "build-v11"

GAME_EXE = GAME_WORK_DIR / "Alundra_Recompiled.exe"
if not GAME_EXE.exists():
    alt = BASE_DIR / "build-v11" / "Alundra_Recompiled.exe"
    if alt.exists():
        GAME_EXE = alt

DISC_DIR = GAME_WORK_DIR / "disc"
SAVES_DIR = GAME_WORK_DIR / "saves"
SETUP_EXE = BASE_DIR / "tools" / "Alundra_Setup.exe"
SETUP_SCRIPT = BASE_DIR / "tools" / "setup_disc.py"

C_BG_NAVY      = "#0C1424"
C_BG_CARD      = "#101B30"
C_BG_INPUT     = "#0A1120"
C_CARD_HOVER   = "#162440"
C_BORDER       = "#223454"
C_GOLD         = "#F5B800"
C_GOLD_HOVER   = "#FFCA28"
C_GOLD_DIM     = "#6E5410"
C_TEXT_WHITE   = "#F4F7FC"
C_TEXT_MUTED   = "#8A9BB8"
C_GREEN        = "#3CE37D"
C_RED          = "#FF5C5C"


def parse_toml(path: Path) -> dict:
    data = {}
    if not path.exists():
        return data
    section = ""
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            if section not in data:
                data[section] = {}
            continue
        if "=" in line:
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
                v = v[1:-1]
            if section:
                data[section][k] = v
            else:
                data[k] = v
    return data


def save_mod_state(work_dirs: list, hd_textures_enabled: bool, shader_val: str, tex_filt: str):
    for wdir in work_dirs:
        try:
            mods_dir = wdir / "mods"
            mods_dir.mkdir(parents=True, exist_ok=True)
            for serial in ("SLES-01258", "SLUS-00553", "SCES-00840", "SCPS-10050"):
                tp = mods_dir / "texture-packs" / serial
                (tp / "replacements").mkdir(parents=True, exist_ok=True)
                (tp / "dumps").mkdir(parents=True, exist_ok=True)
            sharp_mode = "smooth" if "crt" in str(shader_val).lower() else "sharp"
            state_path = mods_dir / "state.toml"
            toml_text = f"""format_version = 2

[[package]]
id = "psx.enhancement.hd-textures"
version = "1.0.0"

[[package]]
id = "psx.enhancement.image-filtering"
version = "1.0.0"

[[feature]]
package_id = "psx.enhancement.hd-textures"
id = "hd-textures"
enabled = {"true" if hd_textures_enabled else "false"}
[feature.values]
dump = "false"
replacements = "{"true" if hd_textures_enabled else "false"}"
[feature.resources]
pack = "mods/texture-packs/SLES-01258"

[[feature]]
package_id = "psx.enhancement.image-filtering"
id = "image-filtering"
enabled = true
[feature.values]
fmv_filtering = "bicubic"
smoothing = "{sharp_mode}"
texture_filtering = "{tex_filt}"
"""
            state_path.write_text(toml_text, encoding="utf-8")
        except Exception:
            pass


class AlundraModernLauncher(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title("Alundra Recompiled — 4K HD-2D Launcher (v1.1)")
        self.configure(fg_color=C_BG_NAVY)
        self.geometry("1160x720")
        self.minsize(960, 620)
        self.after(10, lambda: self.state("zoomed"))

        for ic in (BASE_DIR / "assets" / "img" / "icon.ico", BASE_DIR / "assets" / "psxrecomp.ico"):
            if ic.exists():
                try:
                    self.iconbitmap(str(ic))
                    break
                except Exception:
                    pass

        self.is_fullscreen = False
        self.bind("<F11>", self.toggle_fullscreen)
        self.bind("<Alt-Return>", self.toggle_fullscreen)
        self.bind("<Return>", lambda e: self.launch_game())
        self.bind("<Escape>", lambda e: self.destroy())

        self.exec_mode = tk.StringVar(value="native")
        self.game_fullscreen = tk.IntVar(value=1)
        self.aspect_ratio = tk.StringVar(value="16:9")
        self.resolution = tk.StringVar(value="1080p")
        self.supersample = tk.StringVar(value="1.0")
        self.fps_mode = tk.StringVar(value="60 FPS Nativo")
        self.pgxp_enabled = tk.BooleanVar(value=False)
        self.post_shader = tk.StringVar(value="shaders/hd2d.pfx")
        self.text_upscale = tk.StringVar(value="xbr")
        self.vsync_enabled = tk.StringVar(value="off")
        self.spu_hq_enabled = tk.BooleanVar(value=True)
        self.analog_mode = tk.StringVar(value="digital")
        self.hd_textures_enabled = tk.BooleanVar(value=True)
        self.active_look = tk.StringVar(value="hd2d_169")
        self.current_tab = "play"
        self.detected_serial = "SLES-01258"
        self.detected_disc = "disc/Alundra.chd"

        self.load_existing_toml()
        self.build_ui()

    def toggle_fullscreen(self, event=None):
        self.is_fullscreen = not self.is_fullscreen
        self.attributes("-fullscreen", self.is_fullscreen)

    def load_existing_toml(self):
        toml_path = GAME_WORK_DIR / "game.toml"
        if toml_path.exists():
            data = parse_toml(toml_path)
            if "game" in data:
                g = data["game"]
                self.detected_serial = g.get("id", "SLES-01258")
                self.detected_disc = g.get("disc", "disc/Alundra.chd")
                if self.detected_serial != "SLES-01258":
                    self.exec_mode.set("multiregion")
            if "video" in data:
                v = data["video"]
                if "fullscreen" in v:
                    try:
                        self.game_fullscreen.set(int(v["fullscreen"]))
                    except ValueError:
                        self.game_fullscreen.set(1 if v["fullscreen"].lower() == "true" else 0)
                if "aspect_ratio" in v: self.aspect_ratio.set(v["aspect_ratio"])
                if "internal_resolution" in v: self.resolution.set(v["internal_resolution"])
                if "supersample" in v: self.supersample.set(v["supersample"])
                if "geometry_correction" in v: self.pgxp_enabled.set(v["geometry_correction"].lower() == "true")
                if "post_shader" in v:
                    ps = v["post_shader"]
                    self.post_shader.set("none" if ps == "" else ps)
                if "texture_filtering" in v and v["texture_filtering"] in ("xbr", "nearest", "bilinear"):
                    self.text_upscale.set(v["texture_filtering"])
                if "vsync" in v: self.vsync_enabled.set(v["vsync"])
                if v.get("frame_generation", "false").lower() == "true":
                    self.fps_mode.set("Frame Gen (Experimental)")
                elif v.get("frame_interpolation", "false").lower() == "true":
                    fps = v.get("frame_interpolation_fps", "120")
                    self.fps_mode.set("144 FPS (Interpolación)" if fps == "144" else "120 FPS (Interpolación)")
            if "audio" in data:
                a = data["audio"]
                if "spu_hq" in a: self.spu_hq_enabled.set(a["spu_hq"].lower() == "true")
            if "controller" in data:
                c = data["controller"]
                if "default_mode" in c: self.analog_mode.set(c["default_mode"])

    def build_ui(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=0, minsize=380)
        self.grid_columnconfigure(1, weight=1)

        left = ctk.CTkFrame(self, fg_color="#070B14", corner_radius=0, width=380)
        left.grid(row=0, column=0, sticky="nsew")
        left.grid_propagate(False)

        self._poster_lbl = ctk.CTkLabel(left, text="", fg_color="#070B14")
        self._poster_lbl.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self._poster_raw = None
        for p in (
            BASE_DIR / "assets" / "img" / "poster.png",
            getattr(sys, "_MEIPASS", "") and Path(getattr(sys, "_MEIPASS")) / "assets" / "img" / "poster.png",
        ):
            if p and Path(p).exists():
                self._poster_raw = Image.open(p).convert("RGB")
                break
        if self._poster_raw is None:
            self._poster_raw = Image.new("RGB", (380, 720), "#0F1E36")
        self._poster_last_size = (0, 0)
        left.bind("<Configure>", self._render_poster)
        self.after(50, lambda: self._render_poster_size(left.winfo_width() or 380, left.winfo_height() or 720))

        badge = ctk.CTkFrame(left, fg_color="#080E1A", corner_radius=8)
        badge.place(relx=0.05, rely=0.97, anchor="sw", relwidth=0.90)
        ctk.CTkLabel(badge, text="Alundra (1997)", font=ctk.CTkFont(family="Segoe UI", size=17, weight="bold"),
                     text_color=C_TEXT_WHITE).pack(anchor="w", padx=12, pady=(8, 0))
        ctk.CTkLabel(badge, text="Matrix Software · Sony · Edición 4K HD-2D",
                     font=ctk.CTkFont(family="Segoe UI", size=11), text_color=C_TEXT_MUTED).pack(anchor="w", padx=12, pady=(1, 0))
        ctk.CTkLabel(badge, text="Soporte Multi-Región + Definitive Edition",
                     font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"), text_color=C_GOLD).pack(anchor="w", padx=12, pady=(1, 8))

        right = ctk.CTkFrame(self, fg_color=C_BG_NAVY, corner_radius=0)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_rowconfigure(2, weight=1)
        right.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(right, fg_color="transparent", height=80)
        header.grid(row=0, column=0, sticky="ew", padx=32, pady=(14, 0))
        header.grid_propagate(False)
        ctk.CTkLabel(header, text="Alundra", font=ctk.CTkFont(family="Segoe UI", size=34, weight="bold"),
                     text_color=C_TEXT_WHITE).place(x=0, y=2)
        self.subtitle_lbl = ctk.CTkLabel(
            header, text=f"Listo · {self.detected_serial} · Pulsa Jugar o Enter",
            font=ctk.CTkFont(family="Segoe UI", size=12), text_color=C_TEXT_MUTED
        )
        self.subtitle_lbl.place(x=2, y=50)

        tab_bar = ctk.CTkFrame(right, fg_color="transparent", height=40)
        tab_bar.grid(row=1, column=0, sticky="ew", padx=32, pady=(4, 0))
        self.tab_buttons = {}
        self.tab_underlines = {}
        for tid, label in [
            ("play", "Jugar"),
            ("picture", "Imagen y FPS"),
            ("shaders", "Shaders y Texturas"),
            ("controls", "Controles"),
        ]:
            tf = ctk.CTkFrame(tab_bar, fg_color="transparent")
            tf.pack(side="left", padx=(0, 26))
            btn = ctk.CTkButton(
                tf, text=label, fg_color="transparent", hover_color=C_BG_CARD,
                text_color=C_TEXT_WHITE if tid == "play" else C_TEXT_MUTED,
                font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
                width=20, height=32, corner_radius=4, command=lambda t=tid: self.select_tab(t)
            )
            btn.pack()
            ul = ctk.CTkFrame(tf, height=3, fg_color=C_GOLD if tid == "play" else "transparent", corner_radius=2)
            ul.pack(fill="x", pady=(2, 0))
            self.tab_buttons[tid] = btn
            self.tab_underlines[tid] = ul

        ctk.CTkFrame(right, height=1, fg_color=C_BORDER).grid(row=1, column=0, sticky="sew", padx=32)

        self.content_area = ctk.CTkFrame(right, fg_color="transparent")
        self.content_area.grid(row=2, column=0, sticky="nsew", padx=32, pady=(8, 4))
        self.content_area.grid_rowconfigure(0, weight=1)
        self.content_area.grid_columnconfigure(0, weight=1)

        self.pages = {}
        for tid in ("play", "picture", "shaders", "controls"):
            p = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent",
                                       scrollbar_button_color=C_BORDER, scrollbar_button_hover_color=C_GOLD)
            self.pages[tid] = p

        self.build_play_page(self.pages["play"])
        self.build_picture_page(self.pages["picture"])
        self.build_shaders_page(self.pages["shaders"])
        self.build_controls_page(self.pages["controls"])

        footer = ctk.CTkFrame(right, fg_color="transparent", height=64)
        footer.grid(row=3, column=0, sticky="ew", padx=32, pady=(0, 14))
        ctk.CTkFrame(footer, height=1, fg_color=C_BORDER).pack(fill="x", pady=(0, 10))

        self.footer_lbl = ctk.CTkLabel(
            footer, text="La configuración se guarda al pulsar Jugar.",
            font=ctk.CTkFont(family="Segoe UI", size=11), text_color=C_TEXT_MUTED
        )
        self.footer_lbl.pack(side="left")

        self.play_btn = ctk.CTkButton(
            footer, text="JUGAR", fg_color=C_GOLD, hover_color=C_GOLD_HOVER,
            text_color="#0A101D", font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
            width=160, height=44, corner_radius=6, command=self.launch_game
        )
        self.play_btn.pack(side="right")

        self.select_tab("play")
        self.update_disc_status()

    def _render_poster(self, event):
        self._render_poster_size(event.width, event.height)

    def _render_poster_size(self, w: int, h: int):
        if w < 10 or h < 10 or (w, h) == self._poster_last_size:
            return
        self._poster_last_size = (w, h)
        src = self._poster_raw
        scale = max(w / src.width, h / src.height)
        nw, nh = max(1, int(src.width * scale)), max(1, int(src.height * scale))
        resized = src.resize((nw, nh), Image.Resampling.LANCZOS)
        left_x = (nw - w) // 2
        top_y = (nh - h) // 2
        cropped = resized.crop((left_x, top_y, left_x + w, top_y + h)).convert("RGBA")
        grad = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        drw = ImageDraw.Draw(grad)
        y0 = int(h * 0.55)
        for y in range(y0, h):
            alpha = int(235 * ((y - y0) / max(1, h - y0)) ** 1.4)
            drw.line([(0, y), (w, y)], fill=(7, 11, 20, alpha))
        final_img = Image.alpha_composite(cropped, grad).convert("RGB")
        self._poster_tk = ImageTk.PhotoImage(final_img)
        self._poster_lbl.configure(image=self._poster_tk)

    def select_tab(self, tid: str):
        self.current_tab = tid
        for k, page in self.pages.items():
            if k == tid:
                page.grid(row=0, column=0, sticky="nsew")
                self.tab_buttons[k].configure(text_color=C_TEXT_WHITE)
                self.tab_underlines[k].configure(fg_color=C_GOLD)
            else:
                page.grid_forget()
                self.tab_buttons[k].configure(text_color=C_TEXT_MUTED)
                self.tab_underlines[k].configure(fg_color="transparent")

    def build_play_page(self, page):
        ctk.CTkLabel(page, text="Modo de Ejecución (Región / ROM Hack)", font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                     text_color=C_TEXT_MUTED).pack(anchor="w", pady=(2, 6))

        mode_row = ctk.CTkFrame(page, fg_color="transparent")
        mode_row.pack(fill="x", pady=(0, 8))
        mode_row.grid_columnconfigure((0, 1), weight=1, uniform="m")

        self.mode_cards = {}
        for col, (mid, title, sub) in enumerate([
            ("native", "Español Oficial (SLES-01258)", "Recompilación nativa x64 · Máximo rendimiento"),
            ("multiregion", "Multi-Región / ROM Hack", "USA, Europa, Japón y Alundra Definitive Edition"),
        ]):
            active = (self.exec_mode.get() == mid)
            card = ctk.CTkFrame(mode_row, fg_color=C_BG_CARD, corner_radius=8, border_width=2,
                                border_color=C_GOLD if active else C_BORDER, height=62)
            card.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 6, 6 if col == 0 else 0))
            card.grid_propagate(False)
            t = ctk.CTkLabel(card, text=title, font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"), text_color=C_TEXT_WHITE)
            t.place(x=12, y=10)
            dot = ctk.CTkLabel(card, text="●", font=ctk.CTkFont(size=12), text_color=C_GOLD if active else C_BORDER)
            dot.place(relx=0.95, y=10, anchor="ne")
            s = ctk.CTkLabel(card, text=sub, font=ctk.CTkFont(family="Segoe UI", size=10), text_color=C_TEXT_MUTED)
            s.place(x=12, y=34)
            self.mode_cards[mid] = (card, dot)
            for w in (card, t, s, dot):
                w.bind("<Button-1>", lambda e, m=mid: self.select_exec_mode(m))

        ctk.CTkLabel(page, text="Imagen del disco (BIN/CUE, CHD, ISO, PBP)", font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                     text_color=C_TEXT_MUTED).pack(anchor="w", pady=(6, 4))

        disc_row = ctk.CTkFrame(page, fg_color="transparent")
        disc_row.pack(fill="x", pady=(0, 2))
        disc_box = ctk.CTkFrame(disc_row, fg_color=C_BG_INPUT, corner_radius=6, border_width=1, border_color=C_BORDER, height=36)
        disc_box.pack(side="left", fill="x", expand=True, padx=(0, 8))
        disc_box.pack_propagate(False)
        ctk.CTkLabel(disc_box, text=str(DISC_DIR), font=ctk.CTkFont(family="Consolas", size=11),
                     text_color=C_TEXT_WHITE).pack(side="left", padx=12)
        ctk.CTkButton(disc_row, text="Preparar disco...", fg_color=C_BG_CARD, hover_color=C_CARD_HOVER,
                      border_width=1, border_color=C_GOLD, text_color=C_TEXT_WHITE,
                      font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                      width=130, height=36, corner_radius=6, command=self.run_setup_disc).pack(side="right")

        self.disc_status_lbl = ctk.CTkLabel(page, text="Comprobando disco...", font=ctk.CTkFont(family="Segoe UI", size=11), text_color=C_GOLD)
        self.disc_status_lbl.pack(anchor="w", pady=(2, 8))

        ctk.CTkLabel(page, text="Aspecto visual", font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                     text_color=C_TEXT_MUTED).pack(anchor="w", pady=(4, 6))

        look_row = ctk.CTkFrame(page, fg_color="transparent")
        look_row.pack(fill="x", pady=(0, 8))
        look_row.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="l")

        self.look_cards = {}
        looks = [
            ("original", "Original 1997", "4:3 clásico, shader CRT\nscanlines Trinitron.", False,
             lambda: self.apply_look("original", "4:3", "native", "1.0", "shaders/crt_scanlines.pfx", 1, "nearest")),
            ("hd2d_169", "4K HD-2D 16:9", "16:9 sin estirar, shader\nHD-2D y filtro xBR.", True,
             lambda: self.apply_look("hd2d_169", "16:9", "1080p", "1.0", "shaders/hd2d.pfx", 1, "xbr")),
            ("ultrawide", "21:9 Ultrawide", "21:9 ultra-panorámico,\nHD-2D + xBR.", False,
             lambda: self.apply_look("ultrawide", "21:9", "1080p", "1.0", "shaders/hd2d.pfx", 1, "xbr")),
            ("custom", "Personalizado", "Ajusta resolución, FPS\ny shaders manualmente.", False,
             lambda: self.select_tab("picture")),
        ]
        for col, (lid, title, desc, rec, cb) in enumerate(looks):
            wrap = ctk.CTkFrame(look_row, fg_color="transparent")
            wrap.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 5, 5 if col < 3 else 0))
            card = ctk.CTkFrame(wrap, fg_color=C_BG_CARD, corner_radius=8, border_width=2,
                                border_color=C_GOLD if self.active_look.get() == lid else C_BORDER, height=86)
            card.pack(fill="both", expand=True, pady=(8, 0))
            card.pack_propagate(False)
            t = ctk.CTkLabel(card, text=title, font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"), text_color=C_TEXT_WHITE)
            t.place(x=10, y=10)
            d = ctk.CTkLabel(card, text=desc, font=ctk.CTkFont(family="Segoe UI", size=10), text_color=C_TEXT_MUTED, justify="left")
            d.place(x=10, y=36)
            if rec:
                rb = ctk.CTkFrame(wrap, fg_color=C_GOLD, corner_radius=4, height=18)
                rb.place(relx=0.5, y=0, anchor="n")
                ctk.CTkLabel(rb, text="Recomendado", font=ctk.CTkFont(family="Segoe UI", size=9, weight="bold"),
                             text_color="#0A101D").pack(padx=6, pady=0)
            self.look_cards[lid] = card
            for w in (card, t, d):
                w.bind("<Button-1>", lambda e, fn=cb: fn())

        ctk.CTkLabel(page, text="Partidas guardadas (Memory Card y Quick Saves)", font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                     text_color=C_TEXT_MUTED).pack(anchor="w", pady=(6, 4))

        save_row = ctk.CTkFrame(page, fg_color="transparent")
        save_row.pack(fill="x", pady=(0, 4))
        save_box = ctk.CTkFrame(save_row, fg_color=C_BG_INPUT, corner_radius=6, border_width=1, border_color=C_BORDER, height=36)
        save_box.pack(side="left", fill="x", expand=True, padx=(0, 8))
        save_box.pack_propagate(False)
        ctk.CTkLabel(save_box, text=str(SAVES_DIR), font=ctk.CTkFont(family="Consolas", size=11),
                     text_color=C_TEXT_WHITE).pack(side="left", padx=12)
        ctk.CTkButton(save_row, text="Abrir...", fg_color=C_BG_CARD, hover_color=C_CARD_HOVER,
                      border_width=1, border_color=C_GOLD, text_color=C_TEXT_WHITE,
                      font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                      width=100, height=36, corner_radius=6, command=self.open_saves_dir).pack(side="right")

    def select_exec_mode(self, mid: str):
        self.exec_mode.set(mid)
        for k, (card, dot) in self.mode_cards.items():
            active = (k == mid)
            card.configure(border_color=C_GOLD if active else C_BORDER)
            dot.configure(text_color=C_GOLD if active else C_BORDER)

    def apply_look(self, lid, aspect, res, ss, shader, fs, tex_filt):
        self.active_look.set(lid)
        self.aspect_ratio.set(aspect)
        self.resolution.set(res)
        self.supersample.set(ss)
        self.post_shader.set(shader)
        self.game_fullscreen.set(fs)
        self.text_upscale.set(tex_filt)
        for k, card in self.look_cards.items():
            card.configure(border_color=C_GOLD if k == lid else C_BORDER)

    def build_picture_page(self, page):
        def add_opt(lbl, var, vals):
            r = ctk.CTkFrame(page, fg_color=C_BG_CARD, corner_radius=8, border_width=1, border_color=C_BORDER)
            r.pack(fill="x", pady=5)
            ctk.CTkLabel(r, text=lbl, font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                         text_color=C_TEXT_WHITE).pack(side="left", padx=14, pady=10)
            ctk.CTkOptionMenu(r, values=vals, variable=var, fg_color=C_BG_INPUT, button_color=C_GOLD,
                              button_hover_color=C_GOLD_HOVER, text_color=C_TEXT_WHITE,
                              dropdown_fg_color=C_BG_CARD, width=200,
                              command=lambda *_: self._mark_custom()).pack(side="right", padx=14)

        def add_sw(lbl, var):
            r = ctk.CTkFrame(page, fg_color=C_BG_CARD, corner_radius=8, border_width=1, border_color=C_BORDER)
            r.pack(fill="x", pady=5)
            ctk.CTkLabel(r, text=lbl, font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                         text_color=C_TEXT_WHITE).pack(side="left", padx=14, pady=10)
            ctk.CTkSwitch(r, text="", variable=var, progress_color=C_GOLD,
                          command=self._mark_custom).pack(side="right", padx=14)

        fs_row = ctk.CTkFrame(page, fg_color=C_BG_CARD, corner_radius=8, border_width=1, border_color=C_BORDER)
        fs_row.pack(fill="x", pady=5)
        ctk.CTkLabel(fs_row, text="Modo de Pantalla:", font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                     text_color=C_TEXT_WHITE).pack(side="left", padx=14, pady=10)
        fs_menu = ctk.CTkOptionMenu(fs_row, values=["Ventana", "Pantalla Completa"],
                                    fg_color=C_BG_INPUT, button_color=C_GOLD, button_hover_color=C_GOLD_HOVER, width=200,
                                    command=lambda v: self.game_fullscreen.set(0 if v == "Ventana" else 1))
        fs_menu.set("Pantalla Completa" if self.game_fullscreen.get() else "Ventana")
        fs_menu.pack(side="right", padx=14)

        add_opt("Relación de Aspecto:", self.aspect_ratio, ["16:9", "21:9", "4:3"])
        add_opt("Resolución Interna:", self.resolution, ["4k", "1080p", "native"])
        add_opt("Supersampling (SSAA):", self.supersample, ["1.0", "2.0"])
        add_opt("Fluidez / FPS:", self.fps_mode, [
            "60 FPS Nativo",
            "120 FPS (Interpolación)",
            "144 FPS (Interpolación)",
            "Frame Gen (Experimental)",
        ])
        add_opt("VSync:", self.vsync_enabled, ["off", "on", "adaptive"])
        add_sw("Corrección Geométrica PGXP:", self.pgxp_enabled)

    def _mark_custom(self):
        self.active_look.set("custom")
        for k, card in self.look_cards.items():
            card.configure(border_color=C_GOLD if k == "custom" else C_BORDER)

    def build_shaders_page(self, page):
        s_row = ctk.CTkFrame(page, fg_color=C_BG_CARD, corner_radius=8, border_width=1, border_color=C_BORDER)
        s_row.pack(fill="x", pady=6)
        ctk.CTkLabel(s_row, text="Shader de Post-Procesado:", font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                     text_color=C_TEXT_WHITE).pack(side="left", padx=14, pady=12)
        ctk.CTkOptionMenu(s_row, values=["shaders/hd2d.pfx", "shaders/xbrz_hd.pfx", "shaders/hd_smooth_sharp.pfx", "shaders/crt_scanlines.pfx", "none"],
                          variable=self.post_shader, fg_color=C_BG_INPUT, button_color=C_GOLD,
                          button_hover_color=C_GOLD_HOVER, width=220,
                          command=lambda *_: self._mark_custom()).pack(side="right", padx=14)

        f_row = ctk.CTkFrame(page, fg_color=C_BG_CARD, corner_radius=8, border_width=1, border_color=C_BORDER)
        f_row.pack(fill="x", pady=6)
        ctk.CTkLabel(f_row, text="Filtrado de Texturas:", font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                     text_color=C_TEXT_WHITE).pack(side="left", padx=14, pady=12)
        ctk.CTkOptionMenu(f_row, values=["xbr", "bilinear", "nearest"], variable=self.text_upscale,
                          fg_color=C_BG_INPUT, button_color=C_GOLD, button_hover_color=C_GOLD_HOVER, width=220,
                          command=lambda *_: self._mark_custom()).pack(side="right", padx=14)

        t_row = ctk.CTkFrame(page, fg_color=C_BG_CARD, corner_radius=8, border_width=1, border_color=C_BORDER)
        t_row.pack(fill="x", pady=6)
        ctk.CTkLabel(t_row, text="Reemplazo de Texturas HD (mods/texture-packs):", font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                     text_color=C_TEXT_WHITE).pack(side="left", padx=14, pady=12)
        ctk.CTkSwitch(t_row, text="", variable=self.hd_textures_enabled, progress_color=C_GOLD).pack(side="right", padx=14)

        btn_row = ctk.CTkFrame(page, fg_color="transparent")
        btn_row.pack(fill="x", pady=12)
        ctk.CTkButton(btn_row, text="Abrir carpeta de Texturas HD", height=38, corner_radius=6,
                      fg_color=C_BG_CARD, hover_color=C_CARD_HOVER, border_width=1, border_color=C_BORDER,
                      font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                      command=self.open_texpack_dir).pack(side="left")

    def build_controls_page(self, page):
        r1 = ctk.CTkFrame(page, fg_color=C_BG_CARD, corner_radius=8, border_width=1, border_color=C_BORDER)
        r1.pack(fill="x", pady=6)
        ctk.CTkLabel(r1, text="Modo de Mando PS1:", font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                     text_color=C_TEXT_WHITE).pack(side="left", padx=14, pady=12)
        ctk.CTkOptionMenu(r1, values=["digital", "analog"], variable=self.analog_mode,
                          fg_color=C_BG_INPUT, button_color=C_GOLD, button_hover_color=C_GOLD_HOVER, width=180).pack(side="right", padx=14)

        r2 = ctk.CTkFrame(page, fg_color=C_BG_CARD, corner_radius=8, border_width=1, border_color=C_BORDER)
        r2.pack(fill="x", pady=6)
        ctk.CTkLabel(r2, text="Audio SPU HQ (48 kHz + Float-Shadow):", font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                     text_color=C_TEXT_WHITE).pack(side="left", padx=14, pady=12)
        ctk.CTkSwitch(r2, text="", variable=self.spu_hq_enabled, progress_color=C_GOLD).pack(side="right", padx=14)

        info = ctk.CTkFrame(page, fg_color=C_BG_CARD, corner_radius=8, border_width=1, border_color=C_BORDER)
        info.pack(fill="x", pady=10)
        ctk.CTkLabel(info, text="Controles y Atajos Rápidos (Teclado / Mandos Xbox, PS, 8BitDo)",
                     font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"), text_color=C_GOLD).pack(anchor="w", padx=14, pady=(12, 6))
        txt = (
            "• Flechas / Stick Izq.: Moverse · Z: Cuadrado (Atacar) · X: Cruz (Saltar)\n"
            "• S: Círculo (Interactuar)      · A: Triángulo         · Enter: Start / Inventario\n"
            "• F7: Menú de Guardado Rápido (Quick Save / Load)      · F8: Rebobinar\n"
            "• ESC (en juego): Menú (Reanudar / Pantalla completa / Salir)"
        )
        ctk.CTkLabel(info, text=txt, font=ctk.CTkFont(family="Consolas", size=11),
                     text_color=C_TEXT_WHITE, justify="left").pack(anchor="w", padx=14, pady=(0, 14))

    def update_disc_status(self):
        chd = (DISC_DIR / "Alundra.chd").exists()
        cue = (DISC_DIR / "Alundra.cue").exists()
        has_any = chd or cue
        if not has_any and DISC_DIR.exists():
            for ext in ("*.chd", "*.cue", "*.bin", "*.iso", "*.pbp"):
                if list(DISC_DIR.glob(ext)):
                    has_any = True
                    break
        if has_any:
            mode_txt = "Nativo x64" if self.exec_mode.get() == "native" else "Multi-Región / ROM Hack"
            self.disc_status_lbl.configure(
                text=f"Disco listo ({self.detected_serial} · {mode_txt})",
                text_color=C_GREEN
            )
        else:
            self.disc_status_lbl.configure(
                text="Falta tu copia de Alundra: mete tu .BIN/.CUE, .CHD o .PBP en disc/ o pulsa 'Preparar disco...'",
                text_color=C_RED
            )

    def run_setup_disc(self):
        DISC_DIR.mkdir(parents=True, exist_ok=True)
        has_disc = any(DISC_DIR.glob(ext) for ext in ("*.chd", "*.cue", "*.bin", "*.iso", "*.img", "*.pbp"))
        args = []
        if not has_disc:
            picked = filedialog.askopenfilename(
                title="Selecciona tu imagen de disco de Alundra",
                filetypes=[("Imágenes PS1", "*.cue *.chd *.bin *.iso *.img *.pbp"), ("Todos", "*.*")]
            )
            if not picked:
                return
            args.append(picked)
        try:
            if SETUP_EXE.exists():
                subprocess.run([str(SETUP_EXE), *args, "--no-pause"], cwd=str(BASE_DIR), check=False)
            elif SETUP_SCRIPT.exists():
                subprocess.run([sys.executable, str(SETUP_SCRIPT), *args, "--no-pause"], cwd=str(BASE_DIR), check=False)
            self.load_existing_toml()
            self.select_exec_mode(self.exec_mode.get())
            self.update_disc_status()
            self.subtitle_lbl.configure(text=f"Listo · {self.detected_serial} · Pulsa Jugar o Enter")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo preparar el disco:\n{e}")

    def open_texpack_dir(self):
        tp = GAME_WORK_DIR / "mods" / "texture-packs" / self.detected_serial / "replacements"
        tp.mkdir(parents=True, exist_ok=True)
        os.startfile(str(tp))

    def open_saves_dir(self):
        SAVES_DIR.mkdir(parents=True, exist_ok=True)
        os.startfile(str(SAVES_DIR))

    def save_settings(self):
        fs_mode = self.game_fullscreen.get()
        shader_val = "" if self.post_shader.get() in ("none", "Sin shader", "") else self.post_shader.get()
        fps_sel = self.fps_mode.get()
        interp = "true" if "Interpolación" in fps_sel else "false"
        interp_fps = "144" if "144" in fps_sel else ("120" if "120" in fps_sel else "0")
        frame_gen = "true" if "Frame Gen" in fps_sel else "false"

        targets = [GAME_WORK_DIR]
        if (BASE_DIR / "build-v11").exists() and (BASE_DIR / "build-v11") not in targets:
            targets.append(BASE_DIR / "build-v11")

        for target_dir in targets:
            toml_path = target_dir / "game.toml"
            if toml_path.exists():
                try:
                    lines = toml_path.read_text(encoding="utf-8").splitlines(keepends=True)
                    new_lines = []
                    cur_section = ""
                    for line in lines:
                        sl = line.strip()
                        if sl.startswith("[") and sl.endswith("]"):
                            cur_section = sl[1:-1].strip()
                        if cur_section == "video" and sl.startswith("fullscreen ="):
                            new_lines.append(f'fullscreen = {fs_mode}\n')
                        elif cur_section == "video" and sl.startswith("aspect_ratio ="):
                            new_lines.append(f'aspect_ratio = "{self.aspect_ratio.get()}"\n')
                        elif cur_section == "video" and sl.startswith("internal_resolution ="):
                            new_lines.append(f'internal_resolution = "{self.resolution.get()}"\n')
                        elif cur_section == "video" and sl.startswith("supersample ="):
                            new_lines.append(f'supersample = {self.supersample.get()}\n')
                        elif cur_section == "video" and sl.startswith("geometry_correction ="):
                            new_lines.append(f'geometry_correction = {"true" if self.pgxp_enabled.get() else "false"}\n')
                        elif cur_section == "video" and sl.startswith("post_shader ="):
                            new_lines.append(f'post_shader = "{shader_val}"\n')
                        elif cur_section == "video" and sl.startswith("texture_filtering ="):
                            new_lines.append(f'texture_filtering = "{self.text_upscale.get()}"\n')
                        elif cur_section == "video" and sl.startswith("vsync ="):
                            new_lines.append(f'vsync = "{self.vsync_enabled.get()}"\n')
                        elif cur_section == "video" and sl.startswith("frame_interpolation ="):
                            new_lines.append(f'frame_interpolation = {interp}\n')
                        elif cur_section == "video" and sl.startswith("frame_interpolation_fps ="):
                            new_lines.append(f'frame_interpolation_fps = {interp_fps}\n')
                        elif cur_section == "video" and sl.startswith("frame_generation ="):
                            new_lines.append(f'frame_generation = {frame_gen}\n')
                        elif cur_section == "audio" and sl.startswith("spu_hq ="):
                            new_lines.append(f'spu_hq = {"true" if self.spu_hq_enabled.get() else "false"}\n')
                        elif cur_section == "controller" and sl.startswith("default_mode ="):
                            new_lines.append(f'default_mode = "{self.analog_mode.get()}"\n')
                        else:
                            new_lines.append(line)
                    toml_path.write_text("".join(new_lines), encoding="utf-8")
                except Exception:
                    pass

            try:
                settings_path = target_dir / "settings.toml"
                settings_content = f"""[video]
fullscreen = {fs_mode}
aspect_ratio = "{self.aspect_ratio.get()}"
internal_resolution = "{self.resolution.get()}"
supersample = {self.supersample.get()}
geometry_correction = {"true" if self.pgxp_enabled.get() else "false"}
post_shader = "{shader_val}"
texture_filtering = "{self.text_upscale.get()}"
vsync = "{self.vsync_enabled.get()}"
frame_interpolation = {interp}
frame_interpolation_fps = {interp_fps}
frame_generation = {frame_gen}

[audio]
spu_hq = {"true" if self.spu_hq_enabled.get() else "false"}

[controller]
p1_mode = "{self.analog_mode.get()}"
default_mode = "{self.analog_mode.get()}"
deadzone = 3276
"""
                settings_path.write_text(settings_content, encoding="utf-8")
            except Exception:
                pass

        save_mod_state(targets, self.hd_textures_enabled.get(), shader_val, self.text_upscale.get())

    def launch_game(self):
        DISC_DIR.mkdir(parents=True, exist_ok=True)
        has_disc = any(DISC_DIR.glob(ext) for ext in ("*.chd", "*.cue", "*.bin", "*.iso", "*.img", "*.pbp"))
        if not has_disc:
            messagebox.showwarning(
                "Disco de Alundra no encontrado",
                "Coloca tu imagen de Alundra (.BIN/.CUE, .CHD, .ISO o .PBP) en la carpeta 'disc/' "
                "o pulsa 'Preparar disco...' para seleccionarla."
            )
            return

        if not GAME_EXE.exists():
            messagebox.showerror("Error", f"No se encontró el ejecutable:\n{GAME_EXE}")
            return

        self.save_settings()
        cmd = [str(GAME_EXE), "--no-launcher"]
        if self.game_fullscreen.get() != 0:
            cmd.append("--fullscreen")

        env = os.environ.copy()
        env["PSX_HLE_SCHEDULER"] = "1"
        if self.exec_mode.get() == "multiregion":
            env["PSX_FORCE_INTERP"] = "1"
        else:
            env.pop("PSX_FORCE_INTERP", None)

        if self.aspect_ratio.get() != "4:3":
            env["PSX_WS_FORCE_2D"] = "1"

        shader_val = "" if self.post_shader.get() in ("none", "Sin shader", "") else self.post_shader.get()
        if shader_val:
            shader_abs = (GAME_WORK_DIR / shader_val).resolve()
            if shader_abs.exists():
                env["PSX_POST_SHADER"] = str(shader_abs).replace("\\", "/")
        else:
            env["PSX_POST_SHADER"] = ""

        try:
            subprocess.Popen(cmd, cwd=str(GAME_WORK_DIR), env=env)
            self.destroy()
        except Exception as e:
            messagebox.showerror("Error al iniciar", f"No se pudo iniciar el juego:\n{e}")


if __name__ == "__main__":
    app = AlundraModernLauncher()
    app.mainloop()

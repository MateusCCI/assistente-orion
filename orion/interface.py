"""A vitrine do Orion: interface JARVIS moderna e cinematográfica.

Front-end puro (Tkinter) — o Assistente roda em threads e comunica
por fila de eventos (Observer). Regra de ouro: só a thread da UI
mexe em widgets. A UI nunca congela.

Design: dark theme cinematográfico, arc reactor animado,
visualizador de áudio em tempo real, glassmorphism sutil,
tipografia monoespaçada técnica, paleta ciano/âmbar.
"""
import math
import queue
import threading
import time
import tkinter as tk
from tkinter import font as tkfont

import cv2
import psutil
from PIL import Image, ImageTk

from .assistente import Assistente, ObservadorDoOrion
from .boca import criar_boca, listar_vozes_disponiveis
from .config import NOME_DO_DONO

# ═══════════════════════════════════════════════════════════════
# DESIGN TOKENS — Paleta JARVIS (OKLCH-inspired, dark mode)
# ═══════════════════════════════════════════════════════════════

# Base surfaces
BG_DEEP       = "#030712"   # near-black canvas
BG_CARD       = "#0b1324"   # elevated cards
BG_GLASS      = "#0f1b2e"   # glassmorphism base
BG_INPUT      = "#0e1a2d"   # input fields

# Borders & dividers
BORDER_DIM    = "#1a2a44"   # subtle borders
BORDER_GLOW   = "#1e3a5f"   # glow borders

# Text hierarchy
TEXT_PRIMARY  = "#e8f1fb"   # main text
TEXT_SECOND   = "#8ba4c8"   # secondary / labels
TEXT_MUTED    = "#5a7a9e"   # muted / disabled
TEXT_DIM      = "#3d5a7f"   # very subtle

# Accent system (cyan → blue → amber)
ACCENT_CYAN   = "#00d4ff"   # primary brand
ACCENT_BLUE   = "#3b82f6"   # secondary brand
ACCENT_AMBER  = "#fbbf24"   # speaking / active
ACCENT_EMERALD= "#10b981"   # success / online
ACCENT_RED    = "#ef4444"   # error / locked
ACCENT_VIOLET = "#a855f7"   # thinking / AI

# Semantic aliases
COR_FUNDO     = BG_DEEP
COR_CARD      = BG_CARD
COR_VIDRO     = BG_GLASS
COR_INPUT     = BG_INPUT
COR_BORDA     = BORDER_DIM
COR_BORDA_BRILHO = BORDER_GLOW
COR_TEXTO     = TEXT_PRIMARY
COR_TEXTO_SEC = TEXT_SECOND
COR_TEXTO_MUDO = TEXT_MUTED
COR_ACENTO    = ACCENT_CYAN
COR_FALA      = ACCENT_AMBER
COR_PENSANDO  = ACCENT_VIOLET
COR_OK        = ACCENT_EMERALD
COR_BLOQUEIO  = ACCENT_RED
COR_APAGADO   = TEXT_DIM

# VOZES será preenchido dinamicamente em __init__ com listar_vozes_disponiveis()
VOZES = []

# ═══════════════════════════════════════════════════════════════
# UTILITÁRIOS DE DESENHO
# ═══════════════════════════════════════════════════════════════

def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))

def _rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{r:02x}{g:02x}{b:02x}"

def _lerp_color(c1: str, c2: str, t: float) -> str:
    r1, g1, b1 = _hex_to_rgb(c1)
    r2, g2, b2 = _hex_to_rgb(c2)
    r = int(r1 + (r2 - r1) * t)
    g = int(g1 + (g2 - g1) * t)
    b = int(b1 + (b2 - b1) * t)
    return _rgb_to_hex(r, g, b)

def _draw_glow_arc(canvas: tk.Canvas, cx: int, cy: int, radius: int,
                   start: float, extent: float, color: str,
                   width: int = 2, glow_width: int = 8, glow_alpha: float = 0.3):
    """Desenha arco com glow externo (simulado via múltiplos arcos)."""
    # glow layers
    for i in range(glow_width, 0, -1):
        alpha = glow_alpha * (i / glow_width) * 0.5
        glow_color = _lerp_color(BG_DEEP, color, alpha)
        canvas.create_arc(
            cx - radius - i, cy - radius - i,
            cx + radius + i, cy + radius + i,
            start=start, extent=extent,
            style="arc", outline=glow_color, width=1
        )
    # arco principal
    canvas.create_arc(
        cx - radius, cy - radius, cx + radius, cy + radius,
        start=start, extent=extent, style="arc", outline=color, width=width
    )

def _draw_glow_circle(canvas: tk.Canvas, cx: int, cy: int, radius: int,
                       fill: str, glow_color: str | None = None,
                       glow_radius: int = 0):
    """Círculo com glow opcional."""
    if glow_color and glow_radius > 0:
        for i in range(glow_radius, 0, -1):
            alpha = 0.15 * (i / glow_radius)
            gcolor = _lerp_color(BG_DEEP, glow_color, alpha)
            canvas.create_oval(
                cx - radius - i, cy - radius - i,
                cx + radius + i, cy + radius + i,
                fill="", outline=gcolor, width=1
            )
    canvas.create_oval(
        cx - radius, cy - radius, cx + radius, cy + radius,
        fill=fill, outline=""
    )

# ═══════════════════════════════════════════════════════════════
# INTERFACE PRINCIPAL
# ═══════════════════════════════════════════════════════════════

class InterfaceOrion(ObservadorDoOrion):
    """Janela JARVIS: reator arc, visualizador de áudio, câmera, logs."""

    def __init__(self, orion: Assistente):
        self.__orion = orion
        self.__fila: queue.Queue = queue.Queue()
        self.__estado = "dormindo"          # dormindo | pensando | falando | ouvindo
        self.__angulo = 0.0
        self.__angulo_ondas = 0.0
        self.__voz_atual = 0
        self.__foto_camera = None
        self.__nivel_mic = 0.0
        self.__nivel_mic_suave = 0.0
        self.__mic_pico = 0.0
        self.__historico_niveis = [0.0] * 64
        self.__particulas = []
        self.__tempo_particula = 0
        self.__verificando_presenca = False
        self.__quem_na_frente = None

        # Janela raiz
        self.__raiz = tk.Tk()
        self.__raiz.title(f"ORION — {NOME_DO_DONO}")
        self.__raiz.configure(bg=BG_DEEP)
        self.__raiz.geometry("1280x720")
        self.__raiz.minsize(1024, 640)
        self.__raiz.protocol("WM_DELETE_WINDOW", self.fechar)

        # Configurar grid raiz
        self.__raiz.columnconfigure(0, weight=0, minsize=420)  # painel esquerdo (reator)
        self.__raiz.columnconfigure(1, weight=1)                # painel direito (conteúdo)
        self.__raiz.rowconfigure(0, weight=1)

        # Fontes
        self.__font_display = tkfont.Font(family="JetBrains Mono", size=28, weight="bold")
        self.__font_title   = tkfont.Font(family="JetBrains Mono", size=14, weight="bold")
        self.__font_body    = tkfont.Font(family="JetBrains Mono", size=11)
        self.__font_small   = tkfont.Font(family="JetBrains Mono", size=9)
        self.__font_mono    = tkfont.Font(family="JetBrains Mono", size=10)
        self.__font_status  = tkfont.Font(family="JetBrains Mono", size=8)

        # Carregar vozes disponíveis dinamicamente
        global VOZES
        vozes_dict = listar_vozes_disponiveis()
        VOZES = []
        for categoria, vozes in vozes_dict.items():
            if isinstance(vozes, dict):
                for key, desc in vozes.items():
                    VOZES.append((desc, key))
            else:
                VOZES.append((vozes, categoria))
        
        # Montar UI
        self.__montar_layout()
        orion.adicionar_observador(self)

        # Timers
        self.__raiz.after(16, self.__loop_animacao)      # ~60fps
        self.__raiz.after(1000, self.__atualizar_sistema)
        self.__raiz.after(2000, self.__verificar_presenca)
        self.__raiz.after(50, self.__consumir_fila)

    # ══════════════════════════════════════════════════════════════
    # LAYOUT
    # ══════════════════════════════════════════════════════════════

    def __montar_layout(self) -> None:
        # ══ PAINEL ESQUERDO — REATOR ARC ══
        self.__painel_esq = tk.Frame(self.__raiz, bg=BG_DEEP, width=420)
        self.__painel_esq.grid(row=0, column=0, sticky="ns", padx=0, pady=0)
        self.__painel_esq.grid_propagate(False)
        self.__painel_esq.columnconfigure(0, weight=1)
        self.__painel_esq.rowconfigure(0, weight=1)

        # Canvas do reator (ocupa todo painel esquerdo)
        self.__canvas_reator = tk.Canvas(
            self.__painel_esq, width=420, height=720,
            bg=BG_DEEP, highlightthickness=0, bd=0
        )
        self.__canvas_reator.grid(row=0, column=0, sticky="nsew")

        # Overlay de status no topo do reator
        self.__overlay_status = tk.Frame(self.__painel_esq, bg="", height=96)
        self.__overlay_status.place(x=0, y=0, relwidth=1, height=96)
        self.__overlay_status.columnconfigure(0, weight=1)
        self.__overlay_status.columnconfigure(1, weight=0)

        self.__label_nome = tk.Label(
            self.__overlay_status, text="ORION", font=self.__font_display,
            fg=ACCENT_CYAN, bg=BG_DEEP
        )
        self.__label_nome.grid(row=0, column=0, padx=24, pady=(14, 0), sticky="w")

        self.__label_estado = tk.Label(
            self.__overlay_status, text="STANDBY", font=self.__font_status,
            fg=TEXT_MUTED, bg=BG_DEEP
        )
        self.__label_estado.grid(row=0, column=1, padx=24, pady=(20, 0), sticky="e")

        # Relógio do HUD: dá a leitura de "sistema operando" na hora.
        self.__label_relogio = tk.Label(
            self.__overlay_status, text="--:--:--", font=self.__font_small,
            fg=TEXT_SECOND, bg=BG_DEEP
        )
        self.__label_relogio.grid(row=1, column=0, padx=24, pady=(0, 8), sticky="w")

        self.__label_data = tk.Label(
            self.__overlay_status, text="", font=self.__font_status,
            fg=TEXT_DIM, bg=BG_DEEP
        )
        self.__label_data.grid(row=1, column=1, padx=24, pady=(0, 8), sticky="e")

        # Indicador de microfone no rodapé do reator
        self.__overlay_mic = tk.Frame(self.__painel_esq, bg="", height=80)
        self.__overlay_mic.place(x=0, rely=1.0, anchor="sw", relwidth=1, y=0, height=80)
        self.__overlay_mic.columnconfigure(0, weight=1)

        self.__mic_container = tk.Frame(self.__overlay_mic, bg="")
        self.__mic_container.grid(row=0, column=0, pady=(0, 16))

        self.__mic_icon = tk.Label(
            self.__mic_container, text="●", font=("JetBrains Mono", 14),
            fg=ACCENT_AMBER, bg=BG_DEEP
        )
        self.__mic_icon.grid(row=0, column=0, padx=(0, 8))

        self.__mic_label = tk.Label(
            self.__mic_container, text="LISTENING", font=self.__font_status,
            fg=TEXT_SECOND, bg=BG_DEEP
        )
        self.__mic_label.grid(row=0, column=1)

        self.__mic_visual = tk.Canvas(
            self.__overlay_mic, width=200, height=4,
            bg=BG_DEEP, highlightthickness=0, bd=0
        )
        self.__mic_visual.grid(row=1, column=0, pady=(8, 0))

        # ══ PAINEL DIREITO — CONTEÚDO ══
        self.__painel_dir = tk.Frame(self.__raiz, bg=BG_DEEP)
        self.__painel_dir.grid(row=0, column=1, sticky="nsew", padx=0, pady=0)
        self.__painel_dir.columnconfigure(0, weight=1)
        self.__painel_dir.rowconfigure(2, weight=1)  # conversa expande

        # ── Barra superior: identidade + sistema ──
        self.__barra_topo = tk.Frame(self.__painel_dir, bg=BG_CARD, height=72)
        self.__barra_topo.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 8))
        self.__barra_topo.grid_propagate(False)
        self.__barra_topo.columnconfigure(1, weight=1)

        # Avatar / status do dono
        self.__avatar_frame = tk.Frame(self.__barra_topo, bg="", width=56, height=56)
        self.__avatar_frame.grid(row=0, column=0, rowspan=2, padx=(16, 12), pady=8)
        self.__avatar_frame.grid_propagate(False)
        self.__avatar_canvas = tk.Canvas(self.__avatar_frame, width=56, height=56,
                                          bg=BG_DEEP, highlightthickness=0)
        self.__avatar_canvas.pack(fill="both", expand=True)
        self.__desenhar_avatar(NOME_DO_DONO, ACCENT_CYAN)

        self.__label_usuario = tk.Label(
            self.__barra_topo, text=NOME_DO_DONO, font=self.__font_title,
            fg=TEXT_PRIMARY, bg=BG_CARD, anchor="w"
        )
        self.__label_usuario.grid(row=0, column=1, sticky="ew", pady=(10, 0))

        self.__label_presenca = tk.Label(
            self.__barra_topo, text="Nenhuma face detectada", font=self.__font_small,
            fg=TEXT_MUTED, bg=BG_CARD, anchor="w"
        )
        self.__label_presenca.grid(row=1, column=1, sticky="ew", pady=(0, 10))

        # Indicadores de sistema (CPU/MEM) à direita
        self.__sistema_frame = tk.Frame(self.__barra_topo, bg="")
        self.__sistema_frame.grid(row=0, column=2, rowspan=2, padx=16, pady=8, sticky="e")
        self.__sistema_frame.columnconfigure(0, weight=1)
        self.__sistema_frame.columnconfigure(1, weight=1)

        self.__cpu_bar = self.__criar_barra_mini(self.__sistema_frame, "CPU", 0, ACCENT_CYAN)
        self.__mem_bar = self.__criar_barra_mini(self.__sistema_frame, "MEM", 1, ACCENT_BLUE)

        # ── Barra de controles ──
        self.__barra_controles = tk.Frame(self.__painel_dir, bg=BG_CARD, height=56)
        self.__barra_controles.grid(row=1, column=0, sticky="ew", padx=16, pady=4)
        self.__barra_controles.grid_propagate(False)
        for i in range(6):
            self.__barra_controles.columnconfigure(i, weight=1)

        self.__btn_mic = self.__criar_botao_controle(
            self.__barra_controles, 0, "MIC", "ON", ACCENT_AMBER, self.__alternar_microfone
        )
        self.__btn_cam = self.__criar_botao_controle(
            self.__barra_controles, 1, "CAM", "ON", ACCENT_CYAN, self.__alternar_camera
        )
        # Seletor de voz em dropdown
        self.__voz_var = tk.StringVar(value=(VOZES[0][0] if VOZES else "Silenciosa"))
        self.__voz_mapa = {rotulo: tipo for rotulo, tipo in VOZES}
        frame_voz = tk.Frame(self.__barra_controles, bg="")
        frame_voz.grid(row=0, column=2, padx=4, pady=8, sticky="nsew")
        tk.Label(frame_voz, text="VOICE", font=self.__font_small,
                 fg=ACCENT_BLUE, bg=BG_INPUT).pack(fill="x")
        self.__opt_voz = tk.OptionMenu(
            frame_voz, self.__voz_var, *self.__voz_mapa.keys(),
            command=self.__trocar_voz_dropdown
        )
        self.__opt_voz.config(bg=BG_INPUT, fg=ACCENT_BLUE, font=self.__font_small,
                              activebackground=BG_GLASS, activeforeground=ACCENT_BLUE,
                              bd=0, highlightthickness=0)
        self.__opt_voz.pack(fill="both", expand=True, padx=2, pady=2)
        self.__btn_lock = self.__criar_botao_controle(
            self.__barra_controles, 3, "LOCK", "OPEN", ACCENT_EMERALD, self.__alternar_trava
        )
        self.__btn_limpar = self.__criar_botao_controle(
            self.__barra_controles, 4, "CLEAR", "", ACCENT_RED, self.__limpar_conversa
        )
        self.__btn_stop = self.__criar_botao_controle(
            self.__barra_controles, 5, "STOP", "", ACCENT_RED, self.__parar_fala
        )

        # Estado de trava (interno)
        self.__travado = False

        # ── Área de conversa ──
        self.__frame_conversa = tk.Frame(self.__painel_dir, bg=BG_CARD)
        self.__frame_conversa.grid(row=2, column=0, sticky="nsew", padx=16, pady=(4, 16))
        self.__frame_conversa.columnconfigure(0, weight=1)
        self.__frame_conversa.rowconfigure(0, weight=1)

        # Scrollbar customizada
        self.__scrollbar = tk.Scrollbar(self.__frame_conversa, bg=BG_CARD,
                                         troughcolor=BG_DEEP, width=8,
                                         activebackground=ACCENT_CYAN)
        self.__scrollbar.grid(row=0, column=1, sticky="ns")

        self.__conversa = tk.Text(
            self.__frame_conversa, font=self.__font_mono,
            bg=BG_DEEP, fg=TEXT_PRIMARY, wrap="word",
            state="disabled", bd=0, highlightthickness=0,
            padx=16, pady=16, spacing1=4, spacing3=4,
            yscrollcommand=self.__scrollbar.set,
            selectbackground=ACCENT_CYAN, selectforeground=BG_DEEP,
            insertbackground=ACCENT_CYAN
        )
        self.__conversa.grid(row=0, column=0, sticky="nsew")
        self.__scrollbar.config(command=self.__conversa.yview)

        # Tags de cor
        for tag, cor in (
            ("orion", ACCENT_CYAN), ("usuario", TEXT_PRIMARY),
            ("sistema", TEXT_MUTED), ("bloqueio", ACCENT_RED),
            ("sucesso", ACCENT_EMERALD), ("aviso", ACCENT_AMBER),
            ("timestamp", TEXT_DIM), ("comando", ACCENT_VIOLET),
        ):
            self.__conversa.tag_configure(tag, foreground=cor)
        self.__conversa.tag_configure("bold", font=("JetBrains Mono", 10, "bold"))

        # ── Entrada de texto ──
        self.__frame_entrada = tk.Frame(self.__painel_dir, bg=BG_CARD, height=72)
        self.__frame_entrada.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 16))
        self.__frame_entrada.grid_propagate(False)
        self.__frame_entrada.columnconfigure(0, weight=1)

        self.__entrada = tk.Entry(
            self.__frame_entrada, font=self.__font_body,
            bg=BG_INPUT, fg=TEXT_PRIMARY, bd=0,
            highlightthickness=1, highlightcolor=ACCENT_CYAN,
            highlightbackground=BORDER_DIM,
            insertbackground=ACCENT_CYAN, insertwidth=2
        )
        self.__entrada.grid(row=0, column=0, sticky="ew", padx=(16, 8), pady=16, ipady=10)
        self.__entrada.bind("<Return>", lambda _: self.__enviar())
        self.__entrada.bind("<FocusIn>", lambda _: self.__frame_entrada.configure(highlightbackground=ACCENT_CYAN))
        self.__entrada.bind("<FocusOut>", lambda _: self.__frame_entrada.configure(highlightbackground=BORDER_DIM))

        self.__btn_enviar = tk.Button(
            self.__frame_entrada, text="SEND", font=self.__font_small,
            bg=ACCENT_CYAN, fg=BG_DEEP, activebackground=ACCENT_BLUE,
            activeforeground=BG_DEEP, bd=0, padx=24, pady=8,
            cursor="hand2", command=self.__enviar
        )
        self.__btn_enviar.grid(row=0, column=1, padx=(0, 16), pady=16, sticky="e")

        # Mensagem inicial
        self.__escrever_sistema(f"ORION ONLINE — {NOME_DO_DONO}")
        self.__escrever_sistema("Sistemas operacionais. Microfone ativo. Aguardando comando.")

    def __desenhar_avatar(self, nome: str | None, cor: str) -> None:
        """Avatar circular com a inicial de quem está na frente."""
        c = self.__avatar_canvas
        c.delete("all")
        inicial = (nome or "?")[:1].upper() or "?"
        c.create_oval(4, 4, 52, 52, outline=cor, width=2)
        c.create_text(28, 28, text=inicial,
                      font=("JetBrains Mono", 18, "bold"), fill=cor)

    def __criar_barra_mini(self, pai: tk.Widget, rotulo: str, linha: int, cor: str) -> dict:
        frame = tk.Frame(pai, bg=BG_CARD)
        frame.grid(row=linha, column=0, columnspan=2, sticky="ew", padx=8, pady=3)

        tk.Label(frame, text=rotulo, font=self.__font_status,
                 fg=TEXT_MUTED, bg=BG_CARD, width=4, anchor="w").pack(side="left")

        largura = 104
        canvas = tk.Canvas(frame, width=largura, height=8, bg=BG_DEEP,
                           highlightthickness=0, bd=0)
        canvas.pack(side="left", padx=(6, 8))
        # Trilho fixo: sem ele a barra "flutua" e o olho não mede o quanto falta.
        canvas.create_rectangle(0, 1, largura, 7, fill=BG_INPUT, outline="")

        lbl = tk.Label(frame, text="0%", font=self.__font_small,
                       fg=TEXT_PRIMARY, bg=BG_CARD, width=5, anchor="e")
        lbl.pack(side="left")

        return {"canvas": canvas, "label": lbl, "cor": cor, "largura": largura}

    def __criar_botao_controle(self, pai: tk.Widget, col: int, label: str,
                                valor: str, cor: str, cmd) -> dict:
        frame = tk.Frame(pai, bg="")
        frame.grid(row=0, column=col, padx=4, pady=8, sticky="nsew")

        btn = tk.Button(
            frame, text=f"{label}\n{valor}", font=self.__font_small,
            bg=BG_INPUT, fg=cor, activebackground=BG_GLASS,
            activeforeground=cor, bd=0, cursor="hand2",
            command=cmd, justify="center"
        )
        btn.pack(fill="both", expand=True, padx=2, pady=2)

        # Hover effects
        btn.bind("<Enter>", lambda e, b=btn, c=cor: b.configure(bg=_lerp_color(BG_INPUT, c, 0.15)))
        btn.bind("<Leave>", lambda e, b=btn: b.configure(bg=BG_INPUT))

        return {"frame": frame, "btn": btn, "label": label, "valor": valor, "cor": cor}

    # ══════════════════════════════════════════════════════════════
    # LOOP DE ANIMAÇÃO (60fps) — REATOR ARC
    # ══════════════════════════════════════════════════════════════

    def __loop_animacao(self) -> None:
        c = self.__canvas_reator
        c.delete("all")
        w, h = 420, 720
        cx, cy = w // 2, h // 2 - 40

        # Ler nível do microfone (suavizado)
        try:
            raw = float(self.__orion.nivel_microfone)
        except Exception:
            raw = 0.0
        self.__nivel_mic = raw
        self.__nivel_mic_suave += (raw - self.__nivel_mic_suave) * 0.15
        self.__historico_niveis.pop(0)
        self.__historico_niveis.append(self.__nivel_mic_suave)

        # Estado visual baseado no nível + estado interno
        falando = self.__nivel_mic_suave > 0.04
        if falando:
            cor_estado = ACCENT_AMBER
            estado_txt = "SPEAKING"
            vel_rotacao = 4.5
        elif self.__estado == "pensando":
            cor_estado = ACCENT_VIOLET
            estado_txt = "PROCESSING"
            vel_rotacao = 3.0
        elif self.__estado == "falando":
            cor_estado = ACCENT_CYAN
            estado_txt = "RESPONDING"
            vel_rotacao = 2.0
        else:
            cor_estado = ACCENT_CYAN if self.__travado == False else ACCENT_RED
            estado_txt = "LOCKED" if self.__travado else "STANDBY"
            vel_rotacao = 0.8

        self.__angulo = (self.__angulo + vel_rotacao) % 360
        self.__angulo_ondas = (self.__angulo_ondas + 2.5) % 360

        # Atualizar label de estado
        self.__label_estado.config(text=estado_txt, fg=cor_estado)
        self.__mic_label.config(text="LISTENING" if not self.__travado else "MUTED",
                                 fg=ACCENT_AMBER if not self.__travado else ACCENT_RED)
        self.__mic_icon.config(fg=ACCENT_AMBER if not self.__travado else ACCENT_RED)

        # ══ DESENHAR REATOR ARC ══
        # Anéis concêntricos base
        for i, raio in enumerate([48, 72, 96, 120, 144, 168]):
            alpha = 0.08 + i * 0.04
            ring_color = _lerp_color(BG_DEEP, ACCENT_CYAN, alpha)
            c.create_oval(cx - raio, cy - raio, cx + raio, cy + raio,
                          outline=ring_color, width=1)

        # Arcos rotativos (3 camadas)
        _draw_glow_arc(c, cx, cy, 168, self.__angulo + 0,   70, cor_estado, 3, 12, 0.4)
        _draw_glow_arc(c, cx, cy, 144, self.__angulo + 120, 50, cor_estado, 2, 8, 0.3)
        _draw_glow_arc(c, cx, cy, 120, self.__angulo + 240, 35, cor_estado, 2, 6, 0.2)

        # Anel de pulso do microfone (expande com voz)
        if falando:
            pulse_radius = 168 + self.__nivel_mic_suave * 40 + 10 * math.sin(time.time() * 8)
            pulse_alpha = 0.3 * self.__nivel_mic_suave
            pulse_color = _lerp_color(BG_DEEP, ACCENT_AMBER, pulse_alpha)
            c.create_oval(cx - pulse_radius, cy - pulse_radius,
                          cx + pulse_radius, cy + pulse_radius,
                          outline=pulse_color, width=2)

        # Núcleo central (pulsante)
        core_base = 28 if self.__estado != "dormindo" else 20
        core_radius = int(core_base + self.__nivel_mic_suave * 22 +
                          4 * math.sin(time.time() * 6))
        _draw_glow_circle(c, cx, cy, core_radius, cor_estado, cor_estado, 16)

        # Texto "ORION" no centro
        c.create_text(cx, cy - 4, text="ORION", fill=cor_estado,
                      font=("JetBrains Mono", 11, "bold"))

        # ══ VISUALIZADOR DE ÁUDIO (waveform circular) ══
        self.__desenhar_waveform_circular(c, cx, cy, 190)

        # ══ PARTÍCULAS AMBIENTAIS ══
        self.__atualizar_particulas(c, w, h)

        # ══ CÂMERA (canto inferior direito do reator) ══
        self.__desenhar_camera_reator(c, w, h)

        # ══ BARRA DE NÍVEL MIC (footer overlay) ══
        self.__desenhar_mic_barra()

        # Próximo frame
        self.__raiz.after(16, self.__loop_animacao)

    def __desenhar_waveform_circular(self, canvas: tk.Canvas, cx: int, cy: int, radius: int):
        """Waveform circular reativo ao áudio."""
        num_barras = 64
        for i, nivel in enumerate(self.__historico_niveis):
            angulo = (i / num_barras) * 2 * math.pi + math.radians(self.__angulo_ondas)
            h_bar = max(4, nivel * 55 + 4)
            r_in = radius
            r_out = radius + h_bar

            x1 = cx + r_in * math.cos(angulo)
            y1 = cy + r_in * math.sin(angulo)
            x2 = cx + r_out * math.cos(angulo)
            y2 = cy + r_out * math.sin(angulo)

            # Cor baseada no nível
            if nivel > 0.3:
                cor = ACCENT_AMBER
            elif nivel > 0.1:
                cor = ACCENT_CYAN
            else:
                cor = _lerp_color(BG_DEEP, ACCENT_CYAN, 0.25)

            canvas.create_line(x1, y1, x2, y2, fill=cor, width=2, capstyle="round")

    def __desenhar_camera_reator(self, canvas: tk.Canvas, w: int, h: int):
        """Mini feed da câmera no reator."""
        frame = self.__orion.frame_da_camera()
        x0, y0 = w - 210, h - 180
        cam_w, cam_h = 190, 142

        if frame is not None and self.__orion.visao_ativa:
            try:
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                img = Image.fromarray(rgb).resize((cam_w, cam_h), Image.LANCZOS)
                # Borda sutil com glow
                canvas.create_rectangle(x0 - 2, y0 - 2, x0 + cam_w + 2, y0 + cam_h + 2,
                                        outline=ACCENT_CYAN, width=1)
                self.__foto_camera = ImageTk.PhotoImage(img)
                canvas.create_image(x0, y0, image=self.__foto_camera, anchor="nw")

                # Overlay "LIVE" pulsante
                if int(time.time() * 2) % 2 == 0:
                    canvas.create_text(x0 + 30, y0 + 20, text="● LIVE",
                                       fill=ACCENT_EMERALD, font=self.__font_status, anchor="w")
            except Exception:
                self.__desenhar_camera_off(canvas, x0, y0, cam_w, cam_h)
        else:
            self.__desenhar_camera_off(canvas, x0, y0, cam_w, cam_h)

    def __desenhar_camera_off(self, canvas: tk.Canvas, x0: int, y0: int, cw: int, ch: int):
        canvas.create_rectangle(x0, y0, x0 + cw, y0 + ch, outline=BORDER_DIM, width=1)
        canvas.create_rectangle(x0 + 1, y0 + 1, x0 + cw - 1, y0 + ch - 1, fill=BG_DEEP, outline="")
        canvas.create_text(x0 + cw//2, y0 + ch//2 - 8, text="CAMERA",
                           fill=TEXT_DIM, font=self.__font_small)
        canvas.create_text(x0 + cw//2, y0 + ch//2 + 10, text="OFFLINE",
                           fill=TEXT_DIM, font=self.__font_status)

    def __desenhar_mic_barra(self):
        """Barra de nível do microfone no footer do reator."""
        try:
            self.__mic_visual.delete("all")
            w = 200
            h = 4
            nivel = self.__nivel_mic_suave
            cor = ACCENT_AMBER if nivel > 0.04 else ACCENT_CYAN
            # Fundo
            self.__mic_visual.create_rectangle(0, 0, w, h, fill=BG_INPUT, outline="")
            # Nível
            self.__mic_visual.create_rectangle(0, 0, w * nivel, h, fill=cor, outline="")
            # Pico
            if hasattr(self, '__mic_pico'):
                self.__mic_pico = max(self.__mic_pico * 0.98, nivel)
            else:
                self.__mic_pico = nivel
            self.__mic_visual.create_line(w * self.__mic_pico, 0, w * self.__mic_pico, h,
                                          fill=TEXT_PRIMARY, width=1)
        except Exception:
            pass

    def __atualizar_particulas(self, canvas: tk.Canvas, w: int, h: int):
        """Partículas sutis no fundo do reator."""
        self.__tempo_particula += 1

        # Spawn ocasional
        if self.__tempo_particula % 20 == 0 and len(self.__particulas) < 30:
            import random
            self.__particulas.append({
                "x": random.uniform(40, w - 40),
                "y": h + 20,
                "vx": random.uniform(-0.3, 0.3),
                "vy": random.uniform(-1.2, -0.5),
                "size": random.uniform(1.5, 3.5),
                "alpha": random.uniform(0.15, 0.45),
                "color": random.choice([ACCENT_CYAN, ACCENT_BLUE, ACCENT_VIOLET])
            })

        # Update & draw
        novas = []
        for p in self.__particulas:
            p["y"] += p["vy"]
            p["x"] += p["vx"]
            p["vy"] += 0.01  # gravidade leve
            p["alpha"] *= 0.995

            if p["y"] > -20 and p["alpha"] > 0.02:
                cor = _lerp_color(BG_DEEP, p["color"], p["alpha"])
                canvas.create_oval(p["x"] - p["size"], p["y"] - p["size"],
                                   p["x"] + p["size"], p["y"] + p["size"],
                                   fill=cor, outline="")
                novas.append(p)
        self.__particulas = novas

    # ══════════════════════════════════════════════════════════════
    # SISTEMA (CPU/MEM)
    # ══════════════════════════════════════════════════════════════

    def __atualizar_sistema(self) -> None:
        cpu = psutil.cpu_percent(interval=None)
        mem = psutil.virtual_memory().percent

        for barra, valor, cor_base in (
            (self.__cpu_bar, cpu, ACCENT_CYAN),
            (self.__mem_bar, mem, ACCENT_BLUE),
        ):
            canvas = barra["canvas"]
            largura = barra["largura"]
            # A cor muda com a faixa: normal → atenção → crítico. Assim
            # o professor vê de longe se a máquina está sofrendo.
            if valor >= 85:
                cor = ACCENT_RED
            elif valor >= 65:
                cor = ACCENT_AMBER
            else:
                cor = cor_base
            canvas.delete("all")
            canvas.create_rectangle(0, 1, largura, 7, fill=BG_INPUT, outline="")
            preenchido = max(2.0, largura * valor / 100)
            canvas.create_rectangle(0, 1, preenchido, 7, fill=cor, outline="")
            # Brilho na ponta: dá o aspecto de "energia" do HUD.
            canvas.create_rectangle(max(0.0, preenchido - 2), 1, preenchido, 7,
                                    fill=TEXT_PRIMARY, outline="")
            barra["label"].config(text=f"{valor:.0f}%", fg=cor)

        agora = time.localtime()
        self.__label_relogio.config(text=time.strftime("%H:%M:%S", agora))
        self.__label_data.config(text=time.strftime("%d/%m/%Y", agora))

        self.__raiz.after(1000, self.__atualizar_sistema)

    def __verificar_presenca(self) -> None:
        threading.Thread(target=self.__orion.verificar_presenca, daemon=True).start()
        self.__raiz.after(2000, self.__verificar_presenca)

    # ══════════════════════════════════════════════════════════════
    # FILA DE EVENTOS (Observer)
    # ══════════════════════════════════════════════════════════════

    def ao_evento(self, evento: dict) -> None:
        self.__fila.put(evento)

    def __consumir_fila(self) -> None:
        try:
            while True:
                evento = self.__fila.get_nowait()
                self.__aplicar_evento(evento)
        except queue.Empty:
            pass
        self.__raiz.after(50, self.__consumir_fila)

    def __aplicar_evento(self, evento: dict) -> None:
        tipo = evento.get("tipo")

        if tipo == "fala":
            self.__estado = "falando"
            self.__escrever(f"ORION", evento["texto"], "orion")

        elif tipo == "estado":
            self.__estado = evento.get("valor", "dormindo")

        elif tipo == "presenca":
            quem = evento.get("quem")
            if quem is None:
                self.__quem_na_frente = None
                self.__label_presenca.config(text="Nenhuma face detectada", fg=TEXT_MUTED)
                self.__desenhar_avatar(NOME_DO_DONO, TEXT_DIM)
            elif quem == "desconhecido":
                self.__quem_na_frente = "desconhecido"
                self.__label_presenca.config(text="Face desconhecida detectada", fg=ACCENT_AMBER)
                self.__desenhar_avatar("?", ACCENT_AMBER)
            else:
                self.__quem_na_frente = quem
                e_dono = quem.strip().lower() == NOME_DO_DONO.strip().lower()
                self.__label_presenca.config(
                    text=f"Face reconhecida: {quem}" + ("" if e_dono else " (visitante)"),
                    fg=ACCENT_EMERALD if e_dono else ACCENT_AMBER,
                )
                self.__desenhar_avatar(quem, ACCENT_EMERALD if e_dono else ACCENT_AMBER)

        elif tipo == "bloqueio":
            self.__escrever("BLOCKED", f"Comando negado para {evento.get('quem')}: {evento.get('texto')}", "bloqueio")

        elif tipo == "microfone":
            ligado = evento.get("ligado")
            self.__btn_mic["btn"].config(text=f"MIC\n{'ON' if ligado else 'OFF'}",
                                          fg=ACCENT_AMBER if ligado else ACCENT_RED)
            self.__mic_label.config(text="LISTENING" if ligado else "MUTED",
                                     fg=ACCENT_AMBER if ligado else ACCENT_RED)

        elif tipo == "voz_ouvida":
            self.__escrever("YOU", evento.get("texto", ""), "usuario")

        elif tipo == "camera":
            ligada = evento.get("ligada")
            self.__btn_cam["btn"].config(text=f"CAM\n{'ON' if ligada else 'OFF'}",
                                          fg=ACCENT_CYAN if ligada else ACCENT_RED)

        # Atualiza botão de trava
        self.__btn_lock["btn"].config(text=f"LOCK\n{'ON' if self.__travado else 'OPEN'}",
                                       fg=ACCENT_RED if self.__travado else ACCENT_EMERALD)

    # ══════════════════════════════════════════════════════════════
    # AÇÕES DE BOTÕES
    # ══════════════════════════════════════════════════════════════

    def __enviar(self) -> None:
        frase = self.__entrada.get().strip()
        if not frase:
            return
        self.__entrada.delete(0, "end")
        self.__escrever("YOU", frase, "usuario")
        threading.Thread(target=self.__orion.processar, args=(frase, "texto"), daemon=True).start()

    def __alternar_microfone(self) -> None:
        self.__orion.parar_escuta_continua()
        novo = self.__orion.alternar_microfone()
        if novo:
            self.__orion.iniciar_escuta_continua()

    def __alternar_camera(self) -> None:
        self.__orion.alternar_camera()

    def __trocar_voz_dropdown(self, escolha: str) -> None:
        tipo = self.__voz_mapa.get(escolha)
        if not tipo:
            return
        self.__orion.trocar_boca(criar_boca(tipo))
        self.__escrever_sistema(f"Voz alterada: {escolha} ({tipo})")

    def __alternar_trava(self) -> None:
        self.__travado = not self.__travado
        if self.__travado:
            self.__orion.parar_escuta_continua()
            self.__orion.processar("travar", "texto")
            self.__escrever_sistema("Sistema TRAVADO — comando de voz desativado")
        else:
            self.__orion.iniciar_escuta_continua()
            self.__escrever_sistema("Sistema DESTRAVADO — microfone ativo")

    def __limpar_conversa(self) -> None:
        self.__conversa.configure(state="normal")
        self.__conversa.delete("1.0", "end")
        self.__conversa.configure(state="disabled")
        self.__escrever_sistema("Conversa limpa")


    def __parar_fala(self) -> None:
        """Para a fala atual do Orion (botão STOP)."""
        self.__orion.parar_fala()
        self.__escrever_sistema("Fala interrompida")
    # ══════════════════════════════════════════════════════════════
    # ESCRITA NA CONVERSA
    # ══════════════════════════════════════════════════════════════

    def __escrever(self, remetente: str, texto: str, tag: str) -> None:
        self.__conversa.configure(state="normal")
        timestamp = time.strftime("%H:%M:%S")
        self.__conversa.insert("end", f"[{timestamp}] ", "timestamp")
        self.__conversa.insert("end", f"{remetente} ", ("bold", tag))
        self.__conversa.insert("end", f"{texto}\n\n", tag)
        self.__conversa.see("end")
        self.__conversa.configure(state="disabled")

    def __escrever_sistema(self, texto: str) -> None:
        self.__conversa.configure(state="normal")
        timestamp = time.strftime("%H:%M:%S")
        self.__conversa.insert("end", f"[{timestamp}] ", "timestamp")
        self.__conversa.insert("end", f"SYS  ", ("bold", "sistema"))
        self.__conversa.insert("end", f"{texto}\n\n", "sistema")
        self.__conversa.see("end")
        self.__conversa.configure(state="disabled")

    # ══════════════════════════════════════════════════════════════
    # CICLO DE VIDA
    # ══════════════════════════════════════════════════════════════

    def fechar(self) -> None:
        try:
            self.__orion.parar_escuta_continua()
        except Exception:
            pass
        self.__orion.encerrar()
        self.__raiz.destroy()

    def rodar(self) -> None:
        try:
            self.__orion.iniciar_escuta_continua()
        except Exception:
            pass
        self.__raiz.mainloop()
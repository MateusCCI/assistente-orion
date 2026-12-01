"""Skill: Timer, Alarme e Cronômetro."""
import threading
import time
from datetime import datetime, timedelta
from typing import Dict, Optional

from orion.skills import SkillBase, SkillManifest


class TimerInfo:
    """Informações de um timer/alarme ativo."""
    def __init__(self, timer_id: int, tipo: str, alvo: float, descricao: str):
        self.id = timer_id
        self.tipo = tipo  # "timer" | "alarme" | "cronometro"
        self.alvo = alvo  # timestamp (segundos desde epoch)
        self.descricao = descricao
        self.iniciado_em = time.time()
        self.pausado = False
        self.tempo_pausado = 0.0
        self._thread: Optional[threading.Thread] = None
        self._callback = None

    @property
    def restante(self) -> float:
        if self.pausado:
            return self.alvo - (self.iniciado_em + self.tempo_pausado)
        return max(0, self.alvo - time.time())

    @property
    def expirado(self) -> bool:
        return self.restante <= 0

    def formatar_restante(self) -> str:
        seg = int(self.restante)
        if seg <= 0:
            return "00:00"
        m, s = divmod(seg, 60)
        h, m = divmod(m, 60)
        if h > 0:
            return f"{h:02d}:{m:02d}:{s:02d}"
        return f"{m:02d}:{s:02d}"


class SkillTimer(SkillBase):
    """Skill: gerencia timers, alarmes e cronômetro."""

    MANIFEST = SkillManifest(
        nome="timer",
        versao="1.0.0",
        descricao="Cria timers, alarmes e cronômetro com notificações",
        comandos=[
            "timer", "temporizador", "conta regressiva",
            "alarme", "alarm", "acorda", "despertar",
            "cronômetro", "cronometro", "stopwatch",
            "para timer", "cancela timer", "pausa timer", "retoma timer",
            "lista timers", "meus timers",
        ],
        tags=["produtividade", "tempo", "notificação"],
        config_schema={
            "som_padrao": {"type": "boolean", "default": True},
            "notificar_fim": {"type": "boolean", "default": True},
        },
        prioridade=10,  # Alta prioridade para comandos de tempo
    )

    def __init__(self, config: Dict = None, cerebro=None, boca=None):
        super().__init__(config, cerebro, boca)
        config = config or {}
        self._timers: Dict[int, TimerInfo] = {}
        self._proximo_id = 1
        self._lock = threading.Lock()
        self._som_habilitado = config.get("som_padrao", True)

    def _novo_id(self) -> int:
        with self._lock:
            tid = self._proximo_id
            self._proximo_id += 1
            return tid

    def _extrair_duracao(self, texto: str) -> Optional[int]:
        """Extrai duração em segundos do texto."""
        import re
        texto = texto.lower()

        # Padrões: "5 minutos", "10 min", "1 hora", "30s", "1h30m"
        padroes = [
            (r"(\d+)\s*h", 3600),
            (r"(\d+)\s*(?:hora|horas)", 3600),
            (r"(\d+)\s*m(?:in)?\b", 60),
            (r"(\d+)\s*(?:minuto|minutos)", 60),
            (r"(\d+)\s*s(?:eg)?\b", 1),
            (r"(\d+)\s*(?:segundo|segundos)", 1),
        ]

        total = 0
        for padrao, mult in padroes:
            matches = re.findall(padrao, texto)
            for m in matches:
                total += int(m) * mult

        # Formato composto: "1h30m", "5m30s"
        if total == 0:
            composto = re.search(r"(\d+)h(\d+)m", texto)
            if composto:
                total = int(composto.group(1)) * 3600 + int(composto.group(2)) * 60
            else:
                composto = re.search(r"(\d+)m(\d+)s", texto)
                if composto:
                    total = int(composto.group(1)) * 60 + int(composto.group(2))

        return total if total > 0 else None

    def _extrair_horario(self, texto: str) -> Optional[float]:
        """Extrai horário alvo (timestamp) para alarme."""
        import re
        texto = texto.lower()

        # "para as 14:30", "às 08:00", "as 6h30", "14:30", "14h30"
        match = re.search(r"(?:para|ás|as|alle?)\s+(\d{1,2})[:h](\d{2})?", texto)
        if not match:
            # Tenta formato direto: "14:30" ou "14h30"
            match = re.search(r"\b(\d{1,2})[:h](\d{2})\b", texto)
        if match:
            hora = int(match.group(1))
            minuto = int(match.group(2)) if match.group(2) else 0
            if 0 <= hora <= 23 and 0 <= minuto <= 59:
                agora = datetime.now()
                alvo = agora.replace(hour=hora, minute=minuto, second=0, microsecond=0)
                if alvo <= agora:
                    alvo += timedelta(days=1)
                return alvo.timestamp()

        # "daqui a 5 minutos" -> tratado como timer
        return None

    def _notificar_fim(self, timer: TimerInfo) -> None:
        """Callback quando timer/alarme expira: avisa na tela e na voz."""
        msg = f"⏰ {timer.tipo.upper()} finalizado: {timer.descricao}"
        print(f"\n{msg}")
        # Quem fala é a boca do Orion (voz natural configurada). Antes
        # daqui saía um espeak-ng direto — a voz robótica do terminal.
        if self._som_habilitado and self._boca is not None:
            try:
                self._boca.falar(f"{timer.tipo.capitalize()} finalizado: {timer.descricao}")
            except Exception:
                pass

    def _monitorar_timer(self, timer: TimerInfo) -> None:
        """Thread que monitora um timer."""
        while not timer.expirado and not timer.pausado:
            time.sleep(0.5)
        if not timer.pausado and timer.expirado:
            self._notificar_fim(timer)
            with self._lock:
                self._timers.pop(timer.id, None)

    def sabe_executar(self, comando: str) -> bool:
        cmd = comando.lower()
        palavras = [
            "timer", "temporizador", "conta regressiva",
            "alarme", "alarm", "acorda", "despertar",
            "cronômetro", "cronometro", "stopwatch",
            "para timer", "cancela timer", "pausa timer", "retoma timer",
            "lista timers", "meus timers",
        ]
        return any(p in cmd for p in palavras)

    def execute(self, comando: str, contexto: Dict) -> str:
        cmd = comando.lower().strip()

        # === LISTAR TIMERS ===
        if any(p in cmd for p in ["lista timer", "meus timer", "mostra timer"]):
            return self._listar_timers()

        # === CRONÔMETRO ===
        if any(p in cmd for p in ["cronômetro", "cronometro", "stopwatch"]):
            if "inicia" in cmd or "começa" in cmd or "start" in cmd:
                return self._iniciar_cronometro()
            elif "para" in cmd or "stop" in cmd or "finaliza" in cmd:
                return self._parar_cronometro()
            elif "zera" in cmd or "reset" in cmd:
                return self._resetar_cronometro()
            elif "status" in cmd or "mostra" in cmd or "tempo" in cmd:
                return self._status_cronometro()
            else:
                return self._status_cronometro()

        # === PARAR/CANCELAR TIMER ===
        if any(p in cmd for p in ["para timer", "cancela timer", "cancela alarme", "para alarme"]):
            return self._cancelar_timer(cmd)

        # === PAUSAR/RETOMAR ===
        if "pausa timer" in cmd or "pausar timer" in cmd:
            return self._pausar_timer(cmd)
        if "retoma timer" in cmd or "continua timer" in cmd:
            return self._retomar_timer(cmd)

        # === CRIAR ALARME (horário fixo) ===
        horario = self._extrair_horario(cmd)
        if horario and ("alarme" in cmd or "alarm" in cmd or "acorda" in cmd or "despertar" in cmd):
            return self._criar_alarme(horario, cmd)

        # === CRIAR TIMER (duração) ===
        duracao = self._extrair_duracao(cmd)
        if duracao and ("timer" in cmd or "temporizador" in cmd or "conta regressiva" in cmd):
            return self._criar_timer(duracao, cmd)

        # Fallback: se só disse "timer X" sem palavra-chave explícita
        if duracao and not horario:
            return self._criar_timer(duracao, cmd)

        return "Não entendi. Exemplos: 'timer 5 minutos', 'alarme 14:30', 'cronômetro start', 'lista timers'."

    def _criar_timer(self, segundos: int, descricao_original: str) -> str:
        tid = self._novo_id()
        alvo = time.time() + segundos
        desc = descricao_original or f"Timer de {segundos//60}min {segundos%60}s"

        timer = TimerInfo(tid, "timer", alvo, desc)
        timer._callback = self._notificar_fim

        with self._lock:
            self._timers[tid] = timer

        timer._thread = threading.Thread(target=self._monitorar_timer, args=(timer,), daemon=True)
        timer._thread.start()

        return f"⏱️ Timer #{tid} iniciado: {timer.formatar_restante()} — {desc}"

    def _criar_alarme(self, timestamp_alvo: float, descricao_original: str) -> str:
        tid = self._novo_id()
        desc = descricao_original or f"Alarme para {datetime.fromtimestamp(timestamp_alvo).strftime('%H:%M')}"

        timer = TimerInfo(tid, "alarme", timestamp_alvo, desc)
        timer._callback = self._notificar_fim

        with self._lock:
            self._timers[tid] = timer

        timer._thread = threading.Thread(target=self._monitorar_timer, args=(timer,), daemon=True)
        timer._thread.start()

        return f"⏰ Alarme #{tid} programado para {datetime.fromtimestamp(timestamp_alvo).strftime('%H:%M')} — {desc}"

    def _cancelar_timer(self, comando: str) -> str:
        import re
        nums = re.findall(r"#?(\d+)", comando)
        if not nums:
            # Cancela o mais recente
            with self._lock:
                if not self._timers:
                    return "Nenhum timer ativo."
                tid = max(self._timers.keys())
        else:
            tid = int(nums[0])

        with self._lock:
            timer = self._timers.pop(tid, None)

        if timer:
            timer.pausado = True
            return f"Timer #{tid} cancelado: {timer.descricao}"
        return f"Timer #{tid} não encontrado."

    def _pausar_timer(self, comando: str) -> str:
        import re
        nums = re.findall(r"#?(\d+)", comando)
        if not nums:
            return "Qual timer pausar? (diga o número)"
        tid = int(nums[0])

        with self._lock:
            timer = self._timers.get(tid)
        if not timer:
            return f"Timer #{tid} não encontrado."
        if timer.pausado:
            return f"Timer #{tid} já está pausado."
        timer.pausado = True
        timer.tempo_pausado = time.time() - timer.iniciado_em
        return f"Timer #{tid} pausado em {timer.formatar_restante()}."

    def _retomar_timer(self, comando: str) -> str:
        import re
        nums = re.findall(r"#?(\d+)", comando)
        if not nums:
            return "Qual timer retomar? (diga o número)"
        tid = int(nums[0])

        with self._lock:
            timer = self._timers.get(tid)
        if not timer:
            return f"Timer #{tid} não encontrado."
        if not timer.pausado:
            return f"Timer #{tid} não está pausado."
        timer.pausado = False
        timer.iniciado_em = time.time() - timer.tempo_pausado
        timer.alvo = time.time() + timer.restante
        return f"Timer #{tid} retomado: {timer.formatar_restante()} restante."

    def _listar_timers(self) -> str:
        with self._lock:
            timers = list(self._timers.values())

        if not timers:
            return "Nenhum timer/alarme ativo."

        linhas = ["⏱️ Timers/Alarmes ativos:"]
        for t in sorted(timers, key=lambda x: x.alvo):
            status = "⏸️ PAUSADO" if t.pausado else "▶️ RODANDO"
            linhas.append(f"  #{t.id} [{t.tipo.upper()}] {t.formatar_restante()} — {t.descricao} ({status})")
        return "\n".join(linhas)

    # --- Cronômetro simples (um só) ---
    _cronometro_inicio: Optional[float] = None
    _cronometro_pausado: float = 0
    _cronometro_rodando: bool = False

    def _iniciar_cronometro(self) -> str:
        if self._cronometro_rodando:
            return "Cronômetro já rodando."
        self._cronometro_inicio = time.time() - self._cronometro_pausado
        self._cronometro_rodando = True
        self._cronometro_pausado = 0
        return "⏱️ Cronômetro iniciado."

    def _parar_cronometro(self) -> str:
        if not self._cronometro_rodando:
            return "Cronômetro não está rodando."
        self._cronometro_rodando = False
        self._cronometro_pausado = time.time() - self._cronometro_inicio
        return f"⏹️ Cronômetro parado em {self._formatar_tempo(self._cronometro_pausado)}."

    def _resetar_cronometro(self) -> str:
        self._cronometro_inicio = None
        self._cronometro_pausado = 0
        self._cronometro_rodando = False
        return "🔄 Cronômetro zerado."

    def _status_cronometro(self) -> str:
        if self._cronometro_rodando:
            decorrido = time.time() - self._cronometro_inicio
            return f"⏱️ Cronômetro: {self._formatar_tempo(decorrido)} (rodando)"
        elif self._cronometro_pausado > 0:
            return f"⏸️ Cronômetro pausado: {self._formatar_tempo(self._cronometro_pausado)}"
        return "Cronômetro zerado."

    @staticmethod
    def _formatar_tempo(segundos: float) -> str:
        seg = int(segundos)
        m, s = divmod(seg, 60)
        h, m = divmod(m, 60)
        if h > 0:
            return f"{h:02d}:{m:02d}:{s:02d}"
        return f"{m:02d}:{s:02d}"
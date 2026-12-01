# AGENTS.md — Projeto Orion

Assistente de voz estilo Jarvis para a matéria de POO. Python 3.12,
sem frameworks. Código autoral — nunca copiar de repositórios.
Entrega: 30/11/2026 · Apresentação: 01/12/2026.

## Decisões de arquitetura (registrar novas aqui)

- **ABCs** (`Cerebro`, `Habilidade`, `Boca`, `ReconhecedorDono`, `Visao`,
  `ObservadorDoOrion`): contratos didáticos pro professor identificar POO.
- **Cascata de cérebros** (Chain of Responsibility): NVIDIA/StepFun → Agnes → Gemini → Eco.
  Caminho da Agnes descoberto em 2026-10-28: `api.agnes-ai.com/api/v1`
  (as chaves atuais devolvem "Login expired" — pendência do dono).
  **Atualização 30/11:** as duas pontas responderam nos testes
  (Agnes ~5s, Gemini ~2,4s) — a pendência da chave está resolvida.
- **Strategy no reconhecedor**: frase-senha é o plano B; a câmera é o
  login principal (requisito do professor: tratamento pelo NOME).
- **Regra de sessão**: quem está NA FRENTE da câmera manda; login por
  senha não é derrubado por "ninguem" na câmera (bug corrigido — ver
  testes `testa_login_por_senha...` e `testa_dono_que_sai_da_frente...`).
- **Foto "sem perceber"**: usa o frame corrente da câmera; reforço
  automático de fotos nas visitas (até 8 por pessoa).
- **LBPH local** (opencv-contrib). O OpenCV 5 do pip NÃO traz o Haar
  cascade — o nosso mora em `orion/dados/` (commitado de propósito).
- **Camera é única e tem dono**: thread própria servindo frames pra
  visão E pra janela (nunca abrir a webcam 2x).
- **Tkinter**: janela é mainloop; assistente roda em threads; eventos
  voltam por `queue.Queue` (o "balcão"). Interface nunca congela.
- **Fala é dado, nunca comando**: `AbrirCoisa` só executa dicionário.
- **Imports atrasados** (`speech_recognition`, `google.genai`, `openai`).
- **Segurança de segredos**: `.env*` inteiro no .gitignore (incidente
  2026-10-28: `.env.save` do nano vazou num commit — histórico reescrito
  local antes de qualquer push, arquivo na lixeira; ver lixeira/README.md).
- **Privacidade**: `conversas/`, `pessoas/` (rostos), `.env*`, `lixeira/`
  e `scripts_gerados/` fora do git.
- **Senha do dono**: default "orion destravar" (`.env` ORION_SENHA);
  normaliza pontuação (o STT pontua).
- **O nome é chamado, não comando** (30/11): `tirar_o_chamado()` no
  roteador remove "Orion," do começo da frase. Sem isso, as habilidades
  que comparam a PRIMEIRA palavra recusavam "Orion, abre a calculadora".
- **Câmera é login facial persistente** (01/12): o rosto do dono libera
  e a sessão continua até `travar`/`bloquear`, `tchau`, desligar a câmera
  ou 2 minutos sem ver o dono. O aviso de "rosto reconhecido" não repete.
- **Microfone sem reconhecimento guarda áudio local** (01/12): trecho vai
  para `conversas/debug_voz/` e o painel mostra `NÃO RECONHECI`.
- **Câmera tem que ser solta** (30/11): `Camera.parar()` usa Event +
  join antes de `release()`; `Assistente.encerrar()` (idempotente) chama
  isso. Sem o join, o Python abortava ao fechar (`exit=134`,
  "FATAL: exception not rethrown").
- **Skill nova sombreia habilidade clássica**: o `RoteadorHibrido` checa
  o registry ANTES das habilidades antigas. Duas fontes da mesma
  informação (ex.: hora) precisam concordar — há teste pra isso.
- **Memória é consultada, não só gravada** (30/11): `Memoria.historico_com_lembrancas()`
  busca trechos antigos no FAISS e entrega ao cérebro. Antes o índice era
  escrito e nunca lido (código morto).
- **Histórico vale nos dois cérebros** (30/11): a Agnes já usava o
  histórico; o Gemini ignorava. Agora ele monta a conversa em
  `user`/`model` e lembra o que foi dito há duas falas.
- **Wake word: só Porcupine** (30/11): openWakeWord (quebrado) e o
  "frase simples" (STT a cada 200ms, nunca executava) foram removidos.
  Sem `PORCUPINE_ACCESS_KEY`, `criar_wake_word()` devolve `None` e o
  pipeline segue sem wake word.
- **Flags de áudio** (30/11): `--vad`, `--stt`, `--wake` — trocar motor
  sem editar código (senão WebRTC/Silero/Google viram código morto).

## Comandos

```bash
source .venv/bin/activate
python main.py                      # janela completa (padrão)
python main.py --texto --eco --sem-voz --terminal   # núcleo sem rede/mic
python cadastrar_rosto.py           # cadastro do dono (uma vez)
python -m unittest discover -s testes -t .          # 56 testes
python testes/smoke_janela.py       # janela abre/fecha sozinha
python main.py --vad webrtc         # troca o detector de fala
```

Pacotes de sistema: `sudo apt install -y python3.12-venv python3.12-dev
build-essential mpv portaudio19-dev python3-tk`

## Pendências (atualizado 30/11)

- [x] `python3-tk` instalado (Tkinter 8.6 OK)
- [x] Rosto do dono cadastrado (`pessoas/mateus`)
- [x] Cérebros online respondendo (Agnes ~5s, Gemini ~2,4s)
- [ ] Teste de voz real + demo completa com o dono presente (só o dono pode)
- [ ] Wake word Porcupine — opcional, precisa de conta Picovoice
- [ ] Gmail (IMAP + senha de app) — depois da apresentação, ver `ROTEIRO_DEMO.md`
- [ ] Se trocar o modelo da Agnes: AGNES_MODELO no .env

## Regras locais

- Nunca commitar `.env*`, `pessoas/`, `conversas/`
- Descartes vão pra `lixeira/` com README (protocolo global)
- yt-dlp com timeout de 20s (rede lenta já enganou o DJ uma vez)

# AGENTS.md — Projeto Orion

Assistente de voz estilo Jarvis para a matéria de POO. Python 3.12,
sem frameworks. Código autoral — nunca copiar de repositórios.
Entrega: 30/11/2026 · Apresentação: 01/12/2026.

## Decisões de arquitetura (registrar novas aqui)

- **ABCs** (`Cerebro`, `Habilidade`, `Boca`, `ReconhecedorDono`, `Visao`,
  `ObservadorDoOrion`): contratos didáticos pro professor identificar POO.
- **Cascata de cérebros** (Chain of Responsibility): Agnes → Gemini → Eco.
  Caminho da Agnes descoberto em 2026-10-28: `api.agnes-ai.com/api/v1`
  (as chaves atuais devolvem "Login expired" — pendência do dono).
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

## Comandos

```bash
source .venv/bin/activate
python main.py                      # janela completa (padrão)
python main.py --texto --eco --sem-voz --terminal   # núcleo sem rede/mic
python cadastrar_rosto.py           # cadastro do dono (uma vez)
python -m unittest discover -s testes -t .          # 24 testes
python testes/smoke_janela.py       # janela abre/fecha sozinha
```

Pacotes de sistema: `sudo apt install -y python3.12-venv python3.12-dev
build-essential espeak-ng mpv portaudio19-dev python3-tk`

## Pendências (28/10)

- [ ] Usuário rodar `sudo apt install -y python3-tk` (Tkinter ausente)
- [ ] Usuário cadastrar o rosto (python cadastrar_rosto.py)
- [ ] Chave Agnes nova (atual: "Login expired") OU chave Gemini AIza
- [ ] Teste de voz real + demo completa com o dono presente
- [ ] Se trocar o modelo da Agnes: AGNES_MODELO no .env

## Regras locais

- Nunca commitar `.env*`, `pessoas/`, `conversas/`
- Descartes vão pra `lixeira/` com README (protocolo global)
- yt-dlp com timeout de 20s (rede lenta já enganou o DJ uma vez)

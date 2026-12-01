# ROTEIRO DA DEMONSTRAÇÃO — Orion

Entrega: **30/11/2026** · Apresentação: **01/12/2026**
Tudo aqui foi testado no dia 30/11. Se algo divergir, o problema é novo.

---

## 1. Pré-voo (5 minutos antes de apresentar)

```bash
cd /media/pam/Ext4Arquivos/Projetos/10-Projetos/10.15-Orion
source .venv/bin/activate

# 1) os testes passam? (43 testes, ~5s)
python -m unittest discover -s testes -t . 

# 2) a janela abre e fecha? (~5s)
python testes/smoke_janela.py
```

Espere ver `OK` e `JANELA OK`. Se os dois aparecerem, pode apresentar.

Antes de abrir a janela de verdade, leia também `CRITERIOS_ACEITE.md`
(provas objetivas de cada requisito) e `EXPLICACAO_POO.md` (roteiro de
arguição de POO).

Antes de abrir a janela de verdade:
- [ ] Fechar navegador pesado / Discord (o modelo de voz e o OpenCV usam CPU)
- [ ] Conferir internet (`ping -c1 google.com`) — o cérebro online depende dela
- [ ] Tirar foto de nada importante da tela: `conversas/` e `pessoas/` são privados
- [ ] Sentar na frente da câmera e conferir a luz do rosto (LBPH é sensível a sombra)

Ligar:
```bash
python main.py
```

---

## 2. Ordem da demo (do mais impressionante pro mais técnico)

| # | Você faz | O que o professor vê | Requisito atendido |
|---|----------|----------------------|--------------------|
| 1 | Apareça na frente da câmera | "Rosto reconhecido, Mateus. Acesso liberado." | Rosto libera sessão persistente (2 min) |
| 1b | (se não estiver na câmera) diga a frase do `.env` | "Às ordens, Mateus. Sistema liberado." | Autenticação por senha |
| 2 | Diz a frase de destravar | "Às ordens, Mateus. Sistema liberado." | Autenticação |
| 3 | **Chama alguém da sala** pra frente da câmera | "Olá, Fulano. Podemos conversar, mas comandos aqui são direito só do Mateus." | Desconhecido: pergunta o nome |
| 4 | Pede ao visitante: "abre a calculadora" | "Comando negado, Fulano." + vermelho na tela | Ações confidenciais são do dono |
| 4b | Pede ao visitante: "que horas são" | Responde o horário | Visitante identificado pode ações públicas |
| 5 | "Orion, que horas são" | "Hoje é segunda-feira, 30 de novembro de 2026..." | Fala + resposta |
| 6 | "Orion, abre a calculadora" | Abre o programa | Executar programas |
| 7 | "Orion, pesquisa o que é polimorfismo" | Responde com busca na web + LLM | Pesquisar na internet |
| 7b | "Orion, qual a cotação do dólar?" | Valor atual da API de cotação | Pesquisa/API na internet |
| 7c | "Orion, clima em São Paulo hoje?" | Clima atual do Open-Meteo, sem chave | API na internet |
| 8 | "Orion, cria um script que soma dois números" | Gera o arquivo em `scripts_gerados/` | Criar scripts |
| 9 | "Orion, toca uma música calma" | Abre o YouTube | Extras |
| 10 | Abre o painel e aponta os medidores | CPU e memória ao vivo, reator animado | Interface estilo JARVIS |
| 11 | Clica em MICROFONE/CÂMERA | Estado muda na tela; câmera desliga a captura real | Botões de microfone/câmera |
| 12 | Fala algo e olha o DIAGNÓSTICO DE VOZ | `OUVINDO → TRANSCREVENDO → FRASE RECONHECIDA → RESPONDENDO` | Voz + janela de texto |

**Truque de efeito:** no item 5, interrompa o Orion enquanto ele fala (barge-in).
Ele para na hora e escuta você — parece filme.

**Ordem invertida se a internet cair:** faça 1, 2, 4, 5 e 6 (todos offline).
Só os itens 7 (pesquisa), 8 (criar script — o texto vem do LLM) e 9 (música)
precisam de rede.

**Se o Orion não te ouvir** (acontece em sala barulhenta), abra com outro
detector de fala e compare — sem editar nada:

```bash
python main.py --vad webrtc     # geralmente melhor com ruído de fundo
python main.py --vad silero     # mais preciso, usa mais CPU
```

---

## 3. Plano B — se a internet cair no meio

```bash
python main.py --eco      # cérebro offline (respostas prontas, habilidades intactas)
```

Frase honesta pra dizer na hora:
> "O cérebro online depende de internet; a camada de habilidades é toda local.
> Vou mostrar no modo offline."

Tudo que é nota (reconhecimento, autorização, abrir programa, hora, scripts)
funciona sem rede.

---

## 4. Onde está cada conceito de POO (o professor vai perguntar)

| Conceito | Onde olhar |
|---|---|
| **Abstração / ABC** | `orion/cerebro.py` (`Cerebro`), `orion/habilidades/base.py`, `orion/reconhecedor.py`, `orion/visao.py` |
| **Herança** | `AgnesCerebro`, `GeminiCerebro`, `EcoCerebro` herdam de `Cerebro` |
| **Polimorfismo** | `CerebroEmCascata` chama `responder()` sem saber qual cérebro é |
| **Encapsulamento** | atributos `__privados` em todas as classes |
| **Injeção de dependência** | `main.py` monta tudo; os testes injetam fakes |
| **Strategy** | `ReconhecedorSenha` / `ReconhecedorAberto` — troca sem mexer no resto |
| **Chain of Responsibility** | cascata Agnes → Gemini → Eco |
| **Observer** | `ObservadorDoOrion` + `adicionar_observador()` (a janela "escuta" o assistente) |
| **Factory** | `criar_cerebro()`, `criar_boca()`, `criar_visao()`, `criar_stt()` |
| **Template/Plugin** | `SkillBase` + auto-descoberta em `orion/skills/` |

**Frase de ouro se perguntarem "por que tanta classe?":**
> "Cada peça tem um contrato. Quando a chave da Agnes expira, eu troco o
> cérebro sem tocar no resto do programa — foi exatamente o que aconteceu
> duas vezes neste semestre."

---

## 5. Perguntas prováveis e resposta curta

- **"Isso é copiado?"** — Não. Todo o código está no histórico do git, commit
  por commit, com IA como par de programação (está no README, seção Autoria).
- **"Onde está a foto que ele tira sem eu perceber?"** — `pessoas/<nome>/`.
  Ele usa o frame da câmera e guarda até 8 fotos por pessoa pra melhorar o
  reconhecimento. Nada sai da máquina.
- **"E a privacidade?"** — `conversas/`, `pessoas/` e `.env` estão no
  `.gitignore`; o repositório público não tem rosto nem chave.
- **"Como ele decide quem manda?"** — `assistente.py`,
  `__responder_com_autorizacao()`: sem login, comando é negado por voz e na tela.
- **"Quanto custa rodar?"** — as duas APIs usadas têm camada gratuita; o resto
  (voz, visão, busca) roda local.

---

## 6. Não faça hoje

- Não instalar biblioteca nova (quebra o ambiente no dia da entrega)
- Não mexer em `ouvidos_v2.py` (é o coração do áudio)
- Não commitar `conversas/`, `pessoas/` nem `.env*`
- Não deixar um timer/alarme tocando quando fechar a janela

---

## 7. Depois da apresentação (Gmail)

Caminho escolhido: **senha de app (IMAP)** — sem biblioteca nova, ~20 min.

1. Ativar verificação em 2 etapas na conta Google
2. https://myaccount.google.com/apppasswords → gerar senha de 16 letras
3. No `.env`:
   ```
   GMAIL_USUARIO=seuemail@gmail.com
   GMAIL_SENHA_APP=abcdefghijklmnop
   ```
4. Criar `orion/skills/email.py` (o sistema de skills descobre sozinho)
5. Falar: "Orion, tem email novo?" → ele resume os não lidos em 3 frases

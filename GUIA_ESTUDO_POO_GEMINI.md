# Guia de estudo de POO com o Orion (para usar no Gemini)

Objetivo: usar o próprio código do Orion para estudar e argumentar na
apresentação. Aqui você tem um roteiro de perguntas, comandos para rodar,
mapa de classes e um prompt pronto para colar no Gemini LM.

Documento sem segredos. A frase-senha real fica no `.env`, que **não**
deve ser colada no Gemini.

---

## 1. Prepare o terreno (5 minutos)

No terminal, dentro da pasta do projeto:

```bash
source .venv/bin/activate

# verificar tudo
python -m unittest discover -s testes -t .

# ver a janela abrir, animar e fechar
python testes/smoke_janela.py

# ligar o assistente completo
python main.py
```

Se algum comando falhar, anote o nome do erro. Erro com nome é mais útil
que “não funcionou”.

## 2. Mapa rápido do projeto

| Parte | Arquivo | O que observar |
|---|---|---|
| Maestro | `orion/assistente.py` | Composição, permissão do dono, sessão |
| Contratos | `orion/cerebro.py`, `orion/habilidades/base.py`, `orion/visao.py`, `orion/reconhecedor.py` | Classes abstratas (`ABC`) |
| Implementações | `AgnesCerebro`, `GeminiCerebro`, `EcoCerebro` | Herança e polimorfismo |
| Ações | `orion/habilidades/abrir.py`, `pesquisa.py`, `scripts.py` | Habilidade faz algo real |
| Roteamento | `orion/roteador.py` | Polimorfismo: chama sem saber qual |
| Interface | `orion/interface.py` | Observer, fila, `ReatorJarvis`, `MedidorRecurso` |
| Montagem | `main.py` | Injeção de dependência |
| Provas | `testes/teste_orion.py`, `testes/smoke_janela.py` | Testes com peças falsas |

## 3. Conceitos de POO com exemplo do Orion

### Abstração

Um contrato que diz O QUE existe, não COMO funciona.

Exemplo: `Cerebro` é abstrato; ela obriga todo cérebro a ter `responder()`.

### Encapsulamento

Cada classe guarda seu estado interno e só expõe o necessário.

Exemplo: `BancoDePessoas` guarda `__pessoas` e usa `Lock` para duas
threads não brigarem pelo mesmo caderno.

### Herança

Uma classe filha reaproveita o contrato da mãe e implementa do jeito dela.

Exemplo: `GeminiCerebro`, `AgnesCerebro` e `EcoCerebro` herdam de `Cerebro`.

### Polimorfismo

O mesmo método se comporta diferente conforme o objeto.

Exemplo: `Roteador` chama `habilidade.executar(frase)` sem saber se é
abrir, tocar música, pesquisar ou criar script.

### Composição

O `Assistente` TEM ouvidos, boca, cérebro, visão, banco, roteador e
memória. Ele não é essas coisas; ele usa essas peças.

### Injeção de dependência

`main.py` monta as peças e entrega para o `Assistente`. Nos testes, as
peças são falsas, e por isso dá para testar sem áudio, câmera ou internet.

### Strategy

`ReconhecedorSenha` e `ReconhecedorAberto` resolvem o mesmo problema de
“é o dono?” de formas diferentes. Troca-se a estratégia sem abrir o resto.

### Chain of Responsibility

`CerebroEmCascata` tenta Agnes, depois Gemini, depois Eco. Um cai, tenta
o próximo; o Orion nunca fica mudo.

### Observer

A interface recebe eventos do assistente por uma fila. A janela não fica
presa nem o assistente espera a janela.

---

## 4. Prompt pronto para colar no Gemini LM

Cole este texto e depois cole trechos do código indicados:

```text
Você é meu professor de Programação Orientada a Objetos. Vou te colar
trechos do meu projeto Python chamado Orion. Quero que você:

1. Explique cada trecho em linguagem simples, com analogia antes do
   termo técnico.
2. Aponte os conceitos de POO presentes: abstração, encapsulamento,
   herança, polimorfismo, composição, injeção de dependência,
   Strategy, Chain of Responsibility, Observer e Factory.
3. Diga em qual arquivo/classe/método cada conceito aparece.
4. Não invente código que eu não colei.
5. No final, faça 10 perguntas de arguição e dê respostas curtas.

Meu projeto é um assistente virtual que:
- reconhece rostos e chama as pessoas pelo nome;
- escuta e responde por voz;
- tem uma janela para digitar e ver respostas;
- executa programas, pesquisa e cria scripts;
- só o dono pode executar comandos protegidos;
- mostra CPU e memória na tela;
- tem botões de microfone e câmera;
- tem um símbolo animado estilo JARVIS.

Nunca peça segredos. A frase-senha não deve ser compartilhada.
```

## 5. Prompt para simular a apresentação

```text
Aja como um professor de POO me fazendo arguição sobre o projeto Orion.
Use o código que colei abaixo. Faça uma pergunta por vez, espere minha
resposta e depois me dê uma versão mais correta da resposta, se necessário.

Comece pela pergunta mais provável: explique como o Orion organiza as
responsabilidades usando classes e contratos.
```

## 6. Perguntas prováveis e resposta curta

**"Qual é a diferença entre abstração e encapsulamento aqui?"**
Abstração é o contrato (`Cerebro`, `Habilidade`). Encapsulamento é
guardar o estado interno dentro da classe e expor só o necessário.

**"Onde está o polimorfismo?"**
No `Roteador`: ele chama `executar()` em qualquer habilidade sem saber
qual é.

**"Como troca de cérebro sem quebrar tudo?"**
`CerebroEmCascata` tenta um cérebro por vez. Todos seguem o mesmo
contrato `Cerebro`.

**"Como testa sem microfone e câmera?"**
Injeção de dependência: os testes injetam `OuvidosFake`, `BocaFake` e
`VisaoFake`.

**"Visitante pode usar comandos?"**
Não. `Assistente.__responder_com_autorizacao()` bloqueia por voz e na
tela. Se o dono libera e um visitante aparece, a sessão é revogada.

**"A câmera desliga de verdade?"**
Sim. `Assistente.alternar_camera()` chama `Camera.parar()`, que encerra a
thread e solta o dispositivo.

**"Onde está o requisito de CPU e memória?"**
`orion/interface.py`, na classe `MedidorRecurso`.

**"E o símbolo animado?"**
`ReatorJarvis` desenha anéis, onda e núcleo conforme estado e áudio.

## 7. Roteiro de estudo para a noite anterior

1. Leia `main.py` e desenhe no papel quem monta quem.
2. Leia `orion/cerebro.py` e decore o nome das três classes.
3. Leia `orion/assistente.py` e marque onde o visitante é barrado.
4. Leia `orion/interface.py` e ache: CPU, memória, microfone, câmera,
   animação e conversa.
5. Rode os testes e leia os nomes que falham se você quebrar algo.
6. Faça a demonstração uma vez sozinho, cronômetro na mão.

## 8. Checklist antes de apresentar

- [ ] Sei explicar os 4 pilares: abstração, encapsulamento, herança e
      polimorfismo.
- [ ] Sei apontar 4 padrões no projeto: Strategy, Factory, Observer,
      Chain of Responsibility.
- [ ] Sei mostrar onde o dono é autenticado.
- [ ] Sei mostrar onde o visitante é bloqueado.
- [ ] Sei apontar CPU, memória, botões e símbolo animado.
- [ ] Sei rodar os testes e o teste da janela.
- [ ] Sei explicar como a interface não trava.

## 9. Versão HTML

Se quiser ler no navegador, use:

`GUIA_ESTUDO_POO_GEMINI.html`
</content>
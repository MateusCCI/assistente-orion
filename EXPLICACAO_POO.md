# Explicação de POO para apresentar o Orion

Roteiro de 6 a 8 minutos. A ideia central: **o Orion é um maestro que
tem peças intercambiáveis**. Cada peça tem um contrato e pode ser trocada
sem abrir o resto do programa.

## 1. Comece pela analogia (30 segundos)

> "Imaginem um robô montado com peças que encaixam por conectores.
> O microfone, a boca, o cérebro, a visão e o banco de rostos são peças.
> O Orion é o maestro: ele não sabe como o microfone funciona, só sabe
> ligar, desligar e pedir uma frase. Se eu trocar o cérebro Agnes pelo
> Gemini, o maestro nem percebe."

Tradução para os termos técnicos: isso é **abstração**, **polimorfismo**
e **injeção de dependência**.

## 2. Contrato primeiro (1 minuto)

Abra `orion/cerebro.py`.

```python
class Cerebro(ABC):
    @abstractmethod
    def responder(self, pergunta: str, historico: list[dict]) -> str: ...
```

Frase de defesa:

> "A classe abstrata diz O QUE precisa existir, nunca COMO. Qualquer
> cérebro novo precisa saber responder. O resto do projeto não muda."

Mostre rapidamente `AgnesCerebro`, `GeminiCerebro` e `EcoCerebro`.

## 3. Troca de peças sem cirurgia (1 minuto)

Abra `orion/cerebro.py` em `CerebroEmCascata`.

```python
for cerebro in self.__cerebros:
    try:
        return cerebro.responder(pergunta, historico)
    except Exception:
        continue
```

Fale:

> "É uma cascata: se a Agnes cair, ele tenta o Gemini. Se a internet
> cair, o modo Eco responde. A cascata chama o mesmo método sem saber
> qual objeto está ali dentro — isso é polimorfismo na prática."

## 4. Quem manda é o dono (1 minuto)

Abra `orion/assistente.py` em `__responder_com_autorizacao()`.

Fale:

> "Visitante pode conversar, mas não executa. Antes de abrir programa,
> pesquisar ou criar script, o Orion pergunta se quem falou é o dono.
> Se não for, ele recusa por voz e ainda escreve o bloqueio na tela."

Mostre em `testes/teste_orion.py`:

- `testa_visitante_conversa_mas_comando_e_negado`
- `testa_visitante_nao_herda_sessao_do_dono`
- `testa_senha_nao_aceita_pedaco`

Esse último é importante: prova que a senha não é um nome solto.

## 5. Reconhecimento facial (1 minuto)

Abra `orion/banco_pessoas.py` e `orion/visao.py`.

Fale:

> "A câmera acha o rosto com o Haar e o LBPH compara padrões de luz e
> sombra. Quando chega alguém desconhecido, o Orion pergunta o nome,
> usa o frame que já estava vendo e salva no banco. Depois ele retreina
> e reconhece a pessoa na volta."

Mostre `testa_visitante_volta_e_e_reconhecido`.

## 6. Interface moderna e threads (1 minuto)

Abra `orion/interface.py`.

Fale:

> "A janela não trabalha sozinha. O assistente roda em threads e manda
> eventos por uma fila. A janela consome essa fila e atualiza os campos.
> É o padrão Observer: a tela assina os eventos do assistente."

Aponte na tela:

- reator animado (`ReatorJarvis`);
- CPU e memória (`MedidorRecurso`);
- microfone e câmera com botões reais;
- conversa em texto.

## 7. Demonstração sugerida

1. Apareça na câmera: "Olá, <dono>."
2. Diga a frase de destravar do `.env`.
3. Peça: "que horas são?"
4. Peça: "abre a calculadora."
5. Peça: "pesquisa o que é polimorfismo."
6. Peça: "cria um script que soma dois números."
7. Chame alguém: cumprimento pelo nome, conversa liberada, comando negado.
8. Aponte CPU, memória, botões e reator.

## 8. Perguntas prováveis

**"É copiado?"**
> "Não. Todo o código está no histórico do git, com a IA como par de
> programação."

**"Por que tantas classes?"**
> "Cada peça tem um contrato. Eu troco o cérebro sem tocar no resto —
> e isso realmente aconteceu quando a chave da Agnes caiu."

**"E se a internet cair?"**
> "O reconhecimento facial, hora, abrir programas e autenticação são
> locais. A conversa livre cai para o modo Eco, mas os comandos continuam."

**"Como a janela não trava?"**
> "As threads fazem o trabalho pesado e entregam eventos por fila. Só a
> thread da interface mexe nos componentes visuais."

**"A câmera desliga mesmo?"**
> "Sim. O botão chama `Camera.parar()`, que encerra a thread e solta o
> dispositivo. Depois ele reabre a captura."
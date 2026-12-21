# Máquina de tráfego · Bot de análise de anúncios

Projeto de IA de tráfego pago da Mormaii (kimonos de jiu-jitsu e surfwear). Este repositório reúne o **Radar de concorrentes**: o bot que coleta os anúncios dos concorrentes, estima quais estão performando e transforma os padrões vencedores em roteiros para o motor de vídeo.

**Partes do projeto Máquina de tráfego**

1. Máquina de criativos: cria anúncios com IA a partir dos anúncios que mais performaram.
2. Tráfego pago Meta/Google: usa os anúncios que mais performaram no e-commerce e publica na Meta e no Google.
3. Tráfego pago e-commerce: painel com os dados do e-commerce e os anúncios que performaram.
4. Controle de influenciadores: anúncios de influenciadores que criam um lifestyle.
5. Tráfego pago e-commerce: leva os anúncios que performaram na Meta/Google para os e-commerces.

O Radar de concorrentes alimenta a parte 1 com o que funciona no nicho.

**O que tem neste repositório**

| Pasta | Conteúdo |
| --- | --- |
| `radar/`, `main.py`, `config.yaml` | O bot em Python (instruções abaixo) |
| `web/radar-teste/` | Site de teste: cadastro manual de anúncios, score, análise e roteiro com IA. Funciona como artifact do Claude, que fornece a IA e o banco de dados |
| `web/radar-prototipo/` | Protótipo navegável com dados fictícios, abre direto no navegador |
| `docs/relatorio-bot.md` | Relatório do projeto: fontes de dados, score, funções e próximas melhorias |
| `tests/` | Testes automáticos |

---

## Radar de concorrentes

Bot que coleta os anúncios dos concorrentes, estima quais estão performando, analisa os melhores com o Claude e gera roteiros para o motor de vídeo da Mormaii.

**Como funciona, todo dia:**

1. **Coleta.** Lê a Biblioteca de Anúncios da Meta (via Apify) e, se configurado, o TikTok. Também aceita anúncios cadastrados à mão em CSV, de qualquer plataforma.
2. **Histórico.** Guarda cada anúncio num banco local (`dados/radar.db`) e registra o estado dele a cada dia. É assim que o bot sabe o que sobreviveu, o que foi pausado e o que foi duplicado.
3. **Score de 0 a 100.** Calcula a nota por dias no ar, variações, posicionamentos, reativações e engajamento. Os pesos ficam no `config.yaml`.
4. **IA.** Os anúncios do topo vão para o Claude, que classifica o criativo nos 8 tipos da Mormaii e aponta gancho, oferta, prova, CTA e as objeções do público.
5. **Roteiro.** Gera o JSON para o motor de vídeo usando só as cenas do catálogo e as provas reais da marca.
6. **Relatório e alertas.** Gera um relatório em HTML, avisa quando um concorrente escala ou pausa um anúncio e, se você quiser, manda o resumo pelo Telegram.

---

### 1. Instalar (uma vez)

Você precisa do **Python 3.10 ou mais novo** ([python.org](https://www.python.org/downloads/); no Windows, marque "Add Python to PATH") e do **VS Code** com a extensão Python.

1. Descompacte a pasta e abra no VS Code: **Arquivo › Abrir pasta**.
2. Aceite a instalação das extensões recomendadas, se o VS Code sugerir.
3. Abra **Terminal › Executar tarefa… › Instalar dependências**. A tarefa cria o ambiente `.venv` e instala tudo.
4. Pressione `Ctrl+Shift+P`, digite **Python: Select Interpreter** e escolha o `.venv`.

Pelo terminal, sem as tarefas:

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Mac ou Linux
pip install -r requirements.txt
```

### 2. Testar sem chave nenhuma

Na aba **Executar e depurar** (`Ctrl+Shift+D`), escolha **"1. Testar com exemplos (sem chaves)"** e clique em ▶. Pelo terminal:

```bash
python main.py exemplo --sem-ia
```

O bot importa `dados/exemplo_anuncios.csv` (concorrentes fictícios), mostra o ranking no terminal e abre o relatório no navegador. Esse teste usa um banco separado (`dados/exemplo.db`) e não mistura os dados de exemplo com os reais.

### 3. Configurar as chaves

Copie `.env.example` para `.env` e preencha:

| Variável | Para quê | Onde conseguir |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | Análise, roteiros e resumo com IA | [console.anthropic.com](https://console.anthropic.com) |
| `APIFY_TOKEN` | Coleta da Biblioteca de Anúncios da Meta | [console.apify.com](https://console.apify.com/account/integrations) |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Opcional: resumo diário no Telegram | crie um bot com o @BotFather |

O `.env` tem senhas: não envie esse arquivo para ninguém nem para o GitHub. O `.gitignore` já o exclui.

### 4. Cadastrar os concorrentes

No `config.yaml`, troque os concorrentes de exemplo pelos reais. Para cada um:

1. Abra a [Biblioteca de Anúncios da Meta](https://www.facebook.com/ads/library/).
2. Escolha **Brasil** e **Todos os anúncios** e busque a página do concorrente.
3. Clique na página e copie o endereço do navegador para o campo `meta_url`.

O `config.yaml` também guarda os pesos do score, os tipos de criativo, as cenas do catálogo, as provas e a oferta padrão da Mormaii.

### 5. Usar

| Comando | O que faz |
| --- | --- |
| `python main.py rodar` | Rotina diária completa: coleta, análise do topo, relatório e alertas |
| `python main.py coletar` | Só coleta os anúncios |
| `python main.py importar arquivo.csv` | Importa anúncios cadastrados à mão (Google, Mercado Livre, prints) |
| `python main.py ranking` | Mostra o ranking no terminal, com o ID de cada anúncio |
| `python main.py analisar` | Analisa com IA o top 20 (`--top 5`, `--id meta:123`, `--forcar`) |
| `python main.py roteiro --top 3` | Gera roteiros a partir dos 3 primeiros (ou `--id meta:123`) |
| `python main.py relatorio` | Gera o relatório HTML (`--sem-ia` para pular o resumo da IA) |

Todos esses comandos também estão na aba **Executar e depurar** do VS Code.

**Onde ficam os resultados:**

- `saida/relatorio-AAAA-MM-DD.html` (para abrir no navegador) e a mesma informação em `.json`.
- `saida/roteiros/AAAA-MM-DD-titulo.json`: os roteiros para o motor de vídeo. A palavra de destaque vem entre asteriscos (`*mar*`), como o `render3.py` espera, e também no campo `destaque`.

### 6. Cadastrar anúncios à mão (CSV)

Use o mesmo formato de `dados/exemplo_anuncios.csv`, que abre no Excel. As colunas são estas:

`plataforma, concorrente, headline, texto, formato, inicio, fim, variacoes, posicionamentos, engajamento, oferta, link, imagem, comentarios`

- **Datas:** `AAAA-MM-DD` ou `DD/MM/AAAA`. Deixe `fim` vazio se o anúncio ainda está ativo.
- **Listas:** separe posicionamentos e comentários com `|`, por exemplo `Facebook|Instagram`.
- **Engajamento:** de 0 a 100. No TikTok, "top 10% CTR" equivale a cerca de 90. Sem dado, deixe vazio.
- **Imagem:** uma URL ou o caminho de um print no computador. A IA analisa a imagem junto com o texto.

### 7. Rodar todo dia automaticamente

**Windows:** abra o **Agendador de Tarefas** e use **Criar tarefa básica**, com gatilho diário (por exemplo, às 7h). Em **Ação › Iniciar um programa**, preencha:

- Programa: `C:\caminho\radar-concorrentes\.venv\Scripts\python.exe`
- Argumentos: `main.py rodar --nao-abrir`
- Iniciar em: `C:\caminho\radar-concorrentes`

**Mac ou Linux:** no `crontab -e`, adicione:

```
0 7 * * * cd /caminho/radar-concorrentes && .venv/bin/python main.py rodar --nao-abrir
```

O score fica mais confiável com o tempo. Depois de 2 a 4 semanas de coleta diária, o histórico mostra reativações, escaladas e pausas de verdade.

### Estrutura

```
main.py                 ponto de entrada
config.yaml             concorrentes, pesos do score e regras da marca
radar/coletores.py      Meta e TikTok (Apify) e importação de CSV
radar/db.py             banco SQLite e histórico diário
radar/score.py          cálculo do score
radar/ia.py             análise, roteiro e resumo com o Claude
radar/alertas.py        detecção de movimentos e envio pelo Telegram
radar/relatorio.py      relatório HTML e JSON
tests/                  testes (Terminal › Executar tarefa › Rodar testes)
```

### Limitações

- **Score.** É uma estimativa: nenhuma plataforma divulga vendas, gasto ou ROAS de anúncios comerciais de terceiros. Quando a conta de anúncios da Mormaii estiver conectada, compare o score com os resultados reais e ajuste os pesos no `config.yaml`.
- **Coleta da Meta.** Depende de um ator da Apify, que é um serviço pago por uso. Se o ator mudar os nomes dos campos, ajuste `normalizar_meta` em `radar/coletores.py`. A resposta original de cada anúncio fica salva no campo `bruto` do banco, para conferência.
- **TikTok.** O Creative Center organiza os anúncios por setor, e não por anunciante. Escolha um ator da Apify para o TikTok, informe no `config.yaml` (`apify_ator_tiktok`) e confira o mapeamento em `normalizar_tiktok`. Sem ator configurado, cadastre os anúncios do TikTok por CSV.
- **Google e Mercado Livre.** Por enquanto entram só por CSV.
- **Termos de uso.** Os termos da Meta restringem a coleta automatizada. Usar serviços de terceiros reduz o risco, mas avalie isso antes do uso comercial.

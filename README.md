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
| `web/radar-teste/` | Site de teste no formato de biblioteca de anúncios: busca com sugestão de anunciantes, filtros, cartões, página de cada concorrente, score, análise e roteiro com IA, relatório e cadastro. Funciona como artifact do Claude, que fornece a IA e o banco de dados |
| `web/radar-prototipo/` | Protótipo navegável com dados fictícios, abre direto no navegador |
| `docs/relatorio-bot.md` | Relatório do projeto: fontes de dados, score, funções e próximas melhorias |
| `docs/pesquisa-tiktok-mercadolivre-2026-12-21.md` | Concorrentes no TikTok e no Mercado Livre (21/12/2026) |
| `tests/` | Testes automáticos |

---

## Radar de concorrentes

Bot que coleta os anúncios dos concorrentes, estima quais estão performando, analisa os melhores com o Claude e gera roteiros para o motor de vídeo da Mormaii.

**Como funciona, todo dia:**

1. **Coleta.** Lê a Biblioteca de Anúncios da Meta (via Apify) e, se configurado, o TikTok. Também aceita anúncios cadastrados à mão em CSV, de qualquer plataforma.
2. **Histórico.** Guarda cada anúncio num banco local (`dados/radar.db`) e registra o estado dele a cada dia. É assim que o bot sabe o que sobreviveu, o que foi pausado e o que foi duplicado.
3. **Score de 0 a 100.** Calcula a nota por dias no ar (em escala logarítmica até 365 dias: 60 dias ≈ 70), tempo no ar comparado aos outros anúncios do mesmo anunciante, versões, posicionamentos, reativações e engajamento. Sinais sem dado, como o engajamento na Meta, ficam fora da conta e o peso é redistribuído. Os pesos ficam no `config.yaml`.

**Proteções da rotina diária (`rodar`):**

- Um anúncio só é marcado como pausado se a coleta daquele concorrente trouxe pelo menos 80% dos anúncios ativos da coleta anterior (`cobertura_minima_pausa`). Assim, uma coleta que falha no meio não "pausa" anúncios que continuam no ar.
- Versões do mesmo criativo (mesmo `collationId` na Meta) viram um anúncio só, com o número de versões somado.
- Cada concorrente ganha uma nova tentativa quando a coleta falha.
- Tudo o que aparece no terminal fica gravado em `dados/logs/AAAA-MM-DD.log`.
- O banco é copiado para `dados/backup/` a cada 7 dias, e só as 8 cópias mais recentes ficam guardadas.
- Se a rotina quebrar, ou se a coleta tiver problemas, o aviso vai pelo Telegram (se configurado).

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

### 3b. API oficial da Meta (opcional, sem custo)

A Biblioteca de Anúncios passou a mostrar anúncios comerciais veiculados no Brasil e criados a partir de 22/10/2026. Se a API oficial também liberar esses anúncios para o seu token, o bot coleta a Meta sem a Apify.

1. Confirme sua identidade em https://www.facebook.com/ID.
2. Crie um app em https://developers.facebook.com/apps.
3. No Graph API Explorer (https://developers.facebook.com/tools/explorer), gere um token de usuário para o app e troque por um de longa duração.
4. Coloque o token em `META_ACCESS_TOKEN` no `.env`.
5. Rode **"Testar API da Meta"** no VS Code, ou `python main.py testar-api`.

O teste busca "kimono" e "jiu jitsu" no Brasil, mostra quantos anúncios vieram, quantos foram criados a partir de 22/10/2026, de quais páginas e com quais campos. Ele não grava nada. Se der certo, a coleta passa a usar a API sozinha (`fonte_meta: "auto"` no `config.yaml`); se não der, continua usando a Apify.

O token expira. Quando a API responder erro 190, gere outro. O link que a API devolve para ver o anúncio leva o token, então o bot guarda no lugar o link público da Biblioteca.

### 4. Cadastrar os concorrentes

O `config.yaml` já vem com os 17 concorrentes do levantamento de 21/12/2026: Voūk, Suerte, Panzer Army, KVRA, Keiko, Kingz, Koral, Atama, Venum, Hyperfly, Shoyoroll, Tatami Fightwear, Albino & Preto, Grap Fightwear, Rip Curl, Quiksilver e Billabong. Onze deles têm links de anúncios (`meta_anuncios`). Na primeira coleta, o bot descobre a página de cada um e anota o `meta_url` em `dados/paginas_descobertas.txt`; copie esse link para o `config.yaml` e, daí em diante, a coleta traz todos os anúncios da página.

Os 27 anúncios de referência do levantamento estão em `dados/referencias_2026-12-21.csv`. Para começar o histórico com eles:

```bash
python main.py importar dados/referencias_2026-12-21.csv
```

Eles usam o mesmo ID da coleta automática, então a coleta seguinte atualiza esses anúncios em vez de duplicá-los.

Em 21/12/2026 também foram procurados no TikTok e no Mercado Livre:

- O campo `tiktok_conta` de cada concorrente guarda a conta encontrada. A coleta do TikTok usa essa conta quando `tiktok_busca` está vazio. Na época, a Vouk tinha 71,6 mil seguidores, a Venum Brasil 46,2 mil e a Panzer Army 12,9 mil; a conta de jiu-jitsu da Mormaii tinha 13.
- O campo `mercadolivre_busca` guarda o termo de busca de cada marca no Mercado Livre. Akira e Dragão entraram na lista porque lideram a busca "kimono" com preços de entrada.
- `dados/mercadolivre_2026-12-21.csv` tem 12 produtos de concorrentes vistos no Mercado Livre, com preço e nota. Neles, `inicio` é a data em que foram vistos, não a de publicação. Importe com `python main.py importar dados/mercadolivre_2026-12-21.csv`.

Para os concorrentes ainda sem link (Keiko, Kingz, Koral, Atama, Venum e Albino & Preto), ou para trocar de concorrente:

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
| `python main.py roteiro --top 3` | Gera roteiros a partir dos 3 primeiros (ou `--id meta:123`); com `--video`, também renderiza o MP4 |
| `python main.py relatorio` | Gera o relatório HTML (`--sem-ia` para pular o resumo da IA) |
| `python main.py exportar` | Gera `saida/radar-export.json` para o botão "Importar do bot" do site |
| `python main.py testar-api` | Testa a API oficial da Biblioteca de Anúncios com o seu token |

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

### 7b. Rodar na nuvem, sem o seu computador (GitHub Actions)

O arquivo `.github/workflows/radar-diario.yml` roda a rotina todo dia às 06:17 de Brasília, nos servidores do GitHub.

1. **Chaves:** no repositório, abra **Settings › Secrets and variables › Actions › New repository secret** e cadastre:
   - `META_ACCESS_TOKEN` ou `APIFY_TOKEN`: coleta da Meta (obrigatório);
   - `ANTHROPIC_API_KEY`: análise e roteiros com IA (sem ela, a rotina roda sem IA);
   - `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID`: resumo e avisos no celular (opcional).
2. **Teste:** na aba **Actions**, abra "Radar diário" e clique em **Run workflow**. Em poucos minutos chega o resumo no Telegram.
3. **Rotina:** a partir daí, ela roda sozinha todo dia.

**Onde ficam os dados:**
- **Banco:** `dados/radar.db` fica no cache do GitHub Actions, que não aparece para quem visita o repositório. O cache some se ficar 7 dias sem uso, mas como a rotina é diária ele se renova. Na primeira rodada, o banco começa com os 27 anúncios de referência e os 12 do Mercado Livre.
- **Relatórios:** o relatório HTML, o `radar-export.json` para o site e o log aparecem para download em cada rodada da aba Actions. Isso só vale se o repositório for **privado**. Em repositório público, eles não são salvos, porque qualquer pessoa poderia baixar as análises e as sugestões de criativo.
- **Recomendação:** torne o repositório privado em **Settings › General › Change visibility**.

**Levar os dados para o site:** baixe o `radar-export.json` da rodada, abra o site de teste na aba **Relatório** e use **Importar do bot**. Anúncios novos são criados, os existentes são atualizados, e os prints e análises feitos no site são mantidos.

**Motor de vídeo:** o `render3.py` e o catálogo de cenas ficam no seu computador, então a renderização roda só lá. Preencha `motor_video` no `config.yaml` e use `python main.py roteiro --top 3 --video`.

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

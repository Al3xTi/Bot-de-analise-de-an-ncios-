# Relatório: bot de análise de anúncios de concorrentes

18/12/2026

## Resumo

O bot monitora todos os dias os anúncios dos concorrentes na Meta, no TikTok, no Google e no Mercado Livre e dá a cada um uma nota de 0 a 100. A nota estima quais anúncios estão performando, já que nenhuma plataforma mostra vendas, gasto ou ROAS de terceiros.

Os anúncios mais bem avaliados passam por uma análise de IA, que os classifica nos 8 tipos de criativo da base Mormaii. O bot então gera um roteiro JSON pronto para o motor de vídeo. Assim, a máquina de criativos passa a produzir anúncios a partir do que funciona no nicho, e não só do que parece bom.

## A performance real dos concorrentes não é pública

Nenhuma plataforma revela vendas, gasto, impressões ou ROAS dos anúncios comerciais de outras empresas. Por isso o bot mede sinais indiretos, que revelam o que o próprio concorrente decidiu manter, escalar ou pausar.

A lógica é simples: ninguém mantém por 60 dias, nem duplica em seis versões, um anúncio que dá prejuízo. Um anúncio que entra e sai do ar em 4 dias, por outro lado, provavelmente foi um teste que falhou.

O score é uma estimativa e não substitui dados reais. Quando a conta de anúncios da Mormaii for conectada, o bot compara o score com o resultado dos criativos próprios e recalibra os pesos.

## Fontes de dados por plataforma

O TikTok é a única fonte que publica métricas de performance. As demais mostram só o criativo e as datas, e o bot calcula o resto.

| Plataforma | Fonte | O que entrega | Métricas de performance | Limitação |
| --- | --- | --- | --- | --- |
| TikTok | [Creative Center, Top Ads](https://ads.tiktok.com/business/creativecenter/inspiration/topads) | Vídeo, marca, setor, objetivo, landing page | Curtidas, faixa de CTR, nível de orçamento | Só aparecem anúncios que o anunciante autorizou |
| Meta (Facebook e Instagram) | [Biblioteca de Anúncios](https://www.facebook.com/ads/library/) | Texto, criativo, data de início e fim, posicionamentos | Nenhuma | A API oficial só cobre anúncios comerciais que alcançaram a UE; para o Brasil, é preciso coletar o site ou usar serviço pago |
| Google | [Central de Transparência de Anúncios](https://adstransparency.google.com/) | Criativos por anunciante, formato, período | Nenhuma | Sem API oficial para anúncios comerciais |
| Mercado Livre | Buscas e produtos patrocinados | Posição na busca, preço, vendidos, avaliações | Vendidos e avaliações (indiretas) | Não tem biblioteca de anúncios |

Serviços como Apify e SerpApi vendem esses dados já estruturados. Para uso comercial, eles são mais seguros que um scraper próprio, porque os termos da Meta restringem a coleta automatizada.

## Como o bot funciona

1. **Coletor.** Visita cada fonte para a lista de concorrentes cadastrada e baixa os anúncios ativos: texto, imagem ou vídeo, data de início, posicionamentos e link de destino.
2. **Banco de histórico.** Registra cada anúncio todos os dias. É o histórico que mostra o que sobreviveu, o que foi pausado e o que foi duplicado.
3. **Score.** Dá a nota de 0 a 100 a partir dos sinais da seção seguinte.
4. **Análise de IA.** Só os anúncios do topo, cerca de 20 por semana, passam pelo Claude, que identifica o tipo de criativo, o gancho dos primeiros 2 segundos, a oferta, a prova e o CTA.
5. **Relatório e alertas.** Envia um alerta diário quando um concorrente escala um criativo novo e monta um painel semanal com ranking, padrões e ofertas.

## Score de performance

O score é uma média ponderada de cinco sinais, cada um convertido para uma escala de 0 a 100. O tempo no ar pesa mais porque é o sinal mais confiável na Meta.

```
score = 0,30·D + 0,10·A + 0,25·V + 0,15·P + 0,10·R + 0,10·E
```

Sinais sem dado ficam fora da conta, e o peso deles é redistribuído entre os outros.

| Sinal | Peso | Como vira 0 a 100 | Por que indica performance |
| --- | --- | --- | --- |
| D: dias no ar | 30% | Escala logarítmica até 365 dias (7 dias ≈ 35, 60 ≈ 70, 180 ≈ 88) | Ninguém mantém no ar um anúncio que dá prejuízo |
| A: tempo comparado à marca | 10% | Percentil entre os anúncios do mesmo anunciante (3 ou mais) | Uma marca que troca tudo toda semana e outra que deixa tudo meses no ar são medidas pela própria régua |
| V: variações do mesmo criativo | 25% | 6 variações ou mais = 100 | Duplicar é sinal de que o criativo está sendo escalado |
| P: posicionamentos | 15% | 3 ou mais = 100 | Rodar em tudo indica que o anúncio passou da fase de teste |
| R: reativações | 10% | 2 reativações ou mais = 100 | Um criativo que volta ao ar já foi validado |
| E: engajamento ou CTR | 10% | Faixa de CTR do TikTok ou engajamento visível; fora da conta quando não há dado | Mostra a resposta do público |

Leitura: 70 ou mais indica um provável vencedor, de 45 a 69 um anúncio em validação, e abaixo de 45 um provável teste. Os pesos ficam no `config.yaml`.

## Funções adicionais

- **Roteiro para o motor de vídeo.** O bot pega o padrão vencedor, escolhe cenas equivalentes no catálogo de 130 cenas da Mormaii e entrega o roteiro JSON no formato do renderizador.
- **Comentários dos anúncios.** Agrupa as dúvidas e objeções do público, como encolhimento, tabela de tamanho e prazo de entrega. Cada uma vira gancho ou prova.
- **Ofertas e preços.** Registra preço, desconto, parcelamento, frete e cupom da landing page de cada anúncio e avisa quando mudam.
- **Termômetro de investimento.** Acompanha o número de anúncios ativos por concorrente e monta o calendário de cada um.
- **Concorrentes novos.** Busca por palavra-chave e avisa quando surge um anunciante com volume alto.
- **Influenciadores.** Identifica os atletas em anúncios de parceria paga e mede quais geram anúncios com score alto.
- **Transcrição de áudio.** Transcreve as falas dos vídeos dos concorrentes e dos vídeos da Mormaii.
- **Calibração com dados reais.** Compara o score com CTR, CPA e ROAS dos criativos da Mormaii e ajusta os pesos.

## Próximas melhorias

1. **Feito em 23/12/2026:** pausas só com coleta completa, versões agrupadas pelo `collationId`, engajamento fora da conta quando não há dado, log, novas tentativas, aviso de falha, backup do banco, tempo no ar em escala logarítmica e comparação dentro do anunciante.
2. **Score mais justo:** reconhecer o mesmo criativo em várias plataformas; calibrar com os anúncios da Mormaii.
3. **Análise melhor:** extrair quadros e transcrever a fala dos vídeos; coletar comentários e preços; reduzir o custo da IA com reanálise seletiva e processamento em lote.
4. **Fechar o ciclo:** chamar o `render3.py` com o roteiro gerado; ligar o painel web ao banco; registrar o resultado dos criativos produzidos.

## Riscos

- A Meta restringe a coleta automatizada nos termos de uso; usar serviços de terceiros reduz esse risco.
- O score é uma estimativa até ser calibrado com dados reais.
- Os sites mudam de layout e podem quebrar o coletor, que precisa de manutenção.

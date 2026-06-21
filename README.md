# Utawarerumono: Prelude to the Fallen — Tradução PT-BR

Ferramentas + projeto para traduzir **Utawarerumono: Prelude to the Fallen** (Steam)
para português do Brasil, usando o **texto em inglês como base**. A engine é a mesma
dos outros Utawarerumono (*Mask of Deception / Mask of Truth*), então as ferramentas
devem servir para eles também.

> Você não precisa redistribuir nenhum arquivo do jogo. O build lê os arquivos
> originais da sua instalação e gera os arquivos já traduzidos em `dist/`, prontos
> para copiar para a pasta do jogo.

## Como funciona (resumo técnico)

O texto exibido na tela **não** está nos scripts (`ScriptEvent/*.BIN`, que têm só a
lógica + japonês). Ele vem de uma base de mensagens central:

```
Data/DataBase2.sdat   →  ScriptTextData_*.bin  (1 por bloco de script)
     cada linha tem 4 colunas de idioma:  ja · ko · zh · EN   (← nossa base)
```

A build em inglês mostra a coluna **EN**. Traduzimos o inglês para pt-BR e regravamos
por cima dessa coluna.

A fonte do inglês **não vinha com acentos** (ç, ã, é…), então:
- o atlas de glifos fica em `Data/ENG/Texture/font.tex` (256×256, comprimido LZSS);
- as métricas (qual char → qual retângulo no atlas) ficam num bloco **BMFont** dentro
  do `.exe`. O patch adiciona 25 glifos acentuados (compostos da letra-base do jogo +
  o diacrítico nativo `^ ~ \` " ,`), **sem alterar o tamanho do .exe** (cresce a tabela
  de chars e encolhe a de kerning na mesma medida).

## Requisitos

- Python 3.10+
- `pip install -r requirements.txt`  (Pillow + numpy)

## Uso rápido

```bash
# 1. coloque este projeto dentro da pasta do jogo (ou ajuste game_dir no config.json)
# 2. instale as dependências (uma vez só)
pip install -r requirements.txt

# 3. COMANDO PRINCIPAL: gera tudo (texto + fonte), checa a largura das linhas e
#    instala no jogo. Feche o jogo antes (o .exe é sobrescrito).
python tools/build.py apply

# 4. para traduzir: edite o campo "pt" nos arquivos tl/*.json e rode apply de novo
python tools/build.py stats            # progresso da tradução
python tools/linecheck.py --fix        # requebra linhas largas demais (opcional)

# voltar o jogo ao original
python tools/build.py restore
```

> **Em outro PC (clone e usar):** instale o jogo, coloque a pasta do projeto dentro
> dele e rode `python tools/build.py apply`. No jogo, deixe o idioma de **TEXTO em
> inglês**. O primeiro `apply` captura automaticamente os arquivos originais (que
> viram o backup do `restore`), então rode-o numa **instalação limpa**. Se o jogo já
> tiver sido modificado, use *Verificar integridade dos arquivos* na Steam antes.

`config.json` define onde está o jogo:

```json
{ "game_dir": "..", "exe_name": "Utawarerumono Prelude to the Fallen.exe", "text_source": "database2" }
```

`game_dir` é relativo à raiz do projeto. O padrão `".."` funciona quando o projeto
está dentro da pasta do jogo. Os originais são cacheados em `work/originals/` (esse é
o backup; a pasta do jogo não recebe arquivos `.orig`).

## Como traduzir

Edite `tl/ScriptTextData_*.json`. Cada linha:

```json
{ "id": 0, "ref_ja": "『おと～‥‥さん？』", "en": "Da... ddy?", "pt": "Pa... pai?" }
```

- preencha **`pt`** com a tradução; `en` é a base, `ref_ja` é referência.
- `pt` vazio → mantém o inglês no jogo (tradução parcial é segura).
- quebra de linha: use `\n` (ou quebra real); o build normaliza para o formato
  da engine.
- preserve marcações de ruby `[kanji*leitura]` e códigos como `①②` quando houver.

## Limite de linha (caixa de texto)

A fonte do diálogo é **proporcional**, então o limite de cada linha é medido em
**largura (pixels)**, não em número de caracteres. Calibrado no Mask of Truth:

- Cada segmento de texto entre `\n` deve caber em **~775 px** (fonte de 26 px) —
  essa é a linha mais cheia observada que ainda cabe numa fila só.
- Guia rápido: ~**55–60 caracteres** por linha (palavras estreitas como `i`/`l`/`.`
  cabem mais; largas como `m`/`W`/maiúsculas cabem menos).
- A caixa mostra até **3 filas**; quebre falas longas com `\n` (no máximo ~3
  segmentos por fala, senão estoura para fora da caixa).

Verifique automaticamente (usa os `xadvance` reais da fonte do jogo):

```bash
python tools/linecheck.py          # lista as linhas acima de 775 px
python tools/linecheck.py 760      # com um limite mais conservador
```

## Ferramentas (`tools/`)

| Arquivo | Função |
|---------|--------|
| `build.py`        | orquestrador (build / install / apply / restore / extract / stats) |
| `sdat.py`         | (des)empacota o container `.sdat` ("Filename/Pack") |
| `dbd_text.py`     | extrai/reinjeta o texto dos `ScriptTextData_*.bin` (formato DBD) |
| `tex_tool.py`     | decodifica/recodifica `.tex` (LZSS + RGBA) |
| `exe_font.py`     | adiciona glifos acentuados ao BMFont do `.exe` + pinta no `font.tex` |
| `linecheck.py`    | avisa linhas de tradução largas demais para a caixa de texto |
| `sdat_unpacker.exe` | desempacotador de `.sdat` (útil para explorar outros jogos) |

`reference/` = código C# do **AquaPlusEditor** (marcussacana) usado como referência de
formato. `research/` = scripts de análise/engenharia reversa (documentam o caminho,
inclusive becos sem saída como editar o `Font.fnt`, que NÃO é a fonte de render).

## Outros Utawarerumono (mesma engine)

As ferramentas são agnósticas ao jogo. Para outro título:
1. aponte `config.json` → `game_dir` para a pasta dele;
2. `python tools/build.py extract` para gerar um `tl/` novo a partir do texto dele;
3. traduza e `build`/`install` como acima.

(O `tl/` deste repo é específico do *Prelude*.)

## Créditos

- Formatos de arquivo: **AquaPlusEditor** de [marcussacana](https://github.com/marcussacana/AquaPlusEditor).
- Localização do bloco BMFont no executável: análise auxiliar via GPT.

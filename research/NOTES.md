# Notas de engenharia reversa

Scripts exploratórios usados para descobrir os formatos. Não fazem parte do build —
ficam aqui como documentação do caminho (e ajudam a portar para outros jogos).

| Arquivo | O que faz |
|---------|-----------|
| `explore_stsc.py` | dump de strings dos scripts `.BIN` (STSC) |
| `font_tool.py`    | parser do `Font.fnt` ("Table") |
| `font_patch.py`   | **beco sem saída**: editar `Font.fnt` (ver abaixo) |

## Descobertas-chave

1. **O texto de tela vem de `DataBase2.sdat` → `ScriptTextData_*.bin`**, não dos
   scripts `ScriptEvent/*.BIN`. 4 colunas de idioma por linha (ja/ko/zh/en); a coluna
   `en` é a base da tradução.

2. **Editar `Font.fnt` NÃO afeta o render.** O `Font.fnt` (atlas 1792×1504 + métricas)
   é essencialmente ignorado para o inglês. Mudar a contagem de glifos dele faz o jogo
   crashar; edição in-place não surte efeito. (`font_patch.py` documenta essa tentativa.)

3. **A fonte real do inglês é `Data/ENG/Texture/font.tex`** (256×256, LZSS) + um bloco
   **BMFont binário dentro do `.exe`** (nome "KoreanPGDM", 121 chars, ordenados por
   codepoint — o jogo faz busca binária). É lá que adicionamos os acentos
   (`tools/exe_font.py`): novos chars têm que entrar **em ordem** e o bloco precisa
   manter o tamanho (trocamos kerning pairs por char entries). O `.exe` é x86, sem DRM
   da Steam, sem assinatura PE — patch direto funciona.

4. **Quebra de linha** na engine é o literal `\n` (bytes 5C 6E), não newline real.

> Aviso: editar o `.exe` pode ser revertido por "Verificar integridade" / updates da
> Steam. Nesse caso, rode `python tools/build.py apply` de novo.

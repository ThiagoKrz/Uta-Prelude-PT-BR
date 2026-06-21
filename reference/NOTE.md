# Referência de formatos — AquaPlusEditor

Os arquivos `.cs` aqui são do projeto **AquaPlusEditor** de marcussacana:
https://github.com/marcussacana/AquaPlusEditor

Foram usados apenas como **referência** para entender os formatos da engine AquaPlus
(STSC/CSTS, DBD, PAK, FNT, TEX, LZ77/LZSS). Não fazem parte do build; nossas
ferramentas em `../tools/` reimplementam o necessário em Python.

Crédito e licença pertencem ao autor original. Consulte o repositório acima.

| Arquivo | Formato |
|---------|---------|
| `CSTS.cs` | scripts `.BIN` ("STSC") |
| `DBD.cs`  | bases de dados (`ScriptTextData_*.bin`, etc.) |
| `PAK.cs`  | container PAK/sdat |
| `FNT.cs`  | fonte `.fnt` ("Table") — métricas + atlas embutido |
| `TEX.cs`  | texturas `.tex` (+ LZSS, swizzle Morton) |
| `LZ77.cs` | compressão |
| `StructStream.cs` | leitura/escrita binária |

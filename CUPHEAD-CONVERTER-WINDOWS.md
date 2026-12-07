# Conversor Cuphead 3DS para Windows

O executável `Cuphead3DS-Converter.exe` é uma interface gráfica portátil para Windows 10/11. Ele usa a instalação local do Cuphead para inventariar AssetBundles, exportar sprites, converter PNG para T3X usando `tex3ds.exe`, copiar o preview 3DSX e preparar a SD virtual do Azahar.

## Baixar o EXE

Abra a execução mais recente do workflow **Cuphead asset tools**:
https://github.com/rodaich/cuphead3ds/actions/workflows/cuphead-tools.yml

Abra a execução concluída e baixe o artefato `cuphead3ds-windows-converter`. Extraia e execute `Cuphead3DS-Converter.exe`.

## Requisitos externos

- Cuphead instalado localmente pela Steam (ou selecione a pasta que contém `Cuphead_Data`).
- `tex3ds.exe` do devkitPro. O programa permite selecionar o executável; ele não é redistribuído dentro do conversor.
- O arquivo `cuphead_preview.3dsx`, baixado do artefato de preview:
  https://github.com/rodaich/cuphead3ds/actions/runs/47929342599
- Azahar instalado. Se a pasta SD virtual não for detectada, selecione manualmente a pasta `sdmc` do perfil do emulador.

## Uso

1. Selecione a instalação do Cuphead.
2. Selecione a pasta de saída.
3. Selecione `tex3ds.exe`.
4. Selecione `cuphead_preview.3dsx`.
5. Selecione a pasta SD virtual do Azahar.
6. Clique em **Converter e preparar Azahar**.
7. Ao terminar, abra o Azahar e carregue `sdmc/3ds/Cuphead3DS/cuphead_preview.3dsx` por **File > Load File...**.

O programa gera `cuphead-build-report.json` na pasta de saída e mostra o log durante a conversão.

## Limites conhecidos

- O EXE automatiza a conversão de assets e a preparação do emulador; não recompila o renderer 3DS.
- A conversão PNG→T3X depende de `tex3ds.exe`, fornecido separadamente pelo devkitPro.
- O preview atual é um protótipo de renderização e movimentação, não o jogo Cuphead completo.
- O executável não inclui, baixa nem distribui os arquivos proprietários do Cuphead.

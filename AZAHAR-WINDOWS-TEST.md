# Testar o Cuphead 3DS no Azahar (Windows)

Este fluxo prepara a pasta SD virtual do Azahar com os assets extraídos localmente e abre o emulador. O Azahar aceita homebrew `.3dsx`; o executável precisa dos arquivos `.t3x` e do manifesto na SD virtual.

## 1. Gerar os assets do Cuphead

Na raiz do repositório, no PowerShell:

```powershell
py -m pip install UnityPy Pillow
py tools\builder_cli.py cuphead check
py tools\builder_cli.py cuphead probe
py tools\builder_cli.py cuphead build --output build\cuphead3ds --max-sprites 500
```

O Cuphead precisa estar instalado localmente pela Steam. Para converter sprites em `.t3x`, instale o tex3ds do devkitPro e deixe-o no PATH.

## 2. Obter o executável 3DSX

Opção A: compile localmente com devkitPro configurado:

```powershell
make -C cuphead_preview
```

Opção B: baixe o artefato `cuphead-native-preview-3dsx` da execução aprovada do GitHub Actions:
https://github.com/rodaich/cuphead3ds/actions/runs/47929342599

Extraia o ZIP e localize `cuphead_preview.3dsx`.

## 3. Preparar automaticamente o Azahar

Execute na raiz do repositório. Se usou a opção B, informe o caminho do executável extraído:

```powershell
powershell -ExecutionPolicy Bypass -File tools\cuphead_builder\prepare_azahar_test.ps1 -Preview3dsxPath "C:\CAMINHO\cuphead_preview.3dsx"
```

Se o `.3dsx` já estiver em `build\cuphead3ds\sdcard\3ds\Cuphead3DS\`, omita `-Preview3dsxPath`.

O script:
- valida o manifesto e a presença dos sprites convertidos;
- copia os arquivos para `%APPDATA%\Azahar\sdmc\3ds\Cuphead3DS\`;
- tenta abrir o Azahar instalado;
- mostra o caminho exato do `.3dsx` para abrir.

Se o Azahar estiver em modo portátil ou usar outra pasta de dados, informe-a com `-AzaharUserData "CAMINHO\DA\PASTA\DE\DADOS"`.

## 4. Abrir o protótipo

No Azahar, selecione **File > Load File...** e abra `cuphead_preview.3dsx` no caminho mostrado pelo script.

Controles do protótipo:
- D-pad esquerda/direita: mover
- A: saltar
- B: disparar projéteis visuais
- X: dash
- START: sair

## O que este teste cobre

É um teste de inicialização do homebrew, carregamento de texturas T3X, renderização e controles/movimentação básica. Ainda não é o jogo completo: não há fases, inimigos funcionais, bosses, colisões de combate, áudio, menus ou progressão. O FPS no Azahar não substitui a validação no New Nintendo 3DS XL físico.

## Diagnóstico

Depois do teste, envie:
- `build\cuphead3ds\cuphead-build-report.json`;
- uma captura de tela do Azahar;
- qualquer mensagem de erro exibida ou log gerado pelo emulador.


## Verificar a abertura sem baixar o jogo

Na aba **Actions**, selecione **Cuphead original opening**, execute o
workflow manualmente na branch `feat/cuphead-diagnostic-driven-builder`
e marque `synthetic_only`. Esse modo roda os testes nativos da abertura,
incluindo 10.000 quadros simulados de reuso dos alvos da câmera. Não acessa
a instalação privada. Um resultado verde aqui **não** confirma captura no
Azahar nem execução do Cuphead. Para checar o jogo original, deixe a opção
desmarcada.

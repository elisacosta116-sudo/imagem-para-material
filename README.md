# Imagem para Material Corona

Transforma qualquer imagem (foto, arquivo ou URL direta) em um material **Corona Renderer 15** pronto para o **3ds Max**:
cor sem luz embutida, rugosidade, normal, repetição sem emenda, tamanho real em cm e um `CoronaPhysicalMtl` já configurado.

Funciona como **skill do [Claude Code](https://claude.com/claude-code)** (você pede em português e ele roda tudo) ou direto pela linha de comando.

![Fluxo: imagem → limpeza → repetição → mapas PBR → script .ms → 3ds Max](docs/fluxo.svg)

## Como funciona

| Etapa | O que acontece |
|---|---|
| 1. Entrada | Arquivo local ou URL direta de imagem (`.jpg`, `.png`, `.webp`). `--recorte` pega só um trecho de uma foto maior. |
| 2. Limpeza | Remove gradiente de luz, vinheta e sombra (delight) e evita pretos absolutos no albedo. |
| 3. Repetição | Texturas livres (madeira, concreto, pedra) se repetem misturando as bordas. Padrões (azulejo, papel de parede) usam `--periodo auto`: acha o período do desenho, faz a média de todas as cópias e devolve um tile perfeito. |
| 4. Mapas | `_cor` (sRGB), `_rugosidade`, `_normal` (OpenGL) e `_altura`, mais uma `_prancha` para conferir emendas. |
| 5. Script | Gera `material_<nome>.ms` com `CoronaPhysicalMtl`, `CoronaBitmap` em escala real e `CoronaNormal`. |
| 6. 3ds Max | Selecione os objetos e rode o script (Scripting > Run Script). Ele aplica o material, cria UVW real-world, coloca no slot ativo e salva uma biblioteca `.mat`. Nada é salvo no `.max`; Ctrl+Z desfaz. |

## Requisitos

- 3ds Max 2027 + Corona Renderer 15 (as propriedades usadas foram conferidas nessa versão)
- Python 3.10+ com `pip install pillow numpy scipy`

## Uso

```powershell
# textura livre
python scripts\imagem_para_material.py foto_carvalho.jpg --nome "Carvalho claro" --tipo madeira --tamanho-cm 100

# padrão repetido (tamanho = largura de UMA repetição do desenho)
python scripts\imagem_para_material.py papel.jpg --nome "Papel de parede" --tipo veludo --periodo auto --tamanho-cm 26

# ladrilho glossy: depois de gerar, deixa a peça brilhante e o rejunte rebaixado e fosco
python scripts\imagem_para_material.py ladrilho.webp --nome "Ladrilho hidraulico" --tipo ceramica --periodo auto --tamanho-cm 40
python scripts\ajustar_ladrilho.py "<saída>\Materiais_Corona\Ladrilho_hidraulico" Ladrilho_hidraulico 2
```

Principais opções: `--tipo` (madeira, madeira_laqueada, mdf_fosco, marmore, granito, pedra, concreto, tijolo, ceramica, metal,
metal_polido, tecido, veludo, couro, cortica, generico), `--tamanho-cm`, `--periodo auto`, `--recorte x0,y0,x1,y1`,
`--sem-tile`, `--delight 0..1`, `--bump`, `--max-px`.

A saída vai para `Documentos\Materiais_Corona` (ou para a pasta da variável de ambiente `IMAGEM_MATERIAL_SAIDA`).

### Prévia sem abrir o 3ds Max

```powershell
.\scripts\preview_material.ps1 -Material "<material_x.ms>" -Out "previa.png"
```

Renderiza esfera, caixa e plano com o material usando o `3dsmaxbatch` (Corona, ~25 s). Não rode com outro 3ds Max aberto.

### Como skill do Claude Code

Copie a pasta para `~/.claude/skills/imagem-para-material/` e peça, por exemplo:
*"transforme esta foto em um material Corona de mármore com 60 cm"*. O `SKILL.md` descreve o fluxo e as conferências.

## O que foi verificado no Corona 15

- Nomes reais em `CoronaPhysicalMtl`: `baseColor`, `baseTexmap`, `baseRoughness`, `baseRoughnessTexmap`, `baseIor`,
  `metalnessMode` (1 = metal), `baseBumpTexmap`, `sssAmount`, `sheenAmount`. Não existem `roughness`, `IOR` ou `metalness`.
- `CoronaBitmap` com `realWorldScale = true`: `uvwScale` é o tamanho de uma repetição em unidades da cena.
- O Corona lê rugosidade e normal como dado linear sozinho; só a cor é sRGB.
- O normal é gerado em convenção OpenGL; no `CoronaNormal` use `flipGreen = true`.

## Limites

- A rugosidade é estimada pela luminosidade da foto, não é medida de brilho real.
- Fotos com perspectiva, reflexo forte ou baixa resolução geram texturas piores. Prefira fotos frontais, com luz difusa, acima de 1500 px.
- Imagens da internet têm direitos autorais: use para estudo/visualização ou prefira fontes livres (ambientCG, Poly Haven).

"""Pos-processo para ladrilho glossy: tile quadrado, rejunte detectado e rebaixado,
superficie lisa e brilhante, rejunte fosco. Uso: python -I ajustar_ladrilho.py <pasta> <nome> [n_pecas]"""
import sys, json
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

pasta, nome = Path(sys.argv[1]), sys.argv[2]
N = int(sys.argv[3]) if len(sys.argv) > 3 else 2       # pecas por repeticao (cada eixo)
T = 2048                                                 # resolucao final

cor = Image.open(pasta / f"{nome}_cor.png").convert("RGB").resize((T, T), Image.LANCZOS)
c = np.asarray(cor).astype(np.float32) / 255

# rejunte: claro e sem saturacao, alinhado em linhas retas -> perfil por coluna/linha
lum = c.mean(-1)
sat = c.max(-1) - c.min(-1)
branco = (lum > 0.80) & (sat < 0.06)


def linhas(perfil):
    # posicoes de rejunte: N linhas igualmente espacadas; acha o deslocamento que maximiza o perfil
    passo = T / N
    melhor = max(range(int(passo)), key=lambda o: sum(perfil[int(o + k * passo) % T] for k in range(N)))
    return [(melhor + k * passo) % T for k in range(N)]


px = branco.mean(0)
py = branco.mean(1)
lx, ly = linhas(px), linhas(py)

# largura do rejunte: pixels contiguos com perfil alto em volta da linha
def largura(perfil, pos):
    # tira a base (petalas brancas tambem contam) e mede onde o pico passa da metade
    base = ndi.median_filter(perfil, 81, mode="wrap")
    q = perfil - base
    i = max(range(int(pos) - 4, int(pos) + 5), key=lambda k: q[k % T])
    w = v = 0
    while q[(i + w + 1) % T] > 0.5 * q[i] and w < 30: w += 1
    while q[(i - v - 1) % T] > 0.5 * q[i] and v < 30: v += 1
    return w + v + 1

wx = np.median([largura(px, p) for p in lx]); wy = np.median([largura(py, p) for p in ly])
meia = max(wx, wy, 4) / 2.0

# distancia (px, com wrap) ate o rejunte mais proximo
xs = np.arange(T)
dx = np.min([np.abs((xs - p + T / 2) % T - T / 2) for p in lx], 0)
dy = np.min([np.abs((xs - p + T / 2) % T - T / 2) for p in ly], 0)
d = np.minimum(dx[None, :], dy[:, None])

bisel = meia * 1.6                                       # borda arredondada da peca
rej = np.clip((meia + 0.5 - d), 0, 1)                    # mascara do rejunte (antialias)
t = np.clip((d - meia) / bisel, 0, 1)
alt = np.where(d <= meia, 0.0, 0.25 + 0.75 * np.sin(t * np.pi / 2))  # rejunte fundo, bisel curvo

# leve ondulacao da peca (ceramica nao e espelho plano) - ruido de baixa frequencia com wrap
rng = np.random.default_rng(7)
onda = ndi.gaussian_filter(rng.standard_normal((T, T)), T / 40, mode="wrap")
onda /= np.abs(onda).max() + 1e-6
alt = np.clip(alt + 0.015 * onda * (alt > 0.99), 0, 1)

# cor: rejunte limpo, cinza claro uniforme
cor_rej = np.array([0.80, 0.79, 0.76], np.float32)
c2 = c * (1 - rej[..., None]) + cor_rej * rej[..., None]

# rugosidade: peca glossy (0.06 com variacao sutil), rejunte fosco (0.75)
var = ndi.gaussian_filter(rng.standard_normal((T, T)), 6, mode="wrap")
var = var / (np.abs(var).max() + 1e-6)
rug = 0.06 + 0.025 * var
rug = rug * (1 - rej) + 0.75 * rej
rug = np.clip(ndi.gaussian_filter(rug, 0.7, mode="wrap"), 0, 1)

# normal OpenGL (Y+), mesmo formato da skill; escala em pixels do bisel
h = alt * (meia * 1.2)
gx = ndi.correlate1d(h, [-0.5, 0, 0.5], axis=1, mode="wrap")
gy = ndi.correlate1d(h, [-0.5, 0, 0.5], axis=0, mode="wrap")
nx, ny, nz = -gx, gy, np.ones_like(gx)
L = np.sqrt(nx * nx + ny * ny + nz * nz)
nor = np.stack([nx / L, ny / L, nz / L], -1) * 0.5 + 0.5

u8 = lambda a: (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)
Image.fromarray(u8(c2)).save(pasta / f"{nome}_cor.png")
Image.fromarray(u8(rug)).save(pasta / f"{nome}_rugosidade.png")
Image.fromarray(u8(nor)).save(pasta / f"{nome}_normal.png")
Image.fromarray(u8(alt)).save(pasta / f"{nome}_altura.png")

# prancha: cor 2x2 | rugosidade | normal | altura
m = 512
pc = Image.fromarray(u8(c2)).resize((m, m))
pr = Image.new("RGB", (m * 2 + m * 2, m * 2), "white")
pr.paste(Image.fromarray(np.tile(u8(c2), (2, 2, 1))).resize((m * 2, m * 2)), (0, 0))
pr.paste(Image.fromarray(u8(rug)).convert("RGB").resize((m, m)), (m * 2, 0))
pr.paste(Image.fromarray(u8(nor)).resize((m, m)), (m * 3, 0))
pr.paste(Image.fromarray(u8(alt)).convert("RGB").resize((m, m)), (m * 2, m))
crop = 256  # zoom no cruzamento de rejunte
cx, cy = int(lx[0]), int(ly[0])
z = np.roll(np.roll(u8(nor), -cy + crop // 2, 0), -cx + crop // 2, 1)[:crop, :crop]
pr.paste(Image.fromarray(z).resize((m, m), Image.NEAREST), (m * 3, m))
pr.save(pasta / f"{nome}_prancha.png")

info = dict(linhas_x=[round(v, 1) for v in lx], linhas_y=[round(v, 1) for v in ly],
            rejunte_px=round(meia * 2, 1), resolucao=T, pecas=N)
print("AJUSTE", json.dumps(info))

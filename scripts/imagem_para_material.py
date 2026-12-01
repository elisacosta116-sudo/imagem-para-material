"""Transforma uma imagem (arquivo local ou URL direta) em um material Corona 15 pronto para o 3ds Max.

Gera: mapa de cor (sem iluminacao embutida, repetivel), rugosidade, normal, altura, uma prancha de
conferencia e o script .ms que cria o CoronaPhysicalMtl ja configurado.

uso: python -I imagem_para_material.py <arquivo-ou-url> --nome "Carvalho claro" [--tipo madeira]
     [--tamanho-cm 100] [--recorte x0,y0,x1,y1] [--sem-tile] [--delight 0.7] [--bump 1.0]
     [--saida DIR] [--ms-dir DIR]
"""
import argparse, json, os, re, shutil, sys, tempfile, unicodedata
import urllib.error, urllib.parse, urllib.request
import numpy as np
from PIL import Image, ImageOps
from scipy import ndimage as ndi
from scipy.signal import find_peaks

Image.MAX_IMAGE_PIXELS = 120_000_000
MAX_DOWNLOAD = 80 * 1024 * 1024
MS_DIR_PADRAO = os.environ.get("IMAGEM_MATERIAL_SAIDA") or os.path.join(os.path.expanduser("~"), "Documents", "Materiais_Corona")

# rug=(min,max) faixa de rugosidade; bump=intensidade relativa do relevo; tam=largura real da imagem (cm)
TIPOS = {
    "madeira_laqueada": dict(rug=(0.10, 0.25), ior=1.5, metal=0, bump=0.3, tam=100, sss=0.0, sheen=0.0,
                             kw="laca laqueado laqueada lacquer verniz gloss"),
    "mdf_fosco": dict(rug=(0.55, 0.68), ior=1.5, metal=0, bump=0.25, tam=30, sss=0.0, sheen=0.0,
                      kw="fosco matte melamina melaminico bp unicolor"),
    "madeira":   dict(rug=(0.38, 0.68), ior=1.5, metal=0, bump=0.8, tam=100, sss=0.0, sheen=0.0,
                      kw="madeira wood carvalho oak nogueira walnut mdf pinho pine freijo ipe teca teak ripado compensado"),
    "marmore":   dict(rug=(0.04, 0.16), ior=1.56, metal=0, bump=0.15, tam=120, sss=0.12, sheen=0.0,
                      kw="marmore marble quartzito onix onyx calacatta carrara"),
    "granito":   dict(rug=(0.12, 0.30), ior=1.55, metal=0, bump=0.25, tam=60, sss=0.0, sheen=0.0, kw="granito granite"),
    "pedra":     dict(rug=(0.45, 0.85), ior=1.5, metal=0, bump=1.2, tam=60, sss=0.0, sheen=0.0,
                      kw="pedra stone travertino arenito slate ardosia limestone calcario"),
    "concreto":  dict(rug=(0.45, 0.80), ior=1.45, metal=0, bump=1.0, tam=100, sss=0.0, sheen=0.0,
                      kw="concreto concrete cimento cement microcimento"),
    "tijolo":    dict(rug=(0.70, 0.95), ior=1.45, metal=0, bump=1.4, tam=100, sss=0.0, sheen=0.0, kw="tijolo brick"),
    "ceramica":  dict(rug=(0.08, 0.30), ior=1.5, metal=0, bump=0.3, tam=60, sss=0.0, sheen=0.0,
                      kw="ceramica porcelanato tile azulejo"),
    "metal_polido": dict(rug=(0.05, 0.18), ior=1.5, metal=1, bump=0.1, tam=60, sss=0.0, sheen=0.0,
                         kw="latao brass cobre copper ouro gold bronze cromo chrome polido"),
    "metal":     dict(rug=(0.28, 0.50), ior=1.5, metal=1, bump=0.3, tam=60, sss=0.0, sheen=0.0,
                      kw="metal aco inox steel aluminio aluminum escovado brushed"),
    "veludo":    dict(rug=(0.60, 1.00), ior=1.4, metal=0, bump=1.6, tam=53, sss=0.0, sheen=0.3,
                      kw="veludo velvet aveludado papel parede wallpaper"),
    "tecido":    dict(rug=(0.80, 1.00), ior=1.4, metal=0, bump=1.0, tam=40, sss=0.0, sheen=0.35,
                      kw="tecido fabric linho linen estofado"),
    "couro":     dict(rug=(0.45, 0.70), ior=1.45, metal=0, bump=1.2, tam=40, sss=0.0, sheen=0.0, kw="couro leather"),
    "cortica":   dict(rug=(0.75, 0.95), ior=1.4, metal=0, bump=1.5, tam=60, sss=0.0, sheen=0.0, kw="cortica cork"),
    "generico":  dict(rug=(0.35, 0.75), ior=1.5, metal=0, bump=0.6, tam=60, sss=0.0, sheen=0.0, kw=""),
}


def sair(msg):
    print("ERRO: " + msg)
    sys.exit(2)


def sem_acento(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")


def slug(s):
    s = re.sub(r"[^A-Za-z0-9]+", "_", sem_acento(s)).strip("_")
    return s or "material"


def detectar_tipo(nome):
    n = " " + sem_acento(nome).lower() + " "
    for t, d in TIPOS.items():
        for k in d["kw"].split():
            if k in n:
                return t
    return "generico"


# ---------------------------------------------------------------- entrada
def baixar(url, tmpdir):
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https"):
        sair("so aceito http/https")
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept": "image/*,*/*;q=0.5"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            ctype = r.headers.get("Content-Type", "").split(";")[0].strip().lower()
            if ctype.startswith("text/") or "html" in ctype or "json" in ctype:
                sair("esse link e uma PAGINA (%s), nao a imagem. Abra a imagem, clique com o botao direito > "
                     "'Copiar endereco da imagem' (termina em .jpg/.png/.webp) ou salve o arquivo e passe o caminho." % ctype)
            dados = bytearray()
            while True:
                bloco = r.read(1 << 20)
                if not bloco:
                    break
                dados += bloco
                if len(dados) > MAX_DOWNLOAD:
                    sair("arquivo maior que 80 MB")
    except urllib.error.HTTPError as e:
        sair("o site recusou o download (HTTP %d). Salve a imagem no computador e passe o caminho do arquivo." % e.code)
    except urllib.error.URLError as e:
        sair("falha de rede: %s" % e.reason)
    ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/tiff": ".tif",
           "image/bmp": ".bmp"}.get(ctype, os.path.splitext(u.path)[1] or ".img")
    path = os.path.join(tmpdir, "origem" + ext)
    with open(path, "wb") as f:
        f.write(dados)
    return path


def carregar(fonte, tmpdir):
    if re.match(r"^https?://", fonte, re.I):
        path = baixar(fonte, tmpdir)
    else:
        path = os.path.abspath(fonte)
        if not os.path.isfile(path):
            sair("arquivo nao encontrado: " + path)
    try:
        im = Image.open(path)
        im.load()
    except Exception as e:
        sair("nao consegui abrir como imagem (%s)" % e)
    im = ImageOps.exif_transpose(im)
    if im.mode.startswith("I"):
        a = np.asarray(im, dtype=np.float32)
        a = a / (65535.0 if a.max() > 255 else 255.0)
        im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).convert("RGB")
    elif im.mode in ("RGBA", "LA", "P", "PA"):
        im = im.convert("RGBA")
        fundo = Image.new("RGB", im.size, (128, 128, 128))
        fundo.paste(im, mask=im.split()[3])
        im = fundo
    else:
        im = im.convert("RGB")
    return im, path


def recortar(im, spec):
    try:
        v = [float(x) for x in spec.split(",")]
        assert len(v) == 4
    except Exception:
        sair("--recorte precisa ser x0,y0,x1,y1 (fracoes 0-1 ou pixels)")
    w, h = im.size
    if max(v) <= 1.0:
        v = [v[0] * w, v[1] * h, v[2] * w, v[3] * h]
    x0, y0, x1, y1 = [int(round(c)) for c in v]
    if x1 - x0 < 16 or y1 - y0 < 16:
        sair("recorte pequeno demais")
    return im.crop((x0, y0, x1, y1))


# ---------------------------------------------------------------- processamento
def srgb2lin(a):
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def lin2srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= 0.0031308, a * 12.92, 1.055 * np.power(a, 1 / 2.4) - 0.055)


def lowfreq(a, frac, wrap):
    h, w = a.shape
    s = 256.0 / max(h, w)
    sw, sh = max(8, int(round(w * s))), max(8, int(round(h * s)))
    peq = np.asarray(Image.fromarray(a.astype(np.float32)).resize((sw, sh), Image.BOX))
    peq = ndi.gaussian_filter(peq, max(1.0, frac * max(sw, sh)), mode="wrap" if wrap else "reflect")
    return np.asarray(Image.fromarray(peq.astype(np.float32)).resize((w, h), Image.BICUBIC))


LUMA = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)


def remover_iluminacao(lin, forca, wrap):
    lum = lin @ LUMA
    low = lowfreq(lum, 0.12, wrap)
    ganho = np.clip(lum.mean() / np.maximum(low, 1e-4), 0.4, 2.5)
    ganho = 1 + forca * (ganho - 1)
    out = lin * ganho[..., None]
    out *= lum.mean() / max((out @ LUMA).mean(), 1e-6)
    p = np.percentile(out @ LUMA, 99.5)
    if p > 0.85:
        out *= 0.85 / p
    return piso_albedo(out)


def piso_albedo(lin, minimo=0.012):
    lum = lin @ LUMA
    k = np.clip(minimo / np.maximum(lum, 1e-6), 1.0, 6.0)[..., None]
    return np.maximum(lin * k, 0.0015)


def tile_eixo(a, eixo):
    n = a.shape[eixo]
    desl = np.roll(a, n // 2, axis=eixo)
    forma = [1] * a.ndim
    forma[eixo] = n
    d = np.minimum(np.arange(n) + 0.5, n - np.arange(n) - 0.5)
    t = np.clip(d / (0.2 * n), 0, 1)
    m = (t * t * (3 - 2 * t)).reshape(forma).astype(np.float32)
    mu = a.mean(axis=(0, 1), keepdims=True)
    misto = a * m + desl * (1 - m)
    norma = np.maximum(np.sqrt(m * m + (1 - m) ** 2), 0.7071)
    return mu + (misto - mu) / norma


def tornar_tile(a):
    return tile_eixo(tile_eixo(a, 1), 0)


def _msd(img, dy, dx):
    d = img - ndi.shift(img, (dy, dx), order=1, mode="constant", cval=np.nan)
    m = np.isfinite(d)
    m[:, :6] = False
    m[:, -6:] = False
    m[:6, :] = False
    m[-6:, :] = False
    return float(np.mean(d[m] ** 2)) if m.any() else 1e9


def _refinar(img, p0, eixo, faixa, passo):
    melhor = (1e9, p0)
    for p in np.arange(p0 - faixa, p0 + faixa + 1e-9, passo):
        v = _msd(img, 0, -p) if eixo == "x" else _msd(img, -p, 0)
        if v < melhor[0]:
            melhor = (v, p)
    return melhor[1]


def detectar_periodo(gray):
    """Acha o periodo horizontal e vertical (em px, sub-pixel) de um padrao que se repete. None se nao achar."""
    esc = min(1.0, 900.0 / max(gray.shape))
    g = np.asarray(Image.fromarray(gray.astype(np.float32)).resize(
        (max(32, round(gray.shape[1] * esc)), max(32, round(gray.shape[0] * esc))), Image.BOX)) if esc < 1 else gray
    h, w = g.shape
    g0 = (g - g.mean()).astype(np.float32)
    F = np.fft.rfft2(g0, s=(2 * h, 2 * w))
    ac = np.fft.irfft2(F * np.conj(F), s=(2 * h, 2 * w))
    Fu = np.fft.rfft2(np.ones_like(g0), s=(2 * h, 2 * w))
    ov = np.fft.irfft2(Fu * np.conj(Fu), s=(2 * h, 2 * w))
    acn = ac / np.maximum(ov, 1) / (g0.var() + 1e-9)
    res = []
    for perfil, eixo in ((acn[0, :int(w * 0.85)], "x"), (acn[:int(h * 0.85), 0], "y")):
        pk, _ = find_peaks(perfil, prominence=0.04)
        pk = [p for p in pk if p >= 24]
        if not pk:
            return None
        vmax = max(perfil[p] for p in pk)
        p0 = next(p for p in pk if perfil[p] >= 0.6 * vmax)
        p = _refinar(g, float(p0), eixo, max(3.0, 0.025 * p0), 0.1)
        if esc < 1:
            p = _refinar(gray, p / esc, eixo, 1.5, 0.1)
        res.append(p)
    return res[0], res[1]


def restaurar_contraste(tile, ref):
    """A media de copias nao perfeitamente alinhadas achata o contraste: devolve ao tile a distribuicao de luminosidade da foto."""
    lt = (tile @ LUMA).ravel()
    lr = (ref @ LUMA).ravel()
    qs = np.linspace(0, 100, 257)
    qt = np.percentile(lt, qs)
    qr = np.percentile(lr, qs)
    qt = np.maximum.accumulate(qt + np.arange(qt.size) * 1e-9)
    novo = np.interp((tile @ LUMA), qt, qr)
    k = np.clip(novo / np.maximum(tile @ LUMA, 1e-5), 0.2, 6.0)[..., None]
    out = tile * k
    lum_o = (out @ LUMA)[..., None]
    lum_r = (ref @ LUMA)[..., None]
    cro = float(np.abs(out - lum_o).mean())
    crr = float(np.abs(ref - lum_r).mean())
    fator = float(np.clip(crr / max(cro, 1e-6), 0.8, 1.6))
    return np.maximum(lum_o + fator * (out - lum_o), 0)


def dobrar_periodo(lin, px, py, tile_px, nitidez):
    """Reamostra para periodos inteiros e faz a media de todas as copias do padrao: tile perfeito e menos ruido."""
    h, w = lin.shape[:2]
    ref = lin
    wt = int(tile_px)
    fx = wt / px
    ht = min(4096, int(round(py * fx)))
    fy = ht / py
    bw, bh = int(round(w * fx)), int(round(h * fy))
    grande = np.stack([np.asarray(Image.fromarray(lin[..., c].astype(np.float32)).resize((bw, bh), Image.LANCZOS))
                       for c in range(3)], -1)
    ny, nx = -(-bh // ht), -(-bw // wt)
    pad = np.zeros((ny * ht, nx * wt, 3), dtype=np.float32)
    cnt = np.zeros((ny * ht, nx * wt, 1), dtype=np.float32)
    pad[:bh, :bw] = grande
    cnt[:bh, :bw] = 1
    soma = pad.reshape(ny, ht, nx, wt, 3).sum(axis=(0, 2))
    n = cnt.reshape(ny, ht, nx, wt, 1).sum(axis=(0, 2))
    tile = np.maximum(soma / np.maximum(n, 1), 0)
    if nitidez > 0:
        s = lin2srgb(tile).astype(np.float32)
        borrado = ndi.gaussian_filter(s, (1.6, 1.6, 0), mode="wrap")
        tile = srgb2lin(np.clip(s + nitidez * (s - borrado), 0, 1))
    tile = restaurar_contraste(tile.astype(np.float32), ref)
    return piso_albedo(tile.astype(np.float32), 0.006), int(n.min()), int(n.max())


def mapa_altura(lin, wrap):
    ls = lin2srgb(lin @ LUMA).astype(np.float32)
    ls = ndi.gaussian_filter(ls, 0.8, mode="wrap" if wrap else "reflect")
    hp = ls - lowfreq(ls, 0.04, wrap)
    return np.clip(0.5 + hp / (5 * (hp.std() + 1e-6)), 0, 1).astype(np.float32), ls


def mapa_normal(altura, forca, wrap):
    modo = "wrap" if wrap else "nearest"
    dx = ndi.correlate1d(altura, [-0.5, 0, 0.5], axis=1, mode=modo)
    dy = ndi.correlate1d(altura, [-0.5, 0, 0.5], axis=0, mode=modo)
    mag = np.sqrt(dx * dx + dy * dy)
    k = (0.6 * forca) / (np.percentile(mag, 90) + 1e-6)
    nx, ny, nz = -dx * k, dy * k, np.ones_like(dx)
    L = np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx / L, ny / L, nz / L], -1) * 0.5 + 0.5


def mapa_rugosidade(ls, rmin, rmax, wrap):
    p5, p95 = np.percentile(ls, [5, 95])
    P = np.clip((ls - p5) / max(p95 - p5, 1e-4), 0, 1)
    r = rmax - (rmax - rmin) * P
    return ndi.gaussian_filter(r, 1.0, mode="wrap" if wrap else "reflect").astype(np.float32)


def u8(a):
    return (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)


def prancha(cor, rug, nor, alt, destino):
    t = 512
    th = max(64, round(t * cor.height / cor.width))

    def mini(a):
        return a.resize((t, th), Image.LANCZOS)
    cor_s = mini(cor)
    tile = Image.new("RGB", (2 * t, 2 * th))
    for i in range(2):
        for j in range(2):
            tile.paste(cor_s, (i * t, j * th))
    folha = Image.new("RGB", (4 * t, 2 * th), (30, 30, 30))
    folha.paste(tile, (0, 0))
    for idx, im in enumerate([cor, rug.convert("RGB"), nor, alt.convert("RGB")]):
        folha.paste(mini(im), (2 * t + (idx % 2) * t, (idx // 2) * th))
    folha.save(destino)


# ---------------------------------------------------------------- script do 3ds Max
def msstr(s):
    return s.replace("\\", "\\\\").replace('"', '\\"')


TEMPLATE_MS = r'''-- {nome_mtl}: material Corona gerado a partir de imagem
-- Fonte: {fonte}
-- Como usar: Scripting > Run Script. Aplica na SELECAO atual (se houver) e deixa o material no slot ativo
-- do Material Editor. Nao salva o .max. Para mudar o tamanho real da textura, edite LARG_CM e rode de novo.

global CM_SILENCIOSO
(
    local LOGFILE = "{log}"
    local logS = stringStream ""
    local NOMEMTL = "{nome_mtl}"
    local PASTA = "{pasta}"
    local LARG_CM = {larg_cm}
    local ALT_CM = {alt_cm}
    local APLICAR_UVW = true
    local mtl, mUn, larg, alt, bC, bR, bN, nrm, objs, o, lib

    fn mkBmp arq larg alt = (
        local bm = CoronaBitmap filename:arq
        bm.realWorldScale = true
        bm.uvwScale = [larg, alt, 1]
        bm
    )

    try (
        undo "Material de imagem" on (
            mUn = units.decodeValue "1m"
            larg = (LARG_CM / 100.0) * mUn
            alt = (ALT_CM / 100.0) * mUn

            mtl = CoronaPhysicalMtl name:NOMEMTL
            mtl.baseColor = color {cor_r} {cor_g} {cor_b}
            mtl.baseIor = {ior}
            mtl.metalnessMode = {metal}

            bC = mkBmp (PASTA + "{f_cor}") larg alt
            mtl.baseTexmap = bC
            mtl.baseTexmapOn = true

            bR = mkBmp (PASTA + "{f_rug}") larg alt
            mtl.baseRoughness = 1.0
            mtl.baseRoughnessTexmap = bR
            mtl.baseRoughnessTexmapOn = true
            mtl.baseRoughnessMapAmount = 1.0

            bN = mkBmp (PASTA + "{f_nor}") larg alt
            nrm = CoronaNormal()
            nrm.normalMap = bN
            nrm.multiplier = 1.0
            nrm.flipGreen = true
            mtl.baseBumpTexmap = nrm
            mtl.baseBumpTexmapOn = true
            mtl.baseBumpMapAmount = 1.0
{extras}
            format "Material criado: %\n" mtl.name to:logS

            try (meditMaterials[activeMeditSlot] = mtl) catch (format "slot: %\n" (getCurrentException()) to:logS)

            objs = selection as array
            format "Objetos na selecao: %\n" objs.count to:logS
            for o in objs do (
                o.material = mtl
                if APLICAR_UVW do (
                    if hasProperty o "realWorldMapSize" do o.realWorldMapSize = true
                    if hasProperty o "mapcoords" do o.mapcoords = true
                    if (classof o) == Editable_Poly do (
                        if not (polyop.getMapSupport o 1) do addModifier o (Uvwmap maptype:4 realWorldMapSize:true)
                    )
                    if (classof o) == Editable_mesh do (
                        if not (meshop.getMapSupport o 1) do addModifier o (Uvwmap maptype:4 realWorldMapSize:true)
                    )
                )
            )

            try (
                lib = materialLibrary mtl
                saveTempMaterialLibrary lib (PASTA + "{slug}.mat")
                format "Biblioteca salva: %{slug}.mat\n" PASTA to:logS
            ) catch (format "biblioteca .mat nao salva: %\n" (getCurrentException()) to:logS)
        )
        if (CM_SILENCIOSO != true) do (
            if objs.count == 0 then (
                messageBox ("Material '" + NOMEMTL + "' criado no slot ativo do Material Editor.\nNenhum objeto selecionado: arraste o material para o objeto.") title:"Material de imagem"
            ) else (
                messageBox ("Material '" + NOMEMTL + "' aplicado em " + (objs.count as string) + " objeto(s).") title:"Material de imagem"
            )
        )
    ) catch (
        format "ERRO: %\n" (getCurrentException()) to:logS
        if (CM_SILENCIOSO != true) do messageBox ("Erro: " + (getCurrentException())) title:"Material de imagem"
    )
    (dotNetClass "System.IO.File").WriteAllText LOGFILE (logS as string)
)
'''


def gerar_ms(p, ms_path):
    extras = ""
    if p["sheen"] > 0:
        extras += ("            mtl.sheenAmount = %.2f\n            mtl.sheenRoughness = 0.5\n"
                   "            mtl.sheenColor = color %d %d %d\n" % (p["sheen"], *p["sheen_cor"]))
    if p["sss"] > 0:
        extras += "            mtl.sssAmount = %.2f\n            mtl.sssRadius = 0.6\n" % p["sss"]
    txt = TEMPLATE_MS.format(
        nome_mtl=p["nome_mtl"], fonte=msstr(p["fonte"]).replace("\n", " "), log=msstr(p["log"]),
        pasta=msstr(p["pasta"] + os.sep), larg_cm="%.2f" % p["larg_cm"], alt_cm="%.2f" % p["alt_cm"],
        cor_r=p["cor"][0], cor_g=p["cor"][1], cor_b=p["cor"][2], ior=p["ior"], metal=p["metal"],
        f_cor=p["arquivos"]["cor"], f_rug=p["arquivos"]["rugosidade"], f_nor=p["arquivos"]["normal"],
        extras=extras, slug=p["slug"])
    with open(ms_path, "w", encoding="utf-8") as f:
        f.write(txt)


# ---------------------------------------------------------------- principal
def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("fonte")
    ap.add_argument("--nome", required=True)
    ap.add_argument("--tipo", default="auto", choices=["auto"] + list(TIPOS))
    ap.add_argument("--tamanho-cm", type=float, default=None, help="largura REAL que a imagem cobre, em cm")
    ap.add_argument("--recorte", default=None)
    ap.add_argument("--sem-tile", action="store_true")
    ap.add_argument("--periodo", default="nenhum", choices=["nenhum", "auto"],
                    help="auto: para PADROES que se repetem (papel de parede, azulejo, tecido jacquard): acha o periodo do "
                         "desenho e dobra a foto sobre ele. --tamanho-cm passa a ser a largura de UMA repeticao horizontal")
    ap.add_argument("--tile-px", type=int, default=1024, help="largura do tile no modo --periodo")
    ap.add_argument("--nitidez", type=float, default=0.7, help="realce no modo --periodo (0 desliga)")
    ap.add_argument("--delight", type=float, default=0.7)
    ap.add_argument("--bump", type=float, default=1.0)
    ap.add_argument("--max-px", type=int, default=4096)
    ap.add_argument("--saida", default=None)
    ap.add_argument("--ms-dir", default=MS_DIR_PADRAO)
    a = ap.parse_args()

    tipo = detectar_tipo(a.nome) if a.tipo == "auto" else a.tipo
    cfg = TIPOS[tipo]
    nome_slug = slug(a.nome)
    saida = os.path.join(a.saida or os.path.join(a.ms_dir, "Materiais_Corona"), nome_slug)
    os.makedirs(saida, exist_ok=True)
    os.makedirs(a.ms_dir, exist_ok=True)

    tmpdir = tempfile.mkdtemp(prefix="corona_img_")
    try:
        im, origem = carregar(a.fonte, tmpdir)
        shutil.copy2(origem, os.path.join(saida, nome_slug + "_origem" + os.path.splitext(origem)[1]))
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    avisos = []
    if a.recorte:
        im = recortar(im, a.recorte)
    w, h = im.size
    if max(w, h) > a.max_px:
        s = a.max_px / max(w, h)
        im = im.resize((max(16, round(w * s)), max(16, round(h * s))), Image.LANCZOS)
        w, h = im.size
    if max(w, h) < 1024:
        avisos.append("imagem pequena (%dx%d): a textura vai aparecer borrada de perto; prefira >= 1500 px." % (w, h))
    if w / h > 3 or h / w > 3:
        avisos.append("imagem muito alongada: a repeticao pode ficar estranha; considere --recorte.")

    tile = not a.sem_tile
    periodo = None
    lin = srgb2lin(np.asarray(im, dtype=np.float32) / 255.0)
    if a.delight > 0:
        lin = remover_iluminacao(lin, min(a.delight, 1.0), False)
    if a.periodo == "auto":
        per = detectar_periodo(lin @ LUMA)
        if per is None or per[0] > 0.6 * w or per[1] > 0.6 * h:
            sair("nao achei um padrao que se repita pelo menos ~2 vezes nos dois sentidos. Use --recorte para pegar mais "
                 "repeticoes, ou tire --periodo (textura continua: madeira, concreto) ou use --sem-tile.")
        lin, cmin, cmax = dobrar_periodo(lin, per[0], per[1], a.tile_px, a.nitidez)
        h, w = lin.shape[:2]
        tile = True
        periodo = [round(per[0], 2), round(per[1], 2)]
        avisos.append("periodo detectado: %.1f x %.1f px na foto; tile %dx%d px, cada ponto = media de %d a %d copias."
                      % (per[0], per[1], w, h, cmin, cmax))
    elif tile:
        lin = piso_albedo(tornar_tile(lin))

    altura, ls = mapa_altura(lin, tile)
    normal = mapa_normal(altura, cfg["bump"] * a.bump, tile)
    rug = mapa_rugosidade(ls, cfg["rug"][0], cfg["rug"][1], tile)

    cor_img = Image.fromarray(u8(lin2srgb(lin)))
    rug_img = Image.fromarray(u8(rug))
    nor_img = Image.fromarray(u8(normal))
    alt_img = Image.fromarray(u8(altura))
    arq = {"cor": nome_slug + "_cor.png", "rugosidade": nome_slug + "_rugosidade.png",
           "normal": nome_slug + "_normal.png", "altura": nome_slug + "_altura.png"}
    cor_img.save(os.path.join(saida, arq["cor"]))
    rug_img.save(os.path.join(saida, arq["rugosidade"]))
    nor_img.save(os.path.join(saida, arq["normal"]))
    alt_img.save(os.path.join(saida, arq["altura"]))
    prev = os.path.join(saida, nome_slug + "_prancha.png")
    prancha(cor_img, rug_img, nor_img, alt_img, prev)

    larg_cm = a.tamanho_cm or cfg["tam"]
    alt_cm = larg_cm * h / w
    media = (np.asarray(cor_img, dtype=np.float32).reshape(-1, 3).mean(0)).round().astype(int).tolist()

    brilho = [int(round(c + (255 - c) * 0.2)) for c in media]
    p = dict(nome=a.nome, nome_mtl=("IM_" + nome_slug), slug=nome_slug, tipo=tipo, fonte=a.fonte,
             larg_cm=larg_cm, alt_cm=alt_cm, cor=media, ior=cfg["ior"], metal=cfg["metal"], sss=cfg["sss"],
             sheen=cfg["sheen"], sheen_cor=brilho, periodo_px=periodo,
             rugosidade=list(cfg["rug"]), resolucao=[w, h], tile=tile, pasta=saida,
             arquivos=arq, log=os.path.join(a.ms_dir, "material_%s_log.txt" % nome_slug), avisos=avisos)
    ms_path = os.path.join(a.ms_dir, "material_%s.ms" % nome_slug)
    gerar_ms(p, ms_path)
    with open(os.path.join(saida, nome_slug + "_parametros.json"), "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, indent=2)

    print("OK tipo=%s resolucao=%dx%d tile=%s tamanho_real=%.0fx%.0f cm cor_media=%s" % (
        tipo, w, h, tile, larg_cm, alt_cm, media))
    print("PASTA: " + saida)
    print("PRANCHA: " + prev)
    print("SCRIPT: " + ms_path)
    for av in avisos:
        print("AVISO: " + av)


if __name__ == "__main__":
    main()

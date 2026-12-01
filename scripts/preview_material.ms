-- preview_material.ms : renderiza esfera + caixa + plano com um material gerado por imagem_para_material.py
-- Roda no 3dsmaxbatch SEM cena (nao toca em nenhum .max). Argumentos (-mxsString chave:valor):
--   mat  = caminho do material_<nome>.ms gerado          (obrigatorio)
--   out  = png de saida                                  (obrigatorio)
--   luz  = intensidade do sol e do ceu (padrao 0.06)
--   tempo = segundos de render (padrao 25)
-- Grava <out>.txt com STATUS: OK ou ERRO.
global CM_SILENCIOSO = true
(
    fn pega a k padrao = if HasDictValue a k then a[k] else padrao

    local a = maxOps.mxsCmdLineArgs
    local matArq = pega a #mat undefined
    local outArq = pega a #out undefined
    local luz = (pega a #luz "0.03") as float
    local tempo = (pega a #tempo "25") as float
    local logS = stringStream ""
    local pl, bx, es, skyObj, sun, tg, cam, rp, bmp

    try (
        if matArq == undefined or outArq == undefined do throw "faltam argumentos mat e out"
        renderers.current = CoronaRenderer()
        rp = renderers.current
        rp.progressive_timeLimit = (tempo * 1000) as integer
        rp.progressive_passLimit = 0
        rp.denoise_filterType = 2
        skyObj = CoronaSky()
        skyObj.intensityMultiplier = luz
        environmentMap = skyObj
        useEnvironmentMap = true
        sun = CoronaSun pos:[0, 0, 600]
        sun.intensity = luz
        rotate sun (eulerAngles 50 0 0)

        pl = Plane length:300 width:300 pos:[0, 0, 0]
        bx = Box length:60 width:120 height:90 pos:[-70, 0, 0]
        es = Sphere radius:40 pos:[80, 0, 40] segs:64
        select #(pl, bx, es)
        fileIn matArq

        tg = Targetobject pos:[0, 0, 35]
        cam = Targetcamera pos:[0, -330, 170] target:tg fov:50
        bmp = render camera:cam outputSize:[960, 540] vfb:false
        bmp.filename = outArq
        save bmp
        format "STATUS: OK\nOUT: %\nMATERIAL_NO_PLANO: %\n" outArq (classof pl.material) to:logS
    ) catch (
        format "STATUS: ERRO\n%\n" (getCurrentException()) to:logS
    )
    (dotNetClass "System.IO.File").WriteAllText (outArq + ".txt") (logS as string)
    quitMAX #noPrompt
)

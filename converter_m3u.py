import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import parse_qs

# Listas locais, na raiz do repositório
M3U_FONTES = [
    Path("Canais_ao_vivo.txt"),
    Path("extras.m3u"),
]

# Troque para True se não quiser incluir os canais da categoria Adulto
IGNORAR_ADULTO = False

OUT_DIR = Path("canais")
OUT_DIR.mkdir(exist_ok=True)
CATALOGO_FILE = OUT_DIR / "catalogo.txt"
EPG_FILE = OUT_DIR / "epg.json"
GUIA_FILE = OUT_DIR / "guia.txt"
LOGOS_FILE = OUT_DIR / "logos.json"

ATTR_RE = re.compile(r'([\w-]+)\s*=\s*"([^"]*)"')
PREFIXO_GRUPO_RE = re.compile(r'^(?:z\s*-\s*)?(?:canais|especial)\s*(?:⫸|\||:)\s*', re.IGNORECASE)
H265_RE = re.compile(r'[\[\(]?\bH\.?265\b[\]\)]?', re.IGNORECASE)
ALT_RE = re.compile(r'(?:\(\s*BR2\s*\)|\[\s*P\s*\]|[¹²³⁴⁵⁶⁷⁸⁹])', re.IGNORECASE)
QUAL_RE = re.compile(r'[\[\(]?\b(4K|UHD|FHD|FULL\s*HD|HD|SD)\b[\]\)]?', re.IGNORECASE)
KEY_RE = re.compile(r'^[0-9a-fA-F]{32}:[0-9a-fA-F]{32}$')
GENERIC_LOGO_RE = re.compile(
    r'(?:/(?:fhd|hd|sd|h265)\.(?:png|jpg|jpeg|webp)$|/logo-nova)',
    re.IGNORECASE,
)

# Ordem importa: "globoplay" precisa vir antes de "globo", e "24h" antes de "desenho"/"serie"
REGRAS_CATEGORIA = [
    (("adult", "xxx", "18+"), "Adulto"),
    (("pluto",), "Pluto TV"),
    (("24h", "24 h", "24 hora"), "24 Horas"),
    (("globoplay",), "Variedades"),
    (("radio",), "Rádios"),
    (("uhd 4k", "abert", "globo", "rede record", "rede sbt", "rede band", "record", "redetv", "sbt", "band"), "TV Aberta"),
    ((
        "esport", "sport", "sportv", "premiere", "espn", "tnt sports",
        "dazn", "prime video", "max disney", "paramount", "nba", "nfl",
        "ufc", "goat", "caze", "estaduais", "ppv",
        "champions", "libertadores", "serie b", "jogos",
    ), "Esportes"),
    (("notic", "news"), "Notícias"),
    (("infantil", "infantis", "kids", "desenho"), "Infantil"),
    (("docum", "discovery"), "Documentários"),
    (("filme", "serie", "hbo", "telecine", "cine sky"), "Filmes e Séries"),
    (("music",), "Músicas"),
    (("varied", "religios", "sbt"), "Variedades"),
]

EPG_ID_CORRECOES = {
    "aande.br": "ae.br",
    "discoverchannel.br": "discoverychannel.br",
    "gloobinho.bt": "gloobinho.br",
    "a.and.e.br": "ae.br",
}

EPG_NAME_ALIASES = {
    "h2": ["history 2"],
    "universal studio": ["studio universal"],
    "jovem pan": ["jovem pan news"],
    "warner": ["warner channel", "warner tv"],
    "sony channel": ["sony channel", "canal sony", "sony"],
    "canal sony": ["sony channel", "sony"],
    "tv5 monde": ["tv5monde", "tv5 monde"],
    "sabor arte": ["sabor e arte", "sabor arte", "saborandarte"],
    "espn 2": ["espn 2", "espn2"],
    "espn 3": ["espn 3", "espn3"],
    "espn 4": ["espn 4", "espn4"],
    "espn 5": ["espn 5", "espn5"],
    "espn 6": ["espn 6", "espn6"],
    "globo rj": ["globo rio de janeiro", "tv globo rio de janeiro"],
    "globo sp": ["globo sao paulo", "tv globo sao paulo"],
    "globo brasilia": ["globo brasilia", "tv globo brasilia"],
    "globo minas": ["globo minas", "tv globo minas"],
    "globo nordeste": ["globo nordeste", "tv globo nordeste"],
    "record sp": ["record", "record tv"],
    "band sp": ["band", "band sao paulo"],
    "sbt sp": ["sbt", "sbt sao paulo"],
    "redetv": ["rede tv", "redetv"],
    "canal off": ["off", "canal off"],
    "viva": ["viva", "globoplay novelas"],
    "e": ["e", "e entertainment"],
    "cnn internacional": ["cnn international"],
    "discovery home health": ["discovery home health", "discovery h h"],
    "investigacao discovery": ["id", "investigacao discovery"],
    "usa": ["usa", "usa network"],
}

CANON_EXATO = {
    "off": "canal off",
    "h2": "history 2",
    "rede tv": "redetv",
    "universal studio": "studio universal",
    "canal sony": "sony channel",
    "sony": "sony channel",
    "tv5monde": "tv5 monde",
    "sbt jornal pe": "sbt jornal recife",
    "globo tv nordeste": "globo nordeste",
    "globo tv verdes mares": "globo verdes mares",
    "globo rede bahia": "globo bahia",
    "globo tv bahia": "globo bahia",
    "globo rbs tv porto alegre": "globo rbs porto alegre",
    "globo rpc tv curitiba": "globo rpc curitiba",
    "globo tv gazeta vitoria es": "globo tv gazeta vitoria",
    "globo tv vang s j campos": "globo tv vanguarda s j campos",
    "globo tv vanguarda s j dos campos": "globo tv vanguarda s j campos",
    "globo tv integ juiz de fora": "globo tv integracao juiz de fora",
    "globo tv integ araxa": "globo tv integracao araxa",
}


def consertar_acentos(texto: str) -> str:
    # Desfaz UTF-8 lido como Latin-1 (ex.: "RomÃ¢ntica")
    if "Ã" in texto:
        try:
            return texto.encode("latin-1").decode("utf-8")
        except UnicodeError:
            pass
    return texto


def normalizar(nome: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", nome)
        if not unicodedata.combining(c)
    )
    return re.sub(r"[^a-z0-9]+", " ", sem_acento.lower()).strip()


def normalizar_id(tid: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", tid)
        if not unicodedata.combining(c)
    )
    return sem_acento.lower().strip()


def canonizar_nome(nome: str) -> str:
    norm = normalizar(nome)
    if norm.endswith(" globo") and not norm.startswith("globo "):
        norm = "globo " + norm[:-6].strip()
    norm = re.sub(r"^band tv ", "band ", norm)
    norm = re.sub(r"^sbt tv ", "sbt ", norm)
    norm = re.sub(r"^record tv ", "record ", norm)
    norm = re.sub(r"\bespn\s*([2-6])\b", r"espn \1", norm)
    norm = norm.replace("band sports", "bandsports")
    norm = norm.replace("discovery h h", "discovery home health")
    return CANON_EXATO.get(norm, norm)


def mapear_categoria(grupo: str) -> str:
    if not grupo:
        return ""
    limpo = PREFIXO_GRUPO_RE.sub("", grupo.strip())
    norm = normalizar(limpo)
    for termos, destino in REGRAS_CATEGORIA:
        if any(t in norm for t in termos):
            return destino
    return re.sub(r"[^\w\s+&/-]", "", limpo).strip().title()


def separar_extinf(linha: str):
    em_aspas = False
    for i, ch in enumerate(linha):
        if ch == '"':
            em_aspas = not em_aspas
        elif ch == "," and not em_aspas:
            cabecalho, titulo = linha[:i], linha[i + 1:]
            attrs = {k.lower(): v.strip() for k, v in ATTR_RE.findall(cabecalho)}
            return attrs, titulo.strip()
    attrs = {k.lower(): v.strip() for k, v in ATTR_RE.findall(linha)}
    return attrs, ""


def extrair_nome_e_flags(titulo: str):
    h265 = bool(H265_RE.search(titulo))
    alt = bool(ALT_RE.search(titulo))

    qual = ""
    for item in QUAL_RE.findall(titulo):
        token = re.sub(r"\s+", " ", item.upper()).strip()
        if token in ("4K", "UHD"):
            qual = "4K"
        elif token in ("FHD", "FULL HD") and qual != "4K":
            qual = "FHD"
        elif token == "HD" and qual not in ("4K", "FHD"):
            qual = "HD"
        elif token == "SD" and not qual:
            qual = "SD"

    limpo = H265_RE.sub(" ", titulo)
    limpo = ALT_RE.sub(" ", limpo)
    limpo = QUAL_RE.sub(" ", limpo)
    limpo = re.sub(r"\s+", " ", limpo).strip(" -|/")
    return (limpo if limpo else titulo.strip()), qual, h265, alt


def limpar_url_e_headers(url_bruta: str):
    url = url_bruta.strip()
    ua = ""
    ref = ""
    if "|" in url:
        url, extra = url.split("|", 1)
        url = url.strip()
        for k, vals in parse_qs(extra, keep_blank_values=False).items():
            kl = k.lower()
            if kl == "user-agent" and vals:
                ua = vals[0].strip()
            elif kl in ("referer", "referrer") and vals:
                ref = vals[0].strip()
    return url, ua, ref


def pontuar_logo(url: str) -> int:
    if not url.startswith("https://"):
        return 0
    if GENERIC_LOGO_RE.search(url):
        return 1
    return 2


def prioridade_fonte(f: dict):
    qual_rank = {"FHD": 0, "HD": 1, "": 2, "4K": 3, "SD": 4}.get(f["qualidade"], 2)
    proto_rank = 0 if f["url"].startswith("https://") else 1
    return (1 if f["h265"] else 0, qual_rank, 1 if f["alt"] else 0, proto_rank)


def filtrar_tvg_id(tid: str, chave_canal: str) -> str:
    t = normalizar_id(tid)
    if not t:
        return ""
    t = EPG_ID_CORRECOES.get(t, t)
    if t == "agromais.br" and "agro" not in chave_canal:
        return ""
    if t == "globonews.br" and not ("globo" in chave_canal and "news" in chave_canal):
        return ""
    if t == "recordtvbrasilia.br" and "news" in chave_canal:
        return ""
    if t == "espn.br" and re.search(r"\bespn\s*[2-6]\b", chave_canal):
        return ""
    if t == "futura.br" and not re.search(r"\bfutura\b", chave_canal):
        return ""
    return t


# Logos gravados pelo converter_epg.py
xml_icons = {}
if LOGOS_FILE.exists():
    xml_icons = json.loads(LOGOS_FILE.read_text(encoding="utf-8"))

canais = {}
ordem = []
listas_ok = 0

for fonte_m3u in M3U_FONTES:
    try:
        conteudo_m3u = fonte_m3u.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as erro:
        print(f"AVISO: não foi possível ler {fonte_m3u}: {erro}")
        continue

    if "#EXTINF" not in conteudo_m3u:
        print(f"AVISO: arquivo sem canais: {fonte_m3u}")
        continue

    listas_ok += 1
    extinf_atual = None
    ua_atual = ""
    ref_atual = ""
    chave_atual = ""

    for linha_raw in conteudo_m3u.splitlines():
        linha = linha_raw.strip()
        if not linha:
            continue

        if linha.startswith("#EXTINF"):
            extinf_atual = separar_extinf(linha)
            ua_atual = ""
            ref_atual = ""
            chave_atual = ""
            continue

        if linha.startswith("#EXTVLCOPT:"):
            opt = linha.split(":", 1)[1].strip()
            if "=" in opt:
                k, v = opt.split("=", 1)
                kl = k.strip().lower()
                if kl == "http-user-agent":
                    ua_atual = v.strip()
                elif kl in ("http-referrer", "http-referer"):
                    ref_atual = v.strip()
            continue

        if linha.startswith("#KODIPROP:"):
            prop = linha.split(":", 1)[1].strip()
            if "=" in prop:
                k, v = prop.split("=", 1)
                if k.strip().lower() == "inputstream.adaptive.license_key":
                    val = v.strip()
                    if KEY_RE.match(val):
                        chave_atual = val
            continue

        if linha.startswith("#") or extinf_atual is None:
            continue

        url, ua_url, ref_url = limpar_url_e_headers(linha)
        attrs, titulo_raw = extinf_atual
        ua = ua_atual or ua_url
        ref = ref_atual or ref_url
        chave = chave_atual

        extinf_atual = None
        ua_atual = ""
        ref_atual = ""
        chave_atual = ""

        if not url.startswith(("http://", "https://")):
            continue

        titulo = consertar_acentos(titulo_raw or attrs.get("tvg-name", "").strip())
        if not titulo:
            continue

        categoria = mapear_categoria(attrs.get("group-title", ""))
        if IGNORAR_ADULTO and categoria == "Adulto":
            continue

        nome_canal, qualidade, h265, alt = extrair_nome_e_flags(titulo)
        chave_canal = canonizar_nome(nome_canal)
        if not chave_canal:
            continue

        logo = re.sub(
            r"^http://(?=[\w.-]+\.(?:blogspot|googleusercontent)\.com/)",
            "https://",
            attrs.get("tvg-logo", "").strip(),
        )
        tvg_id = filtrar_tvg_id(attrs.get("tvg-id", ""), chave_canal)
        tvg_name = attrs.get("tvg-name", "").strip()

        if chave_canal not in canais:
            canais[chave_canal] = {
                "nome": nome_canal,
                "logo": logo if logo.startswith("https://") else "",
                "logo_score": pontuar_logo(logo),
                "categoria": categoria,
                "tvg_ids": [],
                "tvg_names": [],
                "fontes": [],
                "urls_vistas": set(),
            }
            ordem.append(chave_canal)
        else:
            item = canais[chave_canal]
            if item["nome"].isupper() and not nome_canal.isupper():
                item["nome"] = nome_canal
            novo_score = pontuar_logo(logo)
            if novo_score > item["logo_score"]:
                item["logo"] = logo
                item["logo_score"] = novo_score
            if categoria and (not item["categoria"] or (item["categoria"] == "Variedades" and categoria != "Variedades")):
                item["categoria"] = categoria

        item = canais[chave_canal]
        if tvg_id and tvg_id not in item["tvg_ids"]:
            item["tvg_ids"].append(tvg_id)
        if tvg_name and tvg_name not in item["tvg_names"]:
            item["tvg_names"].append(tvg_name)

        if url not in item["urls_vistas"]:
            item["urls_vistas"].add(url)
            item["fontes"].append({
                "url": url,
                "qualidade": qualidade,
                "h265": h265,
                "alt": alt,
                "referer": ref,
                "agente": ua,
                "chave": chave,
            })

# Não sobrescreve o catálogo se alguma lista falhar
if listas_ok < len(M3U_FONTES) or not ordem:
    raise SystemExit("Lista ausente ou vazia. O catalogo.txt anterior foi mantido.")

# Casamento com epg.json e guia.txt + uso dos logos do XML
aliases_extras = []
if EPG_FILE.exists():
    epg_data = json.loads(EPG_FILE.read_text(encoding="utf-8"))
    epg_keys = {normalizar_id(k): k for k in epg_data.get("g", {})}
    epg_compactos = {normalizar(k).replace(" ", ""): k for k in epg_data.get("g", {})}
    guia_map = {}
    linhas_guia = []

    if GUIA_FILE.exists():
        for ln in GUIA_FILE.read_text(encoding="utf-8").splitlines():
            partes = ln.split("\t")
            if len(partes) == 3 and partes[0] == "guiadetv":
                guia_map[partes[1]] = partes[2]
            linhas_guia.append(ln)

    for chave_canal in ordem:
        item = canais[chave_canal]
        norm_nome = normalizar(item["nome"])
        alvo = guia_map.get(chave_canal) or guia_map.get(norm_nome)

        if not alvo:
            for cand in EPG_NAME_ALIASES.get(chave_canal, []):
                if cand in guia_map:
                    alvo = guia_map[cand]
                    break

        if not alvo:
            for tn in item["tvg_names"]:
                tnn = normalizar(tn)
                if tnn in guia_map:
                    alvo = guia_map[tnn]
                    break

        if not alvo:
            for tid in item["tvg_ids"]:
                compacto = normalizar(tid).replace(" ", "")
                if compacto in epg_compactos:
                    alvo = epg_compactos[compacto]
                    break

        if alvo:
            if alvo in xml_icons:
                item["logo"] = xml_icons[alvo]
            for chave_alias in {chave_canal, norm_nome}:
                if chave_alias and chave_alias not in guia_map:
                    guia_map[chave_alias] = alvo
                    aliases_extras.append(f"guiadetv\t{chave_alias}\t{alvo}")

    if aliases_extras:
        with GUIA_FILE.open("w", encoding="utf-8", newline="\n") as g:
            g.write("\n".join(linhas_guia + aliases_extras) + "\n")

# Reaproveita logos do catálogo anterior para canais que ficaram sem
if CATALOGO_FILE.exists():
    for bloco in CATALOGO_FILE.read_text(encoding="utf-8").split("\n\n"):
        dados = dict(l.split(": ", 1) for l in bloco.strip().splitlines()[:3] if ": " in l)
        item = canais.get(canonizar_nome(dados.get("canal", "")))
        if item and not item["logo"] and dados.get("logo"):
            item["logo"] = dados["logo"]

blocos = []
for chave_canal in ordem:
    item = canais[chave_canal]
    fontes_ordenadas = sorted(item["fontes"], key=prioridade_fonte)

    linhas = [f"canal: {item['nome']}"]
    if item["logo"].startswith("https://"):
        linhas.append(f"logo: {item['logo']}")
    if item["categoria"]:
        linhas.append(f"categoria: {item['categoria']}")

    for idx, f in enumerate(fontes_ordenadas):
        detalhes = []
        if f["qualidade"]:
            detalhes.append(f["qualidade"])
        if f["h265"]:
            detalhes.append("H.265")
        if f["alt"]:
            detalhes.append("Alt")
        base = "Principal" if idx == 0 else f"Reserva {idx}"
        rotulo = f"{base} ({' '.join(detalhes)})" if detalhes else base

        linhas.append(f"fonte: {f['url']}")
        linhas.append(f"nome: {rotulo}")
        if f["qualidade"]:
            linhas.append(f"qualidade: {f['qualidade']}")
        if f["referer"]:
            linhas.append(f"referer: {f['referer']}")
        if f["agente"]:
            linhas.append(f"agente: {f['agente']}")
        if f["chave"]:
            linhas.append(f"chave: {f['chave']}")

    blocos.append("\n".join(linhas))

with CATALOGO_FILE.open("w", encoding="utf-8", newline="\n") as out:
    out.write("\n\n".join(blocos) + "\n")

print(
    f"OK! Listas lidas: {listas_ok}/{len(M3U_FONTES)} | "
    f"Canais no catalogo.txt: {len(ordem)} | "
    f"Aliases extras no guia.txt: {len(aliases_extras)}"
)

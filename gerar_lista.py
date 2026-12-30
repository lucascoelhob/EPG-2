import re
import unicodedata
from pathlib import Path

EPG_URL = "https://vinnyoliveira.github.io/epg-br/epg-rich-24h.xml"


def normalizar(texto):
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", texto.lower()).strip()


guia = {}
for linha in Path("canais/guia.txt").read_text(encoding="utf-8").splitlines():
    partes = linha.split("\t")
    if len(partes) == 3:
        guia[partes[1]] = partes[2]
ids = {normalizar(v).replace(" ", ""): v for v in guia.values()}


def achar_id(nome, atual):
    limpo = re.sub(r"[¹²³⁴⁵⁶⁷⁸⁹]|\b(4K|UHD|FHD|HD|SD|H\.?265)\b", " ", nome, flags=re.I)
    return guia.get(normalizar(limpo)) or ids.get(normalizar(atual).replace(" ", ""))


saida = [f'#EXTM3U url-tvg="{EPG_URL}" x-tvg-url="{EPG_URL}"']
total = casados = 0
for arquivo in ("Canais_ao_vivo.txt", "extras.m3u"):
    for linha in Path(arquivo).read_text(encoding="utf-8-sig").splitlines():
        if linha.startswith(("#EXTM3U", "#EXT-X-SESSION-DATA")) or not linha.strip():
            continue
        if linha.startswith("#EXTINF"):
            total += 1
            atual = re.search(r'tvg-id="([^"]*)"', linha)
            novo = achar_id(linha.rsplit('",', 1)[-1], atual.group(1) if atual else "")
            if novo:
                casados += 1
                if atual:
                    linha = linha.replace(atual.group(0), f'tvg-id="{novo}"', 1)
                else:
                    linha = linha.replace("#EXTINF:-1", f'#EXTINF:-1 tvg-id="{novo}"', 1)
        saida.append(linha)

Path("canais/lista.m3u").write_text("\n".join(saida) + "\n", encoding="utf-8")
print(f"lista.m3u: {total} entradas, {casados} ligadas ao guia")

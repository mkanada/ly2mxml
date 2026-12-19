"""Licença, autoria e origem da partitura dentro do MusicXML.

Tudo vai em `<identification>`, que é o lugar que o MusicXML reserva para isso, na ordem que o
esquema manda (criadores, `rights`, `encoding`, `source`, `relation`, `miscellaneous`):

- `<creator type="composer">` e `<creator type="arranger">`;
- `<rights type="license">` com o nome e o endereço da licença, e `<rights type="attribution">`
  com quem digitou e onde a peça está publicada (as licenças CC BY e BY-SA pedem esse crédito);
- `<encoding>`: `<encoder type="typesetter">`, `<software>ly2mxml` e `<encoding-description>`
  dizendo que o arquivo é uma conversão de formato do original em LilyPond;
- `<source>`: a edição impressa que o digitador seguiu (campo `source` do `\\header`);
- `<relation type="piece-page">`: a página da peça no acervo;
- `<miscellaneous-field>`: os mesmos dados, um por campo, para um programa ler sem interpretar
  frase (`license`, `license-url`, `collection`, `collection-id`, `collection-url`, `typesetter`,
  `source`).

Fora do esquema, um comentário XML no começo do arquivo repete o essencial para quem abre o
arquivo num editor de texto.

Os dados vêm do `\\header` do `.ly` (`copyright`, `source`, `maintainer`, `arranger`, `footer`) e,
por cima, do dicionário `extras` (`--metadados` na linha de comando), que o acervo preenche com o
que sabe melhor que o arquivo: `licenca`, `licenca_url`, `colecao`, `colecao_id`, `url`,
`digitador`, `fonte`, `arranjador`. O e-mail e o site do digitador (`maintainerEmail`,
`maintainerWeb`) não são copiados: são dados pessoais que o MusicXML não precisa.
"""
import re
import xml.etree.ElementTree as ET

SOFTWARE = "ly2mxml"
PROJETO = "https://github.com/mkanada/ly2mxml"
MUTOPIA = "https://www.mutopiaproject.org"
MAX = 300

# Ordem dos filhos de <identification> e de <encoding> no MusicXML 4.0.
ORDEM_IDENT = ["creator", "rights", "encoding", "source", "relation", "miscellaneous"]
ORDEM_ENCODING = ["encoding-date", "encoder", "software", "encoding-description", "supports"]
ORDEM_RAIZ_ANTES = ["work", "movement-number", "movement-title"]


def _limpo(valor) -> str:
    """Texto de uma linha, sem caracteres de controle, de tamanho limitado."""
    if valor is None:
        return ""
    texto = re.sub(r"[\x00-\x1f\x7f]+", " ", str(valor))
    return re.sub(r"\s+", " ", texto).strip()[:MAX]


def url_da_licenca(nome: str) -> str:
    """O endereço da licença pelo nome (`""` se não for uma que se conheça)."""
    nome = _limpo(nome)
    if re.fullmatch(r"public domain", nome, re.I):
        return "http://creativecommons.org/licenses/publicdomain/"   # o que o Mutopia cita
    m = re.fullmatch(r"Creative Commons Attribution(-ShareAlike)? (\d\.\d)", nome)
    if m:
        return f"https://creativecommons.org/licenses/{'by-sa' if m[1] else 'by'}/{m[2]}/"
    return ""


def reunir(campos: dict, extras: dict | None = None) -> dict:
    """Junta o `\\header` e os `extras` num dicionário de campos já limpos (só os que existem)."""
    campos, extras = campos or {}, extras or {}
    info = {
        "licenca": campos.get("copyright") or campos.get("license") or campos.get("mutopialicense"),
        "fonte": campos.get("source"),
        "digitador": campos.get("maintainer"),
        "arranjador": re.sub(r"^\s*(arr\.?|arranged by|arranged)\s+", "",
                             str(campos.get("arranger") or ""), flags=re.I),
    }
    pelo_rodape = re.search(r"^Mutopia-[\d/]+-(\d+)$", str(campos.get("footer") or "").strip())
    if pelo_rodape:                       # o rodapé que o Mutopia põe em toda peça
        info["colecao"], info["colecao_id"] = "Mutopia Project", pelo_rodape[1]
        info["url"] = f"{MUTOPIA}/cgibin/piece-info.cgi?id={pelo_rodape[1]}"
    for chave, valor in extras.items():
        if valor not in (None, ""):
            info[chave] = valor
    info = {k: _limpo(v) for k, v in info.items()}
    if info.get("licenca") and not info.get("licenca_url"):
        info["licenca_url"] = url_da_licenca(info["licenca"])
    return {k: v for k, v in info.items() if v}


def _texto_atribuicao(info: dict) -> str:
    partes = []
    if info.get("digitador"):
        partes.append(f"Typeset in LilyPond by {info['digitador']}")
    if info.get("colecao"):
        onde = f"published in the {info['colecao']}"
        if info.get("colecao_id"):
            onde += f" (piece {info['colecao_id']})"
        partes.append(onde)
    if info.get("url"):
        partes.append(info["url"])
    if not partes:
        return ""
    texto = ", ".join(partes[:2]) + (f": {partes[2]}" if len(partes) > 2 else "")
    return texto[0].upper() + texto[1:] + "."


def _comentario(info: dict) -> str:
    linhas = [f"{SOFTWARE}: this MusicXML was converted from the LilyPond file of the piece; the "
              "data below say where it comes from and under which license."]
    rotulos = [("colecao", "Collection"), ("colecao_id", "Piece"), ("url", "Piece page"),
               ("licenca", "License"), ("licenca_url", "License URL"),
               ("digitador", "Typeset in LilyPond by"), ("arranjador", "Arranged by"),
               ("fonte", "Printed source")]
    linhas += [f"{r}: {info[k]}" for k, r in rotulos if info.get(k)]
    texto = "\n  ".join(linhas)
    texto = texto.replace("--", "- -")      # `--` não pode aparecer num comentário XML
    return f"\n  {texto}\n"


def _filho(pai, tag, texto=None, **atributos):
    el = ET.SubElement(pai, tag, atributos)
    el.text = texto
    return el


def _ordenar(pai, ordem):
    pai[:] = sorted(pai, key=lambda e: ordem.index(e.tag) if e.tag in ordem else len(ordem))


def aplicar(raiz, campos: dict, extras: dict | None = None) -> dict:
    """Escreve a identificação em `raiz` (`<score-partwise>`). Devolve os campos usados."""
    info = reunir(campos, extras)
    if not info:
        return info
    ident = raiz.find("identification")
    if ident is None:
        ident = ET.Element("identification")
        depois = sum(1 for e in raiz if e.tag in ORDEM_RAIZ_ANTES)
        raiz.insert(depois, ident)

    # Criadores: o compositor que o music21 pôs fica; acrescenta o arranjador.
    if info.get("arranjador") and not any(
            c.get("type") == "arranger" for c in ident.findall("creator")):
        _filho(ident, "creator", info["arranjador"], type="arranger")

    # Direitos: os nossos substituem o `<rights>` simples do music21.
    if info.get("licenca"):
        for velho in ident.findall("rights"):
            ident.remove(velho)
        licenca = info["licenca"] + (f" ({info['licenca_url']})" if info.get("licenca_url") else "")
        _filho(ident, "rights", licenca, type="license")
        atribuicao = _texto_atribuicao(info)
        if atribuicao:
            _filho(ident, "rights", atribuicao, type="attribution")

    enc = ident.find("encoding")
    if enc is None:
        enc = _filho(ident, "encoding")
    for velho in enc.findall("encoder") + enc.findall("encoding-description"):
        enc.remove(velho)
    if info.get("digitador"):
        _filho(enc, "encoder", info["digitador"], type="typesetter")
    if not any((s.text or "").startswith(SOFTWARE) for s in enc.findall("software")):
        _filho(enc, "software", SOFTWARE)
    _filho(enc, "encoding-description",
           f"Converted from the original LilyPond file to MusicXML by {SOFTWARE} ({PROJETO}). "
           "Format conversion of the original work.")
    _ordenar(enc, ORDEM_ENCODING)

    if info.get("fonte"):
        for velho in ident.findall("source"):
            ident.remove(velho)
        _filho(ident, "source", info["fonte"])
    if info.get("url"):
        _filho(ident, "relation", info["url"], type="piece-page")

    campos_misc = [("license", "licenca"), ("license-url", "licenca_url"),
                   ("collection", "colecao"), ("collection-id", "colecao_id"),
                   ("collection-url", "url"), ("typesetter", "digitador"), ("source", "fonte")]
    misc = ident.find("miscellaneous")
    if misc is None:
        misc = ET.SubElement(ident, "miscellaneous")
    for nome, chave in campos_misc:
        if info.get(chave):
            _filho(misc, "miscellaneous-field", info[chave], name=nome)
    if not len(misc):
        ident.remove(misc)

    _ordenar(ident, ORDEM_IDENT)
    raiz.insert(0, ET.Comment(_comentario(info)))
    return info

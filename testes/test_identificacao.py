"""Licença, autoria e origem no `<identification>` (conversor/identificacao.py)."""
import xml.etree.ElementTree as ET

import pytest

from conftest import xml_de, piano
from conversor import identificacao as ide

MUTOPIA = {"copyright": "Creative Commons Attribution-ShareAlike 4.0", "source": "Peters, 1890",
           "maintainer": "Fulana de Tal", "maintainerEmail": "fulana@example.org",
           "maintainerWeb": "http://example.org/fulana", "arranger": "arr. Beltrano",
           "footer": "Mutopia-2020/01/02-1234"}
BASE = ('<score-partwise><work/><identification><creator type="composer">C</creator>'
        "<rights>velho</rights><encoding><software>music21</software>"
        '<supports element="beam" type="yes"/></encoding>'
        "</identification><part-list/></score-partwise>")


def aplicado(campos, extras=None, base=BASE):
    raiz = ET.fromstring(base)
    info = ide.aplicar(raiz, campos, extras)
    return raiz, info


def test_url_da_licenca():
    assert ide.url_da_licenca("Public Domain") == "http://creativecommons.org/licenses/publicdomain/"
    assert ide.url_da_licenca("Creative Commons Attribution 4.0") == \
        "https://creativecommons.org/licenses/by/4.0/"
    assert ide.url_da_licenca("Creative Commons Attribution-ShareAlike 2.5") == \
        "https://creativecommons.org/licenses/by-sa/2.5/"
    assert ide.url_da_licenca("Licença da casa") == ""


def test_reunir_le_o_header_do_mutopia_e_nao_copia_dados_pessoais():
    info = ide.reunir(MUTOPIA)
    assert info["licenca"] == "Creative Commons Attribution-ShareAlike 4.0"
    assert info["licenca_url"] == "https://creativecommons.org/licenses/by-sa/4.0/"
    assert info["digitador"] == "Fulana de Tal" and info["arranjador"] == "Beltrano"
    assert info["colecao"] == "Mutopia Project" and info["colecao_id"] == "1234"
    assert info["url"] == "https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=1234"
    assert "fulana@example.org" not in str(info) and "example.org/fulana" not in str(info)


def test_extras_mandam_mais_que_o_header():
    info = ide.reunir({"copyright": "Public Domain", "maintainer": "A"},
                      {"licenca": "Creative Commons Attribution 3.0", "digitador": "", "fonte": "X"})
    assert info["licenca"] == "Creative Commons Attribution 3.0"
    assert info["licenca_url"].endswith("/by/3.0/")
    assert info["digitador"] == "A"          # extra vazio não apaga o do header
    assert info["fonte"] == "X"


def test_sem_nenhum_dado_nao_mexe_no_arquivo():
    raiz, info = aplicado({})
    assert info == {} and ET.tostring(raiz) == ET.tostring(ET.fromstring(BASE))


def test_aplicar_escreve_os_campos_oficiais_na_ordem_do_esquema():
    raiz, _ = aplicado(MUTOPIA)
    ident = raiz.find("identification")
    assert [e.tag for e in ident] == ["creator", "creator", "rights", "rights", "encoding",
                                      "source", "relation", "miscellaneous"]
    assert [(c.get("type"), c.text) for c in ident.findall("creator")] == \
        [("composer", "C"), ("arranger", "Beltrano")]
    direitos = {r.get("type"): r.text for r in ident.findall("rights")}
    assert direitos["license"] == ("Creative Commons Attribution-ShareAlike 4.0 "
                                   "(https://creativecommons.org/licenses/by-sa/4.0/)")
    assert "Fulana de Tal" in direitos["attribution"] and "piece 1234" in direitos["attribution"]
    assert "velho" not in direitos.values()
    enc = ident.find("encoding")
    assert [e.tag for e in enc] == ["encoder", "software", "software", "encoding-description",
                                    "supports"]
    assert enc.find("encoder").get("type") == "typesetter"
    assert ident.findtext("source") == "Peters, 1890"
    assert ident.find("relation").get("type") == "piece-page"
    campos = {f.get("name"): f.text for f in ident.iter("miscellaneous-field")}
    assert campos["license-url"] == "https://creativecommons.org/licenses/by-sa/4.0/"
    assert campos["collection-id"] == "1234" and campos["typesetter"] == "Fulana de Tal"


def test_comentario_no_inicio_e_sem_hifen_duplo():
    raiz, _ = aplicado({"copyright": "Public Domain", "source": "Edição -- de 1890"})
    comentario = list(raiz)[0]
    assert comentario.tag is ET.Comment
    assert "Public Domain" in comentario.text and "--" not in comentario.text
    ET.fromstring(ET.tostring(raiz, encoding="unicode"))     # continua XML válido


def test_texto_hostil_vira_uma_linha_curta():
    raiz, info = aplicado({"copyright": "PD\n\x00<b>&", "source": "x" * 5000})
    assert "\n" not in info["licenca"] and "\x00" not in info["licenca"]
    assert len(info["fonte"]) <= ide.MAX
    ET.fromstring(ET.tostring(raiz, encoding="unicode"))


def test_cria_identification_na_ordem_certa_quando_nao_existe():
    base = "<score-partwise><work/><movement-title>T</movement-title><part-list/></score-partwise>"
    raiz, _ = aplicado({"copyright": "Public Domain"}, base=base)
    assert [e.tag for e in raiz if e.tag is not ET.Comment] == \
        ["work", "movement-title", "identification", "part-list"]


@pytest.mark.lilypond
def test_conversao_de_ponta_a_ponta(tmp_path):
    cabeca = ('\\header { title = "T" composer = "C" copyright = "Public Domain" '
              'source = "Edição" maintainer = "Digitador" }\n')
    raiz = xml_de(cabeca + piano("c'4 d' e' f'", "c2 g,"), tmp_path)
    ident = raiz.find("identification")
    assert ident.find("rights[@type='license']").text.startswith("Public Domain (")
    assert ident.find("encoding/encoder").text == "Digitador"
    assert ident.findtext("source") == "Edição"


@pytest.mark.lilypond
def test_metadados_de_fora_chegam_ao_arquivo(tmp_path):
    from conversor import pipeline
    ly = tmp_path / "x.ly"
    ly.write_text('\\version "2.26.0"\n' + piano("c'4 d'", "c2"), encoding="utf-8")
    r = pipeline.converter_peca(ly, tmp_path, tmp_path / "x.musicxml", metadados={
        "licenca": "Creative Commons Attribution 4.0", "colecao": "Mutopia Project",
        "colecao_id": "9", "url": "https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=9"})
    ident = ET.parse(r.gravadas[0].arquivo).getroot().find("identification")
    assert ident.find("relation").text.endswith("id=9")
    assert "licenses/by/4.0/" in ident.find("rights[@type='license']").text

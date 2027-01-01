"""Unit tests for the F2-01 edition validator. No network.

Needs PyYAML from requirements.txt (make install). Run: make test
"""

import contextlib
import copy
import datetime as dt
import io
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import validate_posts as vp  # noqa: E402

POSTS = vp.load_config(vp.POSTS_CONFIG)
SOURCES = vp.load_config(vp.SOURCES_CONFIG)
NAME = "2026-12-01-resumo.md"

VALID = """\
titulo: "Edição de 01/12/2026"
data: 2026-12-01
resumo: "Resumo da edição."
status: publicado
motivoRetirada:
artigos:
  - titulo: "Artigo A"
    fonte: "Periódico A"
    url: "https://doi.org/10.0000/a"
    publicadoEm: 2026-11-20
    tipo: "ensaio clínico randomizado"
    categoria: artigo
    acesso: "apenas resumo"
    assuntos: [neonatologia, prematuridade]
  - titulo: "Alerta B"
    fonte: "Entidade B"
    url: "https://www.gov.br/anvisa/pt-br/alerta-b"
    tipo: "alerta de segurança"
    categoria: alerta
    acesso: "texto completo"
"""


def fm(**changes):
    """The valid frontmatter as a dict, with top-level changes applied."""
    data = yaml.safe_load(VALID)
    data.update(changes)
    return data


def errors(data, name=NAME):
    return vp.validate_post(name, data, POSTS, SOURCES)


def with_item(index=0, drop=(), **changes):
    data = fm()
    item = data["artigos"][index]
    for key in drop:
        del item[key]
    item.update(changes)
    return data


class ValidEdition(unittest.TestCase):
    def test_valid_edition_passes(self):
        self.assertEqual(errors(fm()), [])

    def test_retirado_with_reason_passes(self):
        self.assertEqual(errors(fm(status="retirado", motivoRetirada="Erro no resumo.")), [])

    def test_quoted_dates_pass(self):
        data = fm(data="2026-12-01")
        data["artigos"][0]["publicadoEm"] = "2026-11-20"
        self.assertEqual(errors(data), [])


class Artigos(unittest.TestCase):
    def test_missing_artigos_fails_on_the_field(self):
        data = fm()
        del data["artigos"]
        self.assertEqual(errors(data), [f"{NAME}: artigos: missing"])

    def test_empty_or_wrong_type_artigos_fails(self):
        for value in ([], None, "x", {"url": "https://doi.org/1"}):
            with self.subTest(value=value):
                self.assertEqual(errors(fm(artigos=value)), [f"{NAME}: artigos: must be a non-empty list"])

    def test_item_without_url_fails_on_the_field(self):
        self.assertEqual(errors(with_item(1, drop=["url"])), [f"{NAME}: artigos[1].url: missing"])

    def test_item_with_empty_url_fails(self):
        self.assertEqual(errors(with_item(0, url="  ")), [f"{NAME}: artigos[0].url: must be non-empty text"])

    def test_item_not_a_mapping_fails(self):
        data = fm()
        data["artigos"].append("https://doi.org/1")
        self.assertEqual(errors(data), [f"{NAME}: artigos[2]: must be a mapping"])

    def test_other_item_fields_are_required(self):
        for field in ("titulo", "fonte", "tipo", "acesso"):
            with self.subTest(field=field):
                self.assertEqual(errors(with_item(0, drop=[field])), [f"{NAME}: artigos[0].{field}: missing"])

    def test_bad_publicado_em_fails(self):
        self.assertEqual(
            errors(with_item(0, publicadoEm="ontem")),
            [f"{NAME}: artigos[0].publicadoEm: must be a date (YYYY-MM-DD)"],
        )


class Categoria(unittest.TestCase):
    def test_missing_categoria_fails(self):
        self.assertEqual(errors(with_item(0, drop=["categoria"])), [f"{NAME}: artigos[0].categoria: missing"])

    def test_unknown_categoria_fails(self):
        for value in ("opiniao", "Artigo", "", None, 1):
            with self.subTest(value=value):
                out = errors(with_item(0, categoria=value))
                self.assertEqual(len(out), 1)
                self.assertTrue(out[0].startswith(f"{NAME}: artigos[0].categoria: must be one of artigo"))

    def test_every_listed_categoria_passes(self):
        for value in ("artigo", "diretriz", "alerta", "noticia"):
            with self.subTest(value=value):
                self.assertEqual(errors(with_item(0, categoria=value)), [])


class Status(unittest.TestCase):
    def test_retirado_without_reason_fails(self):
        for reason in (None, "", "   "):
            with self.subTest(reason=reason):
                self.assertEqual(
                    errors(fm(status="retirado", motivoRetirada=reason)),
                    [f"{NAME}: motivoRetirada: required when status is retirado"],
                )

    def test_retirado_with_reason_key_absent_fails(self):
        data = fm(status="retirado")
        del data["motivoRetirada"]
        self.assertEqual(errors(data), [f"{NAME}: motivoRetirada: required when status is retirado"])

    def test_unknown_or_missing_status_fails(self):
        self.assertEqual(errors(fm(status="rascunho")), [f"{NAME}: status: must be one of publicado, retirado"])
        data = fm()
        del data["status"]
        self.assertEqual(errors(data), [f"{NAME}: status: missing"])


class Url(unittest.TestCase):
    REFUSED = {
        "http://doi.org/10.0000/a": "must start with https://",
        "ftp://doi.org/10.0000/a": "must start with https://",
        "//doi.org/10.0000/a": "must start with https://",
        "javascript:alert(1)": "must start with https://",
        "https://exemplo.invalid/x": "host exemplo.invalid is not an ADR-001 source",
        "https://www.rj.gov.br/saude/x": "host www.rj.gov.br is not an ADR-001 source",
        "https://goias.gov.br/saude/x": "host goias.gov.br is not an ADR-001 source",
        "https://www.gov.br/educacao/x": "host www.gov.br is not an ADR-001 source",
        "https://www.gov.br/saudex/x": "host www.gov.br is not an ADR-001 source",
        "https://gov.br/saude/x": "host gov.br is not an ADR-001 source",
        "https://evil-sbp.com.br/x": "host evil-sbp.com.br is not an ADR-001 source",
        "https://sbp.com.br.evil.com/x": "host sbp.com.br.evil.com is not an ADR-001 source",
        "https://doi.org.evil.com/x": "host doi.org.evil.com is not an ADR-001 source",
        "https://dx.doi.org/10.0000/a": "host dx.doi.org is not an ADR-001 source",
        "https://www.ncbi.nlm.nih.gov/pmc/x": "host www.ncbi.nlm.nih.gov is not an ADR-001 source",
        "https://user@doi.org/x": "must have no user, password or port",
        "https://evil.com\\@doi.org/x": "has a backslash",
        "https://evil.com\\.who.int/x": "has a backslash",
        "https://www.gov.br/saude\\..\\evil": "has a backslash",
        "https://evil.com%2f.who.int/x": "host evil.com%2f.who.int is not a plain DNS name",
        "https://evil.com%2F.who.int/x": "host evil.com%2F.who.int is not a plain DNS name",
        "https://doi.org./10.0000/a": "host doi.org. is not a plain DNS name",
        "https://evil.com_.who.int/x": "host evil.com_.who.int is not a plain DNS name",
        "https://www.gov.br/saude/../evil": "has a . or .. path segment",
        "https://www.gov.br/saude/%2e%2e/evil": "has a . or .. path segment",
        "https://www.gov.br/saude/%2E%2E%2Fevil": "has a . or .. path segment",
        "https://www.gov.br/saude/./x": "has a . or .. path segment",
        "https://doi.org:8443/x": "must have no user, password or port",
        "https://doi.org:99999/x": "is not a valid URL",
        "https://doi.org/10.0000/a b": "has whitespace or a control character",
        "https://doi.org/10.0000/a\n": "has whitespace or a control character",
        "https://": "host (none) is not a plain DNS name",
    }
    ALLOWED = (
        "https://doi.org/10.0000/a",
        "https://DOI.org/10.0000/a",
        "https://pubmed.ncbi.nlm.nih.gov/12345678/",
        "https://www.gov.br/saude/pt-br/assuntos/x",
        "https://www.gov.br/saude",
        "https://www.gov.br/anvisa/pt-br/x",
        "https://sbp.com.br/x",
        "https://www.sbp.com.br/x",
        "https://wwws.sbp.com.br/x",
        "https://publications.aap.org/pediatrics/x",
        "https://www.aap.org/x",
        "https://www.who.int/x",
        "https://www.paho.org/x",
        "https://www.cdc.gov/mmwr/x",
        "https://www.fda.gov/x",
    )

    def test_refused_urls(self):
        for url, reason in self.REFUSED.items():
            with self.subTest(url=url):
                out = errors(with_item(0, url=url))
                self.assertEqual(len(out), 1, out)
                self.assertTrue(out[0].startswith(f"{NAME}: artigos[0].url: {reason}"), out[0])

    def test_allowed_urls(self):
        for url in self.ALLOWED:
            with self.subTest(url=url):
                self.assertEqual(errors(with_item(0, url=url)), [])

    def test_every_tier2_domain_is_reachable(self):
        for entry in SOURCES["tier2"]:
            host = entry.get("host", "www." + entry["domain"])
            path = "/" + entry["domain"].split("/", 1)[1] + "/x" if "/" in entry["domain"] else "/x"
            with self.subTest(domain=entry["domain"]):
                self.assertIsNone(vp.check_url(f"https://{host}{path}", SOURCES))


class Comentarios(unittest.TestCase):
    """Reader comments (PDL-160): the shape only; what a text may hold is in test_comments.py."""

    def errors(self, comentarios, **item):
        return errors(with_item(comentarios=comentarios, **item))

    def test_every_state_and_no_state_pass(self):
        ufs = vp.load_config(vp.COMMENTS_CONFIG)["ufs"]
        self.assertEqual(len(set(ufs)), 27)
        self.assertEqual(self.errors([{"texto": "Boa."}, *({"texto": "Boa.", "uf": uf} for uf in ufs)]), [])

    def test_a_wrong_shape_fails(self):
        limit = vp.load_config(vp.COMMENTS_CONFIG)["maxCaracteres"]
        self.assertEqual(self.errors([{"texto": "x" * limit}]), [])
        for bad, why in (("texto", "non-empty list"), ([], "non-empty list"), (None, "non-empty list"), (["texto"], "must be a mapping"),
                         ([{"uf": "SP"}], "texto: must be"), ([{"texto": " "}], "texto: must be"), ([{"texto": 3}], "texto: must be"),
                         ([{"texto": "a\n\nb"}], "one paragraph"), ([{"texto": "x" * (limit + 1)}], "characters"),
                         ([{"texto": "a", "uf": "sp"}], "uf: must be"), ([{"texto": "a", "uf": "Recife"}], "uf: must be"),
                         ([{"texto": "a", "uf": None}], "uf: must be"), ([{"texto": "a", "uf": ["SP"]}], "uf: must be"),
                         ([{"texto": "a", "cidade": "Recife"}], "only texto and uf"), ([{"texto": "a", "nome": "x"}], "only texto and uf")):
            with self.subTest(bad=str(bad)[:40]):
                got = self.errors(bad)
                self.assertEqual(len(got), 1, got)
                self.assertIn(why, got[0])
                self.assertNotIn("Recife", got[0])

    def test_a_misspelled_or_misplaced_key_fails(self):
        for key in ("comentario", "Comentarios", "comentários", "cometarios", "comenario", "comments", "coments", "omentarios"):
            with self.subTest(key=key):
                self.assertIn("a comment goes in its item's comentarios", " ".join(errors(with_item(**{key: [{"texto": "a"}]}))))
                self.assertIn("a comment goes in its item's comentarios", " ".join(errors(fm(**{key: "a"}))))
        self.assertIn("a comment goes in", " ".join(errors(fm(comentarios=[{"texto": "a"}]))))
        self.assertEqual(errors(fm(correcoes=[], assunto="x", assuntos=["x"])), [])

    def test_a_repeated_key_and_a_yaml_error_fail_without_the_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / NAME
            for block, why in (("artigos:\n- comentarios:\n  - texto: Segredo um\n  comentarios:\n  - texto: b", "line 5: the same key twice"),
                               ("artigos:\n- texto: Segredo: um", "line 3: "),
                               ("artigos:\n- texto: *Segredo da Silva*", "line 3: "), ("artigos:\n- texto: !Segredo x", "line 3: ")):
                path.write_text(f"---\n{block}\n---\n", encoding="utf-8")
                got, problem = vp.read_frontmatter(path)
                self.assertIsNone(got)
                self.assertIn(why, problem)
                self.assertNotIn("Segredo", problem)


class Brazil(unittest.TestCase):
    """PDL-154: `brasil: true` on an article, or no field."""

    def test_true_on_an_article_passes_and_so_does_no_field(self):
        self.assertEqual(errors(with_item(0, brasil=True)), [])
        self.assertEqual(errors(fm()), [])

    def test_any_other_value_fails(self):
        for value in (False, "sim", "true", 1, None, [], [True], {}):
            with self.subTest(value=value):
                self.assertEqual(errors(with_item(0, brasil=value)),
                                 [f"{NAME}: artigos[0].brasil: must be true; leave the field out otherwise"])

    def test_only_an_article_has_it(self):
        self.assertEqual(errors(with_item(1, brasil=True)), [f"{NAME}: artigos[1].brasil: only for an item of categoria artigo"])


class TopLevel(unittest.TestCase):
    def test_file_name_and_date(self):
        self.assertEqual(errors(fm(), name="2026-12-01.md"), ["2026-12-01.md: file name must be YYYY-MM-DD-resumo.md"])
        self.assertEqual(
            errors(fm(data="2026-12-02")),
            [f"{NAME}: data: 2026-12-02 does not match the file name date 2026-12-01"],
        )
        self.assertEqual(errors(fm(data="amanhã")), [f"{NAME}: data: must be a date (YYYY-MM-DD)"])

    def test_required_text_fields(self):
        for field in ("titulo", "resumo"):
            with self.subTest(field=field):
                data = fm()
                del data[field]
                self.assertEqual(errors(data), [f"{NAME}: {field}: missing"])
                self.assertEqual(errors(fm(**{field: ""})), [f"{NAME}: {field}: must be non-empty text"])

    def test_subjects_come_from_the_list(self):  # PDL-180
        wrong = "must be a list of 1 to 3 different subjects"
        cases = (([], wrong), ("neonatologia", wrong), (None, wrong), ({"a": 1}, wrong), ([None], wrong), ([3], wrong),
                 ([["neonatologia"]], wrong), (["neonatologia", "neonatologia"], wrong),
                 (["neonatologia", "sono", "cirurgia", "obesidade"], wrong),
                 (["neonatologia", "outra"], "not in the subject list of src/config/posts.json"),
                 (["Neonatologia"], "not in the subject list of src/config/posts.json"),
                 (["Saúde mental"], "not in the subject list of src/config/posts.json"),
                 (["<b>x</b>"], "not in the subject list of src/config/posts.json"))
        for value, message in cases:
            with self.subTest(value=value):
                data = fm()
                data["artigos"][1]["assuntos"] = value
                self.assertEqual(errors(data), [f"{NAME}: artigos[1].assuntos: {message}"])
        for a in POSTS["assuntos"]:
            data = fm()
            data["artigos"][1]["assuntos"] = [a["id"]]
            self.assertEqual(errors(data), [])

    def test_old_edition_tags_are_ignored(self):
        """Nothing writes or shows them (PDL-180). An edition that lands with them must not turn every later PR red."""
        for tags in (["teste"], "teste", None):
            self.assertEqual(errors(fm(tags=tags)), [])

    def test_not_a_mapping(self):
        self.assertEqual(errors(["x"]), [f"{NAME}: frontmatter must be a YAML mapping"])

    def test_all_errors_are_reported(self):
        data = copy.deepcopy(fm(status="retirado", motivoRetirada=None))
        del data["artigos"][0]["url"]
        data["artigos"][1]["categoria"] = "opiniao"
        out = errors(data)
        self.assertEqual(len(out), 3, out)


def edition(day, status="publicado", urls=("https://doi.org/10.0000/a",)):
    """A frontmatter dict dated 2026-12-<day>, with one item per URL."""
    data = fm(data=dt.date(2026, 12, day), status=status,
              motivoRetirada="Erro no resumo." if status == "retirado" else None)
    data["artigos"] = [dict(data["artigos"][0], url=u) for u in urls]
    return data


def name(day):
    return f"2026-12-{day:02d}-resumo.md"


class UrlKeys(unittest.TestCase):
    def test_doi_url_gives_the_doi_in_lowercase(self):
        self.assertIn("doi:10.1001/jama.2026.1", vp.url_keys("https://doi.org/10.1001/JAMA.2026.1"))

    def test_dx_doi_and_trailing_slash_match_doi_org(self):
        self.assertTrue(vp.url_keys("https://dx.doi.org/10.1/x/") & vp.url_keys("https://doi.org/10.1/x"))

    def test_pubmed_url_gives_the_pmid(self):
        self.assertIn("pmid:41000001", vp.url_keys("https://pubmed.ncbi.nlm.nih.gov/41000001/"))
        self.assertIn("pmid:12", vp.url_keys("https://pubmed.ncbi.nlm.nih.gov/0012/"))
        self.assertFalse([k for k in vp.url_keys("https://pubmed.ncbi.nlm.nih.gov/12/x") if k.startswith("pmid:")])

    def test_tier2_url_matches_on_the_normalised_url_only(self):
        a = vp.url_keys("https://WWW.gov.br/anvisa/alerta-b/#topo")
        self.assertEqual(a, vp.url_keys("https://www.gov.br/anvisa/alerta-b"))
        self.assertFalse(a & vp.url_keys("https://www.gov.br/anvisa/alerta-b?v=2"))

    def test_sbp_nonce_does_not_tell_two_documents_apart(self):
        # PDL-152: SBP's download links carry a nonce that changes from one search to the next.
        a = vp.url_keys("https://www.sbp.com.br/?acervo_download=1&nonce=aaa&post_id=62424")
        self.assertEqual(a, vp.url_keys("https://www.sbp.com.br/?acervo_download=1&nonce=bbb&post_id=62424"))
        self.assertEqual(a, vp.url_keys("https://www.sbp.com.br/?acervo_download=1&post_id=62424&nonce=ccc"))
        self.assertFalse(a & vp.url_keys("https://www.sbp.com.br/?acervo_download=1&nonce=aaa&post_id=64192"))
        self.assertFalse(a & vp.url_keys("https://www.sbp.com.br/?acervo_download=1&nonce=aaa"))
        self.assertFalse(a & vp.url_keys("https://www.sbp.com.br/?acervo_download=1&xnonce=aaa&post_id=62424"))

    def test_nonce_counts_on_every_other_host(self):
        for host in ("www.who.int", "www.fda.gov", "evil-sbp.com.br", "sbp.com.br.evil.example"):
            with self.subTest(host=host):
                self.assertFalse(vp.url_keys(f"https://{host}/?nonce=aaa&id=1")
                                 & vp.url_keys(f"https://{host}/?nonce=bbb&id=1"))


class ResolvingUrl(unittest.TestCase):
    """PDL-152: sbp.com.br has no DNS record, so its URLs move to www.sbp.com.br; no other URL changes."""

    def test_bare_sbp_gains_www_and_keeps_the_rest(self):
        for bare, want in {
            "https://sbp.com.br/x/y": "https://www.sbp.com.br/x/y",
            "https://SBP.com.br/X": "https://www.sbp.com.br/X",
            "https://sbp.com.br": "https://www.sbp.com.br",
            "https://sbp.com.br?p=1": "https://www.sbp.com.br?p=1",
            "https://sbp.com.br/?acervo_download=1&nonce=a5&post_id=6":
                "https://www.sbp.com.br/?acervo_download=1&nonce=a5&post_id=6",
            "https://sbp.com.br/x%E2%89%A534/?u=https://sbp.com.br/z#sbp.com.br":
                "https://www.sbp.com.br/x%E2%89%A534/?u=https://sbp.com.br/z#sbp.com.br",
        }.items():
            with self.subTest(url=bare):
                self.assertEqual(vp.resolving_url(bare, SOURCES), want)
                self.assertIsNone(vp.check_url(want, SOURCES))

    def test_every_other_allowed_url_is_unchanged(self):
        urls = [u for u in Url.ALLOWED if u != "https://sbp.com.br/x"]
        self.assertEqual(len(urls), len(Url.ALLOWED) - 1)
        urls += [f"https://{e['domain']}/x" for e in SOURCES["tier2"] if e["domain"] != "sbp.com.br"]
        urls += ["https://www.who.int/x?u=https://sbp.com.br/y", "https://www.who.int/sbp.com.br/x"]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(vp.resolving_url(url, SOURCES), url)

    def test_a_refused_url_is_unchanged_and_still_refused(self):
        refused = [*Url.REFUSED, "http://sbp.com.br/x", "https://user@sbp.com.br/x", "https://sbp.com.br:443/x",
                   "https://sbp.com.br\t/x", "https://sbp.com.br\n/x", " https://sbp.com.br/x",
                   "https://sbp.com.br\\.evil.example/x", "https://sbp.com.br./x", "https://sbp.com.br/a/../b",
                   "https://sbp.com.br%2f.evil.example/x", "//sbp.com.br/x", "sbp.com.br/x", ""]
        for url in refused:
            with self.subTest(url=url):
                self.assertIsNotNone(vp.check_url(url, SOURCES))
                self.assertEqual(vp.resolving_url(url, SOURCES), url)

    def test_only_sbp_is_marked_www_only(self):
        self.assertEqual([e["domain"] for e in SOURCES["tier2"] if e.get("wwwOnly")], ["sbp.com.br"])


class Reuse(unittest.TestCase):
    """F2-11: a URL already published warns; a URL from a withdrawn edition fails."""

    def check(self, day, data, others):
        return vp.check_reuse(name(day), data, {name(d): e for d, e in others.items()})

    def test_url_from_an_earlier_withdrawn_edition_fails(self):
        warnings, errs = self.check(5, edition(5), {1: edition(1, "retirado")})
        self.assertEqual(warnings, [])
        self.assertEqual(len(errs), 1)
        self.assertIn(f"{name(5)}: artigos[0].url:", errs[0])
        self.assertIn(name(1), errs[0])

    def test_withdrawn_match_by_pmid_or_doi_form_fails(self):
        withdrawn = edition(1, "retirado", ("https://pubmed.ncbi.nlm.nih.gov/41000001/",
                                            "https://dx.doi.org/10.0000/B"))
        new = edition(5, urls=("https://pubmed.ncbi.nlm.nih.gov/41000001", "https://doi.org/10.0000/b"))
        self.assertEqual(len(self.check(5, new, {1: withdrawn})[1]), 2)

    def test_url_from_an_earlier_published_edition_warns_only(self):
        warnings, errs = self.check(5, edition(5), {1: edition(1)})
        self.assertEqual(errs, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn(name(1), warnings[0])

    def test_a_later_edition_is_not_reused_from(self):
        # Withdrawing a later edition that reused a URL must not break the earlier one.
        self.assertEqual(self.check(1, edition(1), {5: edition(5, "retirado"), 7: edition(7)}), ([], []))

    def test_withdrawn_edition_is_not_checked(self):
        self.assertEqual(self.check(5, edition(5, "retirado"), {1: edition(1, "retirado")}), ([], []))

    def test_repeated_item_inside_one_edition_is_not_reuse(self):
        data = edition(5, urls=("https://doi.org/10.0000/a", "https://doi.org/10.0000/a"))
        self.assertEqual(self.check(5, data, {}), ([], []))

    def test_the_file_itself_is_not_counted(self):
        self.assertEqual(vp.check_reuse(name(5), edition(5), {name(5): edition(5, "retirado")}), ([], []))

    def test_new_file_alone_is_checked_against_the_folder(self):
        # The generation job's case: one new file, not yet in the folder.
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / name(1)).write_text(
                "---\n" + yaml.safe_dump(edition(1, "retirado"), allow_unicode=True) + "---\n", encoding="utf-8")
            editions = vp.read_editions(Path(d))
        self.assertEqual(len(vp.check_reuse(name(5), edition(5), editions)[1]), 1)


def run_cli(folder):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = vp.main([str(folder)])
    return code, out.getvalue() + err.getvalue()


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, frontmatter, body="Corpo.\n"):
        (self.dir / name).write_text(f"---\n{frontmatter}---\n\n{body}", encoding="utf-8")

    def test_empty_or_missing_folder_passes(self):
        self.assertEqual(run_cli(self.dir)[0], 0)
        self.assertEqual(run_cli(self.dir / "nao-existe")[0], 0)

    def test_valid_file_passes(self):
        self.write(NAME, VALID)
        code, out = run_cli(self.dir)
        self.assertEqual(code, 0, out)
        self.assertIn("1 file(s) OK", out)

    def test_invalid_file_fails_with_the_field(self):
        self.write(NAME, VALID.replace('    url: "https://doi.org/10.0000/a"\n', ""))
        code, out = run_cli(self.dir)
        self.assertEqual(code, 1)
        self.assertIn(f"{NAME}: artigos[0].url: missing", out)

    def test_no_frontmatter_or_bad_yaml_fails(self):
        (self.dir / NAME).write_text("Sem frontmatter.\n", encoding="utf-8")
        self.assertIn("no frontmatter", run_cli(self.dir)[1])
        self.write(NAME, "titulo: [\n")
        code, out = run_cli(self.dir)
        self.assertEqual(code, 1)
        self.assertIn("not valid YAML", out)

    def write_edition(self, day, status="publicado"):
        self.write(name(day), yaml.safe_dump(edition(day, status), allow_unicode=True))

    def test_reused_published_url_warns_and_passes(self):
        self.write_edition(1)
        self.write_edition(5)
        code, out = run_cli(self.dir)
        self.assertEqual(code, 0, out)
        self.assertIn(f"warning: {name(5)}: artigos[0].url:", out)

    def test_url_from_withdrawn_edition_fails(self):
        self.write_edition(1, "retirado")
        self.write_edition(5)
        code, out = run_cli(self.dir)
        self.assertEqual(code, 1)
        self.assertIn(f"{name(5)}: artigos[0].url:", out)

    def test_yaml_tags_are_not_executed(self):
        self.write(NAME, "titulo: !!python/object/apply:os.system ['true']\n")
        code, out = run_cli(self.dir)
        self.assertEqual(code, 1)
        self.assertIn("not valid YAML", out)


if __name__ == "__main__":
    unittest.main()

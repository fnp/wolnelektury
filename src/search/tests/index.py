# This file is part of Wolne Lektury, licensed under GNU Affero GPLv3 or later.
# Copyright © Fundacja Wolne Lektury. See NOTICE for more information.
#
from django.conf import settings
from django.test.utils import override_settings
from catalogue.test_utils import WLTestCase, get_fixture
from catalogue.models import Book
import catalogue
import opds


class BookSearchTests(WLTestCase):
    def setUp(self):
        WLTestCase.setUp(self)

        with override_settings(NO_SEARCH_INDEX=False):
            self.do_doktora = Book.from_xml_file(
                get_fixture('do-doktora.xml', opds))
            self.do_anusie = Book.from_xml_file(
                get_fixture('fraszka-do-anusie.xml', catalogue))

    def test_search_perfect_parts(self):
        response = self.client.get('/szukaj/?q=Jakoż hamować')
        res = response.context['results']
        self.assertEqual(len(res['snippet']), 1)
        for b, s in res['snippet'].items():
             self.assertEqual(b.id, self.do_anusie.id)


class BookQueryTests(WLTestCase):
    def setUp(self):
        super().setUp()
        for slug, title, author in [
            ('dziady-czesc-iii', 'Dziady, część III', 'Adam Mickiewicz'),
            ('chlopi', 'Chłopi', 'Władysław Stanisław Reymont'),
            ('lalka-tom-pierwszy', 'Lalka, tom pierwszy', 'Bolesław Prus'),
            ('pan-i-pies', 'Pan i pies', 'Tadeusz Nowak'),
            ('pan-tadeusz', 'Pan Tadeusz', 'Adam Mickiewicz'),
            ('hkt', 'H.K.T.', 'Henryk Sienkiewicz'),
            ('tren-xix', 'Tren XIX albo Sen', 'Jan Kochanowski'),
            ('ogniem-i-mieczem-tom-drugi', 'Ogniem i mieczem, tom drugi', 'Henryk Sienkiewicz'),
            ('za-chlebem', 'Za chlebem', 'Henryk Sienkiewicz'),
            ('r-u-r', 'R. U. R.', 'Karel Čapek'),
            ('tajemnicza-wyspa', 'Tajemnicza wyspa', 'Juliusz Verne'),
            ('tajemnicza-wyspa-tom-v', 'Tajemnicza wyspa, tom V', 'Juliusz Verne'),
        ]:
            Book.objects.create(slug=slug, title=title)
            Book.objects.filter(slug=slug).update(cached_author=author)

    def search(self, query):
        response = self.client.get('/szukaj/', {'q': query})
        return [book.slug for book in response.context['results']['book']]

    def hints(self, term):
        response = self.client.get('/szukaj/hint/', {'term': term})
        return [hint['slug'] for hint in response.json()]

    def test_title_with_author(self):
        self.assertEqual(self.search('dziady mickiewicz'), ['dziady-czesc-iii'])
        self.assertEqual(self.search('Reymont Chłopi'), ['chlopi'])
        self.assertEqual(self.search('W. S. Reymont, Chłopi'), ['chlopi'])
        self.assertEqual(self.search('R. U. R. Čapek'), ['r-u-r'])

    def test_author_only(self):
        self.assertEqual(self.search('mickiewicz'), [])
        self.assertEqual(self.search('H. Sienkiewicz'), [])

    def test_title_matches_first(self):
        self.assertEqual(self.search('pan tadeusz'), ['pan-tadeusz', 'pan-i-pies'])

    def test_whole_book_and_its_part(self):
        whole = Book.objects.get(slug='tajemnicza-wyspa')
        part = Book.objects.get(slug='tajemnicza-wyspa-tom-v')
        part.ancestor.add(whole)
        self.assertEqual(self.search('tajemnicza wyspa'), [whole.slug])
        self.assertEqual(self.search('tajemnicza wyspa verne'), [whole.slug])
        # A weaker match ("V." as in "Verne") doesn't hide the title found so far.
        self.assertEqual(self.search('Tajemnicza wyspa V.'), [part.slug, whole.slug])

    def test_part_number(self):
        for query, slugs in [
            ('dziady 3', ['dziady-czesc-iii']),
            ('dziady cz. 3', ['dziady-czesc-iii']),
            ('dziady część trzecia', ['dziady-czesc-iii']),
            ('dziady 2', []),
            ('lalka tom 1', ['lalka-tom-pierwszy']),
            ('lalka tom I', ['lalka-tom-pierwszy']),
            ('lalka cz. 1 prus', ['lalka-tom-pierwszy']),
            ('tren 19', ['tren-xix']),
            ('tren 9', []),
            ('Tren V. Kochanowski', []),
            ('ogniem i mieczem czesc II', ['ogniem-i-mieczem-tom-drugi']),
            ('ogniem i mieczem 1', []),
            ('tom trzeci', ['dziady-czesc-iii']),
            ('część', ['dziady-czesc-iii']),
        ]:
            with self.subTest(query=query):
                self.assertEqual(self.search(query), slugs)

    def test_punctuation(self):
        self.assertEqual(self.search('...'), [])
        self.assertEqual(self.search('H.K.T.'), ['hkt'])

    def test_hint_without_diacritics(self):
        self.assertEqual(self.hints('chłop'), ['chlopi'])
        self.assertEqual(self.hints('chlop'), ['chlopi'])
        self.assertEqual(self.hints('chl'), ['za-chlebem', 'chlopi'])

    def test_hint_with_special_characters(self):
        for term in '(', '***', 'chłop(':
            self.assertEqual(self.client.get('/szukaj/hint/', {'term': term}).status_code, 200)
            self.assertEqual(self.client.get('/api/4/search/hint/', {'q': term}).status_code, 200)

    def test_api_hint_with_punctuation(self):
        for term, slug in [
            ('h.k', 'hkt'),
            ('H.K.T.', 'hkt'),
            ('lalka.', 'lalka-tom-pierwszy'),
            ('lalka?', 'lalka-tom-pierwszy'),
        ]:
            response = self.client.get('/api/4/search/hint/', {'q': term})
            self.assertEqual([hint['slug'] for hint in response.json()], [slug])

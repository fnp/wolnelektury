import re
from functools import reduce
from operator import or_

from django.conf import settings
from django.contrib.postgres.search import SearchQuery, SearchVector
from slugify import slugify


# Deprecated
UnaccentSearchQuery = SearchQuery


def UnaccentSearchVector(*expressions):
    return SearchVector(*expressions, config=settings.SEARCH_CONFIG)


ORDINALS = [
    ('pierwszy', 'pierwsza'), ('drugi', 'druga'), ('trzeci', 'trzecia'),
    ('czwarty', 'czwarta'), ('piąty', 'piąta'), ('szósty', 'szósta'),
    ('siódmy', 'siódma'), ('ósmy', 'ósma'), ('dziewiąty', 'dziewiąta'),
    ('dziesiąty', 'dziesiąta'), ('jedenasty', 'jedenasta'), ('dwunasty', 'dwunasta'),
]


def to_roman(number):
    tens = ['', 'X', 'XX', 'XXX', 'XL']
    ones = ['', 'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX']
    return tens[number // 10] + ones[number % 10]


# Words which mean the same in a title: "dziady cz. 3" is "Dziady, część III",
# "lalka tom II" is "Lalka, tom drugi" and "tren 19" is "Tren XIX".
SAME_WORDS = [('cz', 'część', 't', 'tom')] + [
    (str(number), to_roman(number)) + (ORDINALS[number - 1] if number <= len(ORDINALS) else ())
    for number in range(1, 50)
]
WORD_FORMS = {slugify(word): words for words in SAME_WORDS for word in words}


def get_word_forms(word):
    """
    Returns the word along with other words which mean the same in a title.
    """
    if word == 'i':
        # It means "and", only "I" is a number.
        return {word}
    return {word, *WORD_FORMS.get(slugify(word), ())}


def get_word_queries(text):
    """
    Returns a separate SearchQuery for each word of the text.
    Next to at least two other words, an initial matches any word starting with it.
    """
    words = set(re.findall(r'\w+', text))
    initials = set(re.findall(r'\b([^\W\d_])\.', text))
    if len(words - initials) > 1:
        words = words - initials | {initial + ':*' for initial in initials}
    return [
        reduce(or_, (
            SearchQuery(form, config=settings.SEARCH_CONFIG, search_type='raw')
            for form in get_word_forms(word)
        ))
        for word in words
    ]


DIACRITICS = {
    'a': 'aąáàâä',
    'c': 'cćçč',
    'e': 'eęéèêë',
    'i': 'iíîï',
    'l': 'lł',
    'n': 'nńñ',
    'o': 'oóôöò',
    's': 'sśš',
    'u': 'uúüùû',
    'z': 'zźżž',
}


def ignore_diacritics(regex):
    """
    Lets plain letters match letters with diacritics, so that "chlopi" finds "Chłopi".
    """
    return ''.join(
        '[%s]' % DIACRITICS[c.lower()] if c.lower() in DIACRITICS else c
        for c in regex
    )

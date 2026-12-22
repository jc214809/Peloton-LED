"""The shoutout card: an instructor called the rider out in a live class (ROADMAP 38; Joel's pick from real-data
mock-ups, 2026-12-22).

First the card, the PR card's entrance with a megaphone rising where the trophy sits through the confetti: the
instructor in gold, `SHOUTED / YOU OUT`, and `AT 18:32` (the time in class) in grey. 64x32: a 14 px megaphone on the
left, the lines centred in the columns beside it. Then the quote, signed: what the instructor said from the rider's
name through the next caption, wrapped and centred, the name in gold, `- JESS SIMS` on the bottom row; no confetti
behind it (specks in the 4x6 letters on 32 rows). The quote's pages split evenly (7 lines on 32 rows are 3, 2, 2,
never one orphan word). The 5x8 font's period is a plus sign, so a period in the quote is drawn as a 2x2 dot.

state: a shoutout from the snapshot (peloton.feeds.shoutouts.find_shoutout plus the class's details).
"""

from typing import Any

from display.display import get_text_width, loaded_fonts
from driver import graphics
from peloton.feeds.shoutouts import valid_shoutout

from .celebration_screen import INTRO_SECONDS, RISE_SECONDS, draw_confetti
from .screen import Screen

_GOLD = (255, 215, 0)
_WHITE = (255, 255, 255)
_GREY = (150, 150, 170)
_DIM = (70, 70, 90)

# The card holds this long, then each quote page this long (Jen's 50 bootcamps: 11 s on 64x64, 15 s on 64x32).
CARD_SECONDS = 3.0
QUOTE_PAGE_SECONDS = 4.0

# Flat-facet megaphones: '#' body, '+' handle, '~' sound lines. 18 px on 64 rows, 14 px on 32.
MEGAPHONE = (
    '.............~....',
    '..........##...~..',
    '........####.~....',
    '......######...~~.',
    '..##########......',
    '.###########..~~~~',
    '.###########......',
    '.###########..~~~~',
    '..##########......',
    '...++.######...~~.',
    '...++...####.~....',
    '...++.....##...~..',
    '...++.........~...',
)
MEGAPHONE_SMALL = (
    '........#...~.',
    '......###..~..',
    '..#######.....',
    '.########.~~~.',
    '.########.....',
    '..#######.~~~.',
    '..+...###.....',
    '..+.....#..~..',
    '...........~..',
)
_MEGAPHONE_COLORS = {'#': (255, 120, 40), '+': (200, 200, 220), '~': _GOLD}
QUOTE_MARK = ('##.##', '##.##', '.#..#', '#..#.')

# 64 rows: the megaphone's resting place and the card's baselines; the quote's first baseline and the signature's.
_TALL_MEGA_LEFT, _TALL_MEGA_TOP = (64 - len(MEGAPHONE[0])) // 2, 8
_TALL_WHO, _TALL_SHOUTED, _TALL_OUT, _TALL_AT = 33, 45, 54, 62
_TALL_QUOTE_TOP, _TALL_SIGN = 14, 62
# 32 rows: the megaphone on the left, centred on the rows; the lines in the columns past it.
_SHORT_MEGA_LEFT, _SHORT_MEGA_TOP = 1, (32 - len(MEGAPHONE_SMALL)) // 2
_SHORT_TEXT_LEFT = 17
_SHORT_WHO, _SHORT_SHOUTED, _SHORT_OUT, _SHORT_AT = 7, 14, 21, 30
_SHORT_QUOTE_TOP, _SHORT_SIGN = 6, 31
# Room for a line of the quote, and the fonts' fixed advances (5x8 on 64 rows, 4x6 everywhere): monospace, so the
# rotation can count the quote's pages without loading a font.
_ROOM = 62
_BIG_ADVANCE, _SMALL_ADVANCE = 5, 4
# Lines a quote page holds: 64 rows in the 5x8 font, or the 4x6 when a word is too wide for it; 32 rows.
_TALL_BIG_LINES, _TALL_SMALL_LINES, _SHORT_LINES = 5, 6, 3
_TALL_BIG_STEP, _SMALL_STEP = 9, 7


def time_in_class(seconds) -> str:
    """The caption's time in class: 18:32, or 1:02:15 from an hour."""
    total = max(0, int(seconds))
    hours, rest = divmod(total, 3600)
    return f'{hours}:{rest // 60:02d}:{rest % 60:02d}' if hours else f'{rest // 60}:{rest % 60:02d}'


def _words(entry) -> list[tuple[str, bool]]:
    """The quote's words in capitals, each with whether it is the rider's name (gold)."""
    mine = entry.get('name_words', 0)
    return [(word.upper(), i < mine) for i, word in enumerate(entry['quote'].split())]


def _wrap(words, per_line) -> list[list[tuple[str, bool]]]:
    """Words into lines of at most per_line characters; a word longer than a line is cut across lines."""
    pieces = [(word[i : i + per_line], gold) for word, gold in words for i in range(0, len(word), per_line)]
    lines, line, used = [], [], 0
    for word, gold in pieces:
        if line and used + 1 + len(word) > per_line:
            lines.append(line)
            line, used = [], 0
        used += len(word) + (1 if line else 0)
        line.append((word, gold))
    return lines + [line] if line else lines


def split_pages(lines, most) -> list[list]:
    """At most `most` lines a page, spread evenly so the last page isn't an orphan (7 lines, 3 a page: 3, 2, 2)."""
    count = max(1, -(-len(lines) // most))
    base, extra = divmod(len(lines), count)
    pages, start = [], 0
    for page in range(count):
        size = base + (1 if page < extra else 0)
        pages.append(lines[start : start + size])
        start += size
    return pages


def quote_layout(entry, height) -> tuple[bool, list[list[list[tuple[str, bool]]]]]:
    """(big font, pages of lines) for the quote: on 64 rows the 5x8 font unless a word is too wide for it."""
    words = _words(entry)
    big = height >= 64 and all(len(word) * _BIG_ADVANCE <= _ROOM for word, _ in words)
    per_line = _ROOM // (_BIG_ADVANCE if big else _SMALL_ADVANCE)
    most = (_TALL_BIG_LINES if big else _TALL_SMALL_LINES) if height >= 64 else _SHORT_LINES
    return big, split_pages(_wrap(words, per_line), most)


def shoutout_page_seconds(entry, height) -> float:
    """The card, then each quote page (a one-page quote shows once)."""
    if not valid_shoutout(entry):
        return CARD_SECONDS
    return CARD_SECONDS + QUOTE_PAGE_SECONDS * len(quote_layout(entry, height)[1])


def _draw(matrix, font, x, y, color, text) -> None:
    graphics.DrawText(matrix, font, x, y, graphics.Color(*color), text)


def _draw_word(matrix, font, x, y, color, word) -> None:
    """A word, its periods as 2x2 dots in a font whose own period is a plus (the 5x8)."""
    if font.height < 8 or '.' not in word:
        _draw(matrix, font, x, y, color, word)
        return
    advance = get_text_width(font, '.')
    for char in word:
        if char == '.':
            for dx in (1, 2):
                for dy in (-1, 0):
                    matrix.SetPixel(x + dx, y + dy, *color)
        else:
            _draw(matrix, font, x, y, color, char)
        x += advance


def _art(matrix, rows, left, top, colors) -> None:
    for y, row in enumerate(rows):
        for x, cell in enumerate(row):
            if cell in colors and 0 <= top + y < matrix.height:
                matrix.SetPixel(left + x, top + y, *colors[cell])


def _centred(matrix, font, y, color, text, left=0, right=63) -> None:
    _draw(matrix, font, left + max((right + 1 - left - get_text_width(font, text)) // 2, 0), y, color, text)


def _who(name, font, room) -> str:
    """The instructor's name, else their first name when it doesn't fit (`CHARLOTTE`)."""
    name = name.upper()
    return name if get_text_width(font, name) <= room or ' ' not in name else name.split()[0]


class ShoutoutScreen(Screen):
    """The megaphone card, then the signed quote a page at a time."""

    animated = True
    atomic_frames = True
    # 20 fps, as on the PR card: slower makes the confetti jump instead of fall.
    frame_seconds = 0.05

    def __init__(self):
        self.elapsed = 0.0

    def on_enter(self, matrix, state=None):
        self.elapsed = 0.0

    def update(self, dt):
        self.elapsed += max(0, dt)

    def render(self, matrix, state: Any | None = None) -> bool:
        if not valid_shoutout(state):
            return False
        if self.elapsed < CARD_SECONDS:
            self._card(matrix, state)
            return True
        big, pages = quote_layout(state, matrix.height)
        index = min(int((self.elapsed - CARD_SECONDS) // QUOTE_PAGE_SECONDS), len(pages) - 1)
        self._quote(matrix, state, big, pages[index])
        return True

    def _card(self, matrix, entry) -> None:
        draw_confetti(matrix, self.elapsed)
        rise = 1 - (1 - min(1.0, self.elapsed / RISE_SECONDS)) ** 3
        tall = matrix.height >= 64
        art, left, rest = (MEGAPHONE, _TALL_MEGA_LEFT, _TALL_MEGA_TOP) if tall else (MEGAPHONE_SMALL, _SHORT_MEGA_LEFT, _SHORT_MEGA_TOP)
        _art(matrix, art, left, round(matrix.height - (matrix.height - rest) * rise), _MEGAPHONE_COLORS)
        if self.elapsed < INTRO_SECONDS:
            return
        titles, info = loaded_fonts['titles'], loaded_fonts['info']
        at = f'AT {time_in_class(entry["offset"])}'
        name = entry.get('instructor', '')
        if tall:
            if name:
                who = _who(name, titles, _ROOM)
                font = titles if get_text_width(titles, who) <= _ROOM else info
                _centred(matrix, font, _TALL_WHO, _GOLD, who)
            _centred(matrix, titles, _TALL_SHOUTED, _WHITE, 'SHOUTED')
            _centred(matrix, titles, _TALL_OUT, _WHITE, 'YOU OUT')
            _centred(matrix, info, _TALL_AT, _GREY, at)
            return
        room = 63 - _SHORT_TEXT_LEFT
        if name:
            _centred(matrix, titles, _SHORT_WHO, _GOLD, _who(name, titles, room), _SHORT_TEXT_LEFT)
        _centred(matrix, titles, _SHORT_SHOUTED, _WHITE, 'SHOUTED', _SHORT_TEXT_LEFT)
        _centred(matrix, titles, _SHORT_OUT, _WHITE, 'YOU OUT', _SHORT_TEXT_LEFT)
        _centred(matrix, info, _SHORT_AT, _GREY, at, _SHORT_TEXT_LEFT)

    def _quote(self, matrix, entry, big, lines) -> None:
        tall = matrix.height >= 64
        font = loaded_fonts['titles'] if big else loaded_fonts['info']
        step = _TALL_BIG_STEP if big else _SMALL_STEP
        if tall:
            _art(matrix, QUOTE_MARK, 1, 1, {'#': _DIM})
        y = _TALL_QUOTE_TOP if tall else _SHORT_QUOTE_TOP
        space = get_text_width(font, ' ')
        for line in lines:
            width = sum(get_text_width(font, word) for word, _ in line) + space * (len(line) - 1)
            x = 1 + (_ROOM - width) // 2
            for word, gold in line:
                _draw_word(matrix, font, x, y, _GOLD if gold else _WHITE, word)
                x += get_text_width(font, word) + space
            y += step
        name = entry.get('instructor', '')
        if name:
            sign_font = loaded_fonts['titles']
            signature = '- ' + _who(name, sign_font, _ROOM - 6)
            _draw(matrix, sign_font, 63 - get_text_width(sign_font, signature), _TALL_SIGN if tall else _SHORT_SIGN, _GOLD, signature)

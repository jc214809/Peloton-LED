"""The challenges page: one Peloton challenge's progress toward its next tier.

64 rows ("C1", Joel's pick on 2026-11-14): the title in gold, a smooth ring from the current tier to the next
one in the next tier's colour, the number and unit inside it, and `497 TO 6K` along the bottom.
32 rows ("A"): the title, the number, a bar from tier to tier, then the current tier and `497 TO 6K`.
At its top tier (Activity at Gold) the ring or bar is full in that tier's colour, `GOLD EARNED` runs along the
bottom in it, the intro's flash lights the whole ring, not just its end, and from then on small stars in that
colour twinkle in turn round the ring (64 rows) or beside the number (32 rows) for as long as the page is up.
State: one record from peloton.feeds.challenges (validated again here: the cache can hold anything).

Each time the page is shown it plays a short intro, like the journey page's (20 fps, settled by INTRO_SECONDS):
the title, unit and bottom line are there from the first frame; the ring (64 rows) or the bar (32 rows) fills
from empty to the real figure with an ease-out while the number counts up with it, and on 64 rows the ring's
leading end then flashes once. After that the page holds still (but for a top tier's stars), and that settled
frame is the page.
"""

import math
from bisect import bisect_right
from functools import lru_cache

from display.display import get_text_width, loaded_fonts
from driver import graphics
from peloton.feeds.challenges import MONTH_ABBREVIATIONS, UNEARNED, complete, tier_progress, valid_challenge

from .journey_screen import ease_out
from .screen import Screen

WHITE = (255, 255, 255)
GOLD = (255, 215, 0)
GREY = (145, 165, 190)
BAR_TRACK = (35, 35, 35)
RING_TRACK = (28, 28, 34)
# Named tiers in their own colour; numbered ones (`6K`) and any other name in gold.
TIER_COLORS = {'BRONZE': (205, 127, 50), 'SILVER': (200, 200, 210), 'GOLD': GOLD}

# The ring (64 rows): centre, outer radius and width in pixels; pixel centres sit at x + 0.5.
RING_CENTRE = (32, 33.5)  # rows 12-54 of 64: 4 blank rows above (under the title) and 3 below (above the line)
RING_RADIUS = 21.5
RING_WIDTH = 3
SUBSAMPLES = 5  # per side: each pixel's coverage is measured at 5 x 5 points
# The intro, in seconds from the page appearing: the sweep (bar and number), then the flash on the ring's end.
FRAME_SECONDS = 0.05  # 20 fps
SWEEP_SECONDS = 0.8
INTRO_SECONDS = 1.0  # the flash is over, the page holds still (a test checks)
SWEEP_FRAMES = round(SWEEP_SECONDS / FRAME_SECONDS)
FLASH_FRAMES = round((INTRO_SECONDS - SWEEP_SECONDS) / FRAME_SECONDS)
FLASH_PEAK = 0.7  # at most this much of the way to white
FLASH_RADIUS = 4.5  # pixels from the ring's end that brighten
# A top tier's stars (Joel's pick 2026-11-22, "twinkle"): (x, y, frame offset) of each one's centre, clear of
# the ring, title, bottom line (64 rows) and bar (32 rows) at their largest. Each grows to its largest arm and
# back over TWINKLE_SIZES, then rests until its cycle comes round again, the offsets taking them in turn.
TWINKLE_STARS_64 = ((6, 14, 0), (57, 15, 7), (6, 25, 5), (58, 29, 11), (4, 44, 12), (59, 47, 3), (10, 52, 9), (53, 53, 15))
TWINKLE_STARS_32 = ((4, 10, 0), (59, 11, 9), (9, 15, 4), (54, 15, 13))
TWINKLE_SIZES = (0, 1, 2, 3, 2, 1)
TWINKLE_CYCLE = 18  # frames
# The number inside the ring: the widest advance that clears the ring's inside at its rows.
RING_NUMBER_WIDTH = 33
# The unit under it, in the 4 px `stats` font: the ring's inside is 31 px wide at its row.
RING_UNIT_WIDTH = 31


def tier_color(title):
    return TIER_COLORS.get(str(title or '').strip().upper(), GOLD)


def ring_color(challenge):
    """The next tier's colour; the earned one's at the top tier."""
    return tier_color((challenge['next'] or challenge['tier'])['title'])


def earned_line(challenge, font, width):
    """`GOLD EARNED` at the top tier; just `GOLD` when that is too wide."""
    line = f'{challenge["tier"]["title"]} EARNED'
    return line if get_text_width(font, line) <= width else challenge['tier']['title']


def tier_label(tier):
    """The current tier as the 64x32 page writes it: 0 before the first one."""
    return '0' if tier['title'] == UNEARNED else tier['title']


@lru_cache(maxsize=1)
def _ring_geometry():
    """The part of the ring that never changes, measured once (5 x 5 samples per pixel, the slow part): for each
    pixel the band's samples, their angle round from 12 o'clock and whether the start's round cap covers them.
    Any fraction then takes a bisect per pixel instead of 25 distance checks."""
    cx, cy = RING_CENTRE
    outer, width = RING_RADIUS, RING_WIDTH
    inner, mid = outer - width, outer - width / 2
    start = (cx, cy - mid)
    cells = []
    for y in range(int(cy - outer) - 1, int(cy + outer) + 2):
        for x in range(int(cx - outer) - 1, int(cx + outer) + 2):
            centre = math.hypot(x + 0.5 - cx, y + 0.5 - cy)
            if centre < inner - 1 or centre > outer + 1:
                continue  # wholly inside or outside the band (caps stay within it)
            samples, covered, angles = [], 0, []
            for i in range(SUBSAMPLES):
                for j in range(SUBSAMPLES):
                    px, py = x + (i + 0.5) / SUBSAMPLES, y + (j + 0.5) / SUBSAMPLES
                    if not inner <= math.hypot(px - cx, py - cy) <= outer:
                        continue
                    angle = math.atan2(px - cx, cy - py) % math.tau
                    under_start = math.hypot(px - start[0], py - start[1]) <= width / 2
                    samples.append((px, py, angle, under_start))
                    if under_start:
                        covered += 1
                    else:
                        angles.append(angle)
            if samples:
                cells.append((x, y, x + 0.5, y + 0.5, len(samples), covered, sorted(angles), tuple(samples)))
    return tuple(cells)


def ring_end(fraction):
    """Where the arc's round end is centred (the middle of the band, `fraction` of the way round)."""
    mid = RING_RADIUS - RING_WIDTH / 2
    end = math.tau * fraction
    return RING_CENTRE[0] + mid * math.sin(end), RING_CENTRE[1] - mid * math.cos(end)


@lru_cache(maxsize=256)
def ring_pixels(fraction, color):
    """Every lit pixel of the ring as (x, y, r, g, b): the arc runs clockwise from 12 o'clock to `fraction` of
    the way round in `color`, with round ends, over the faint track. Each pixel is shaded by how much of it the
    arc and track cover (5 x 5 samples), so the edges are smooth. Cached: the page draws the same ring often
    (the intro's 17 rings per challenge are the same on every pass)."""
    end = math.tau * fraction
    ex, ey = ring_end(fraction)
    half = RING_WIDTH / 2
    total = SUBSAMPLES * SUBSAMPLES
    pixels = []
    for x, y, mx, my, band, covered, angles, samples in _ring_geometry():
        if fraction <= 0:
            lit = 0
        elif math.hypot(mx - ex, my - ey) <= half + 0.75:  # the end cap reaches into this pixel: sample it
            lit = sum(1 for px, py, angle, under_start in samples if under_start or angle <= end or math.hypot(px - ex, py - ey) <= half)
        else:
            lit = covered + bisect_right(angles, end)
        track = band - lit
        pixels.append((x, y) + tuple(min(255, round(color[k] * lit / total + RING_TRACK[k] * track / total)) for k in range(3)))
    return tuple(pixels)


def intro_frame(elapsed):
    """Whole 20 fps frames since the page appeared (the intro is drawn in steps, so the cached rings repeat)."""
    return int(max(0.0, elapsed) / FRAME_SECONDS + 1e-9)


def sweep(elapsed):
    """How far the ring, bar and number have got: 0 at the start, 1 from SWEEP_SECONDS on (ease-out)."""
    return ease_out(min(intro_frame(elapsed), SWEEP_FRAMES) / SWEEP_FRAMES)


def flash(elapsed):
    """How white the ring's end is: 0 until the sweep lands, a brief swell and fall over the next frames, then 0."""
    frame = intro_frame(elapsed) - SWEEP_FRAMES
    if not 0 <= frame < FLASH_FRAMES:
        return 0.0
    return FLASH_PEAK * math.sin(math.pi * (frame + 0.5) / FLASH_FRAMES)


def flashed(pixels, fraction, strength, whole=False):
    """`pixels` with those near the arc's end blended toward white by `strength` (less with distance); every lit
    one evenly when `whole` (a top tier earned)."""
    if strength <= 0 or fraction <= 0:
        return pixels
    ex, ey = ring_end(fraction)
    track = RING_TRACK
    out = []
    for x, y, r, g, b in pixels:
        weight = strength if whole else strength * (1 - math.hypot(x + 0.5 - ex, y + 0.5 - ey) / FLASH_RADIUS)
        if weight > 0 and (r, g, b) != track:
            r, g, b = (round(c + (255 - c) * weight) for c in (r, g, b))
        out.append((x, y, r, g, b))
    return out


def star_size(elapsed, offset, largest):
    """How long one star's arms are now: 0 until the sweep lands, then growing, shrinking and resting in turn."""
    frame = intro_frame(elapsed) - SWEEP_FRAMES
    if frame < 0:
        return 0
    phase = (frame + offset) % TWINKLE_CYCLE
    return min(largest, TWINKLE_SIZES[phase]) if phase < len(TWINKLE_SIZES) else 0


def star_pixels(x, y, size, color):
    """A crisp + star: a white centre, arms in `color`, their tips at half brightness."""
    if size <= 0:
        return []
    pixels = [(x, y, WHITE)]
    for d in range(1, size + 1):
        arm = color if d < size else tuple(c // 2 for c in color)
        pixels += [(x + d, y, arm), (x - d, y, arm), (x, y + d, arm), (x, y - d, arm)]
    return pixels


def _twinkle(matrix, stars, elapsed, color, largest):
    for x, y, offset in stars:
        for px, py, c in star_pixels(x, y, star_size(elapsed, offset, largest), color):
            matrix.SetPixel(px, py, *c)


def counted_shown(shown, grown):
    """Peloton's `shown` figure `grown` (0 to 1) of the way up from 0, with the same commas and decimals; `shown`
    itself once grown, or when it isn't a plain number."""
    if grown >= 1:
        return shown
    try:
        value = float(shown.replace(',', ''))
    except ValueError:
        return shown
    if not math.isfinite(value):
        return shown
    decimals = len(shown.split('.')[1]) if '.' in shown else 0
    return f'{value * grown:{"," if "," in shown else ""}.{decimals}f}'


def _text(matrix, font, x, y, color, text):
    graphics.DrawText(matrix, font, x, y, graphics.Color(*color), text)


def _centre(matrix, font, y, color, text):
    _text(matrix, font, max((matrix.width - get_text_width(font, text) + 1) // 2, 0), y, color, text)


def _centre_at(matrix, font, cx, y, color, text):
    _text(matrix, font, cx - (get_text_width(font, text) - 1) // 2, y, color, text)


# Words a cut title never ends on: 'NOV RUNNING AND' reads as a mistake.
_DANGLING = {'AND', '&', 'OF', 'THE', 'TO', 'FOR', 'WITH', 'IN', 'ON', 'A', 'AN', '+', '-'}


def fitted_title(title, fonts, width):
    """(font, text) for the title: the first font it fits, else the last one with words dropped from the end
    (never a leading month, `NOV`, nor ending on a word like `AND`), else cut to fit."""
    for font in fonts:
        if get_text_width(font, title) <= width:
            return font, title
    font, words = fonts[-1], title.split()
    keep = 2 if words[0] in MONTH_ABBREVIATIONS.values() else 1  # the month stays, and the word after it
    while len(words) > keep:
        words.pop()
        if words[-1] in _DANGLING:
            continue
        if get_text_width(font, ' '.join(words)) <= width:
            return font, ' '.join(words)
    text = title
    while text and get_text_width(font, text) > width:
        text = text[:-1]
    return font, text


def compact_number(shown):
    """A number too wide for the ring: '123,456' -> '123K'."""
    try:
        value = float(shown.replace(',', ''))
    except ValueError:
        return shown
    return f'{value / 1000:.0f}K' if value >= 1000 else shown


def ring_number(shown):
    """(font, text) for the number inside the ring: in 6x13B, else smaller, else 123K; never without its comma."""
    bold, small = loaded_fonts['title_bold'], loaded_fonts['titles']
    for font, text in ((bold, shown), (small, shown)):
        if get_text_width(font, text) <= RING_NUMBER_WIDTH:
            return font, text
    return bold, compact_number(shown)


def remaining_line(challenge, font, width):
    """`497 TO 6K`; `497 TO GO` when the tier's name makes it too wide; else just the number."""
    to_next = challenge['to_next']
    for line in (f'{to_next} TO {challenge["next"]["title"]}', f'{to_next} TO GO'):
        if get_text_width(font, line) <= width:
            return line
    return to_next


def stars_beside(number, font):
    """The 32-row stars that clear the number (largest arm 2, two columns' gap): none beside 123,456."""
    width = get_text_width(font, number)
    left = max((64 - width + 1) // 2, 0)
    right = left + width - 1
    return tuple(star for star in TWINKLE_STARS_32 if star[0] + 4 < left or star[0] - 4 > right)


class ChallengeScreen(Screen):
    animated = True
    atomic_frames = True
    frame_seconds = FRAME_SECONDS

    def __init__(self):
        self.elapsed = 0.0
        _ring_geometry()  # measured now, not during the first page's intro

    def on_enter(self, matrix, state=None):
        self.elapsed = 0.0

    def update(self, dt):
        self.elapsed += max(0, dt)

    def render(self, matrix, state=None):
        if not valid_challenge(state) or (state.get('next') is None and not complete(state)):
            return False
        if matrix.height < 64:
            return self._render_short(matrix, state)
        fonts = loaded_fonts
        font, title = fitted_title(state['title'], [fonts['titles'], fonts['stats']], matrix.width)
        _centre(matrix, font, 8, GOLD, title)
        fraction = round(tier_progress(state), 3)
        grown = sweep(self.elapsed)
        shown_fraction = round(fraction * grown, 3)
        done = complete(state)
        pixels = ring_pixels(shown_fraction, ring_color(state))
        for x, y, r, g, b in flashed(pixels, fraction, flash(self.elapsed), whole=done):
            matrix.SetPixel(x, y, r, g, b)
        cx = RING_CENTRE[0]
        font, final = ring_number(state['shown'])
        number = counted_shown(state['shown'], grown)
        if final != state['shown']:  # the final figure went to `123K`: the count does too
            number = compact_number(number)
        _centre_at(matrix, font, cx, 36, WHITE, number)
        unit = state['unit']
        while unit and get_text_width(fonts['stats'], unit) > RING_UNIT_WIDTH:
            unit = unit[:-1]
        _centre_at(matrix, fonts['stats'], cx, 43, GREY, unit)
        if done:
            _centre(matrix, fonts['stats'], 63, ring_color(state), earned_line(state, fonts['stats'], matrix.width))
            _twinkle(matrix, TWINKLE_STARS_64, self.elapsed, ring_color(state), 3)
        else:
            _centre(matrix, fonts['stats'], 63, WHITE, remaining_line(state, fonts['stats'], matrix.width))
        return True

    def _render_short(self, matrix, state):
        small, large = loaded_fonts['info'], loaded_fonts['bold']
        font, title = fitted_title(state['title'], [small], matrix.width)
        _centre(matrix, font, 6, GOLD, title)
        grown = sweep(self.elapsed)
        compact = get_text_width(large, state['shown']) > 62
        number = counted_shown(state['shown'], grown)
        _centre(matrix, large, 18, WHITE, compact_number(number) if compact else number)
        final = compact_number(state['shown']) if compact else state['shown']
        left, right, top = 3, 60, 21
        bar = ring_color(state)
        filled = round((right - left + 1) * tier_progress(state) * grown)
        for x in range(left, right + 1):
            color = bar if x < left + filled else BAR_TRACK
            for y in range(top, top + 3):
                matrix.SetPixel(x, y, *color)
        if complete(state):
            _centre(matrix, small, 31, bar, earned_line(state, small, 60))
            _twinkle(matrix, stars_beside(final, large), self.elapsed, bar, 2)
            return True
        line = remaining_line(state, small, 60)
        tier = tier_label(state['tier'])
        if get_text_width(small, tier) + get_text_width(small, line) + 4 <= 60:
            _text(matrix, small, 2, 31, tier_color(state['tier']['title']), tier)
            _text(matrix, small, 61 - get_text_width(small, line) + 1, 31, WHITE, line)
        else:
            _centre(matrix, small, 31, WHITE, line)
        return True

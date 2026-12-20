import base64
import logging
import re
import requests
from bs4 import BeautifulSoup

# Chord grammar, validation, and transposition live in
# ``src.utils.chord_parser`` so the main app and the slide-generator
# pipeline share a single grammar (including alterations like
# ``b9``, ``#11``, ``b5``, ``7b9#11b13``).
from src.utils.chord_parser import (
    CHROMATIC_SCALE_SHARPS,
    CHROMATIC_SCALE_FLATS,
    get_semitone_shift as _get_semitone_shift,
    transpose_chord_string,
    transpose_chord_line_string,
)
from src.utils.hymn_search import search_hymn, search_hymn_lyrics
from src.utils.official_lyrics_search import search_city_alight, search_emu_music
from src.utils.song_matching import (
    artist_matches,
    canonical_artist_key,
    is_generic_artist,
    normalize_title,
    query_title,
    title_matches,
)
from src.utils.sovereign_grace_search import search_sovereign_grace
from src.utils.ultimate_guitar_search import search_ultimate_guitar
from src.utils.yaml_converter import infer_original_key_for_target



def format_worship_together_url(song_name, artist):
    """
    Format a song name and artist into a URL slug for the default
    pluggable chord/lyric source.

    Example: 'Morning Light' by 'Traditional' becomes 'morning-light-traditional'.
    If artist is not specified, do not append the artist part.

    Note: The function name is preserved for historical reasons. When a
    second scraper is wired in, the helper can be renamed (and moved
    behind a per-source adapter) alongside the other source-specific
    symbols called out in ADR-001 (Trade-offs). For now it lives here so
    the default scraper can build the URL it fetches.
    """
    def clean_text(text):
        text = text.lower()
        text = re.sub(r'[^a-z0-9\s-]', '', text)
        text = re.sub(r'\s+', '-', text)
        return text.strip('-')

    song_slug = clean_text(query_title(song_name))
    artist_slug = clean_text(artist) if artist else ''
    if artist_slug:
        return f"https://www.worshiptogether.com/songs/{song_slug}-{artist_slug}/"
    return f"https://www.worshiptogether.com/songs/{song_slug}/"



# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

SECTION_HEADERS = ['Intro', 'Verse', 'Pre-Chorus', 'Chorus', 'Interlude', 'Instrumental.', 'Bridge', 'Tag', 'Outro']
NUMBERED_SECTIONS = ['Verse', 'Chorus', 'Bridge']

# ``CHROMATIC_SCALE_SHARPS`` and ``CHROMATIC_SCALE_FLATS`` are imported
# from ``src.utils.chord_parser`` at the top of this module to keep a
# single canonical definition. Inline duplication has been removed.



def is_chord_line(line):
    # Heuristic: line contains only chords, bars, slashes, spaces
    return bool(re.match(r'^[A-G][#b]?m?7?sus?2?4?|[|/\s]+$', line.strip())) or bool(re.match(r'^[|/\sA-G0-9#bm7susdimaug\-]+$', line.strip()))



def is_repeat_instruction(line):
    # Check if line contains repeat instructions
    return bool(re.match(r'^REPEAT\s+(VERSE|CHORUS|BRIDGE)', line.strip(), re.IGNORECASE))



def extract_wt_chordpro_sections(html, target_key=None, original_key=None):
    """
    Extract and group content from ``<div class='chord-pro-line'>``,
    combining segments into aligned chord and lyric lines, grouped into
    sections. If ``target_key`` and ``original_key`` are provided,
    transpose the chords accordingly.

    Returns a list of dicts: ``{name, lines: [chord_line, lyric_line, ...]}``.

    Note: the function name is preserved until additional scrapers land
    (see ADR-001, Trade-offs). New scrapers should ship with their own
    per-source parse helper rather than reusing this one.
    """
    soup = BeautifulSoup(html, 'html.parser')
    lines = []
    
    # Calculate semitones for transposition if needed
    semitones = 0
    use_flats = False
    if target_key and original_key and target_key != original_key:
        semitones = get_semitone_shift(original_key, target_key)
        use_flats = 'b' in target_key
    
    for line_div in soup.find_all('div', class_='chord-pro-line'):
        chord_segments = []
        lyric_segments = []
        for seg in line_div.find_all('div', class_='chord-pro-segment'):
            chord = ''
            lyric = ''
            note = seg.find('div', class_='chord-pro-note')
            lyric_div = seg.find('div', class_='chord-pro-lyric')
            if note:
                chord = note.get_text(strip=True).replace('\xa0', ' ')
                # Transpose chord if needed
                if semitones != 0:
                    logger.debug(f"Transposing chord '{chord}' from {original_key} to {target_key} by {semitones} semitones")
                    chord = transpose_chord(chord, semitones, use_flats)
            if lyric_div:
                lyric = lyric_div.get_text(strip=True)
            # Alignment logic: pad chord or lyric to match the longer one
            max_len = max(len(chord), len(lyric), 1)
            chord_segments.append(chord.ljust(max_len))
            lyric_segments.append(lyric.ljust(max_len))
        # Now align chords above lyrics
        chord_line = ''
        lyric_line = ''
        for idx in range(len(chord_segments)):
            if idx > 0:
                chord_line += ' '
                lyric_line += ' '
            chord_line += chord_segments[idx]
            lyric_line += lyric_segments[idx]
        # Remove lines with 'REPEAT *'
        repeat_pattern = re.compile(r'^\s*REPEAT\s+.*$', re.IGNORECASE)
        if repeat_pattern.match(lyric_line.strip()):
            continue
        lines.append((chord_line.rstrip(), lyric_line.rstrip()))
    
    # Group into sections
    sections = []
    current_lines = []
    current_section_name = None
    section_header_regex = re.compile(r'^(' + '|'.join(SECTION_HEADERS) + r')(\s*\d*)$', re.IGNORECASE)
    
    # Instrumental-like section names (case-insensitive)
    INSTRUMENTAL_SECTIONS = {s.lower().rstrip('.') for s in ['Intro', 'Instrumental', 'Interlude', 'Tag', 'Outro']}
    
    for chord_line, lyric_line in lines:
        # Remove lines with 'REPEAT *' in grouping as well
        repeat_pattern = re.compile(r'^\s*REPEAT\s+.*$', re.IGNORECASE)
        if repeat_pattern.match(lyric_line.strip()):
            continue
            
        # Check if this is a section header (lyric line only)
        match = section_header_regex.match(lyric_line.strip())
        if match:
            # Save previous section if it exists
            if current_section_name or current_lines:
                sections.append({'name': current_section_name or 'Intro', 'lines': current_lines})
            current_section_name = lyric_line.strip()
            current_lines = []
        else:
            # For instrumental-like sections, ensure chord lines are properly transposed
            if current_section_name and current_section_name.lower().rstrip('.') in INSTRUMENTAL_SECTIONS:
                if chord_line.strip():
                    # Transpose the entire chord line if needed
                    if semitones != 0:
                        chord_line = transpose_chord_line(chord_line, semitones, use_flats)
                    current_lines.append(chord_line)
                if lyric_line.strip() and chord_line.strip() != lyric_line.strip():
                    current_lines.append(lyric_line)
            else:
                # Add both chord and lyric lines if they are not empty
                if chord_line.strip():
                    current_lines.append(chord_line)
                if lyric_line.strip() and chord_line.strip() != lyric_line.strip():
                    current_lines.append(lyric_line)
    
    # Save the last section
    if current_section_name or current_lines:
        sections.append({'name': current_section_name or 'Intro', 'lines': current_lines})
    return sections



def get_note_index(note, use_flats=False):
    scale = CHROMATIC_SCALE_FLATS if use_flats else CHROMATIC_SCALE_SHARPS
    try:
        return scale.index(note)
    except ValueError:
        # Try enharmonic
        enharmonic_map = {
            'Db': 'C#', 'Eb': 'D#', 'Gb': 'F#', 'Ab': 'G#', 'Bb': 'A#',
            'C#': 'Db', 'D#': 'Eb', 'F#': 'Gb', 'G#': 'Ab', 'A#': 'Bb',
        }
        alternate = enharmonic_map.get(note)
        if alternate is not None:
            return scale.index(alternate)
        return -1
def get_note_name(index, use_flats=False):
    scale = CHROMATIC_SCALE_FLATS if use_flats else CHROMATIC_SCALE_SHARPS
    return scale[index % 12]

def transpose_chord(chord, semitones, use_flats=False):
    """Transpose a single chord symbol by ``semitones``.

    Backed by :func:`src.utils.chord_parser.transpose_chord_string`, which
    recognises the unified grammar (including alterations like ``b9``,
    ``#11``, ``b5``). The signature is preserved for backwards
    compatibility with existing callers.
    """
    return transpose_chord_string(chord, semitones, use_flats)

def transpose_chord_line(line, semitones, use_flats=False):
    """Transpose every chord token in an aligned/space-padded chord row."""
    return transpose_chord_line_string(line, semitones, use_flats)

def get_semitone_shift(original_key, target_key):
    return _get_semitone_shift(original_key, target_key)
def clean_song_name_for_url(song_name):
    text = song_name.lower()
    # Replace any space or comma between numbers with a dash
    text = re.sub(r'(?<=\d)[\s,]+(?=\d)', '-', text)
    # Remove all characters except alphanumerics, spaces, and dashes
    text = re.sub(r'[^a-z0-9\s-]', '', text)
    # Replace spaces with dashes
    text = re.sub(r'[\s]+', '-', text)
    # Collapse multiple dashes
    text = re.sub(r'-+', '-', text)
    return text.strip('-')

WT_CLUDO_SEARCH_URL = "https://api-us1.cludo.com/api/v3/10000995/10001572/search"
WT_CLUDO_SEARCH_AUTH = "SiteKey " + base64.b64encode(
    b"10000995:10001572:SearchKey"
).decode("ascii")
WT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
)


def _worship_together_search_urls(song_name):
    """Return Worship Together song URLs from the site's Cludo search."""
    try:
        response = requests.post(
            WT_CLUDO_SEARCH_URL,
            json={"query": query_title(song_name), "perPage": 10, "page": 1},
            headers={
                "User-Agent": WT_USER_AGENT,
                "Accept": "application/json",
                "Content-Type": "application/json",
                "Authorization": WT_CLUDO_SEARCH_AUTH,
            },
            timeout=15,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        logger.info("Worship Together search failed for %r: %s", song_name, exc)
        return []
    except Exception as exc:  # noqa: BLE001 - keep source failures as []
        logger.error("Error parsing Worship Together search data: %s", exc)
        return []

    documents = payload.get("TypedDocuments") if isinstance(payload, dict) else []
    if not isinstance(documents, list):
        return []
    matches = []
    seen_urls = set()
    for order, document in enumerate(documents):
        if not isinstance(document, dict):
            continue
        fields = document.get("Fields")
        if not isinstance(fields, dict):
            continue

        def field_value(name):
            field = fields.get(name)
            if isinstance(field, dict):
                return field.get("Value")
            return field

        url = str(field_value("Url") or "").strip()
        title = " ".join(str(field_value("Title") or "").split())
        category = str(field_value("Category") or "").strip()
        if not url or "/songs/" not in url:
            continue
        if category and category.lower() != "songs":
            continue
        if not title_matches(title, song_name):
            continue
        normalized_url = url.split("?")[0].rstrip("/") + "/"
        if normalized_url in seen_urls:
            continue
        seen_urls.add(normalized_url)
        exact_rank = int(normalize_title(title) != normalize_title(song_name))
        matches.append((exact_rank, order, normalized_url))
    matches.sort(key=lambda item: (item[0], item[1]))
    return [url for _rank, _order, url in matches]


def _search_worship_together(song_name, artist='', target_key=None, log_mode='preview'):
    """Search Worship Together and extract chords/lyrics from its HTML."""
    try:
        # Back-compat: the part-3 branch was historically labelled 'pptx'
        # before PPTX export was retired. Map the legacy label to its
        # replacement so any stale caller keeps logging Part 3 output.
        if log_mode == 'pptx':
            log_mode = 'preview'
        logger.info(f"Log mode is: {log_mode}")
        cleaned_song_name = clean_song_name_for_url(query_title(song_name))
        url = format_worship_together_url(cleaned_song_name, artist)
        logger.info(f"Searching for song: {song_name} by {artist} at {url}")
        headers = {
            'User-Agent': WT_USER_AGENT,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Connection': 'keep-alive',
        }

        def parse_page(response, page_url, used_title_only):
            soup = BeautifulSoup(response.text, 'html.parser')
            logger.info(f"Response status: {response.status_code}")
            title_elem = soup.find('h1')
            if not title_elem:
                logger.error("Could not find song title")
                return None
            title = title_elem.text.strip()
            if not title_matches(title, song_name):
                logger.warning(
                    "Worship Together page %s does not match title %s",
                    page_url,
                    song_name,
                )
                return None
            if artist and not is_generic_artist(artist):
                metadata_artists = []
                for meta in soup.find_all('meta', attrs={'property': True}):
                    if meta.get('property') in (
                        'cludo:writer',
                        'cludo:worshipLeader',
                        'cludo:ministry',
                    ):
                        value = (meta.get('content') or '').strip()
                        if value:
                            metadata_artists.append(value)
                if metadata_artists:
                    if not any(
                        artist_matches(artist, name) for name in metadata_artists
                    ):
                        logger.warning(
                            "Worship Together page %s does not match artist %s",
                            page_url,
                            artist,
                        )
                        return None
                elif used_title_only:
                    logger.warning(
                        "Worship Together title-only page %s has no artist metadata",
                        page_url,
                    )
                    return None
            # Extract original key from meta tag
            meta_key = soup.find('meta', attrs={'property': 'cludo:originalKey'})
            original_key = meta_key['content'] if meta_key and meta_key.has_attr('content') else None
            logger.info(f"Original key: {original_key}")
            logger.info(f"Target key: {target_key}")
            # Extract chord-pro-line HTML
            chordpro_html = str(soup)
            # Extract original (untransposed) sections
            original_sections = extract_wt_chordpro_sections(chordpro_html, original_key, original_key)
            # Extract transposed sections (if needed)
            transposed_sections = extract_wt_chordpro_sections(chordpro_html, target_key, original_key) if target_key and original_key and target_key != original_key else original_sections
            
            # Use all transposed sections in order, do not filter out repeated section names
            lyrics_content = '\n\n'.join([
                f"{sec['name']}\n" + '\n'.join(sec['lines']) for sec in transposed_sections
            ])
            original_key, lyrics_content = infer_original_key_for_target(
                lyrics_content, original_key, target_key
            )
            artist_name = artist
            logger.info(f"Found song: {title}")
            
            # Part 3: Display rendered-deck preview info
            if log_mode in ['all', 'preview']:
                logger.info("Preview info:")
                logger.info(f"Title: {title}")
                logger.info(f"Artist: {artist_name}")
                logger.info(f"Original Key: {original_key}")
                logger.info(f"Target Key: {target_key}")
                logger.info(f"Content:\n{lyrics_content}")
            
            return {
                'title': title,
                'search_name': song_name,
                'artist': artist_name,
                'content': lyrics_content,
                'source_url': page_url,
                'original_key': original_key,
                'source_name': 'Worship Together',
            }

        candidate_urls = [(url, False)]
        if artist:
            title_only_url = format_worship_together_url(cleaned_song_name, '')
            if title_only_url != url:
                candidate_urls.append((title_only_url, True))
        tried_urls = set()
        for candidate_url, is_title_only in candidate_urls:
            tried_urls.add(candidate_url)
            try:
                candidate_response = requests.get(candidate_url, headers=headers, timeout=15)
                candidate_response.raise_for_status()
            except requests.RequestException:
                logger.info(
                    "Worship Together page not found at %s; trying next URL",
                    candidate_url,
                )
                continue
            result = parse_page(candidate_response, candidate_url, is_title_only)
            if result:
                return result

        if is_generic_artist(artist):
            for search_url in _worship_together_search_urls(song_name):
                if search_url in tried_urls:
                    continue
                tried_urls.add(search_url)
                try:
                    search_response = requests.get(search_url, headers=headers, timeout=15)
                    search_response.raise_for_status()
                except requests.RequestException:
                    logger.info(
                        "Worship Together search result not available at %s",
                        search_url,
                    )
                    continue
                result = parse_page(search_response, search_url, True)
                if result:
                    return result
        return None
    except requests.RequestException as e:
        logger.error(f"Error searching for song: {str(e)}")
        return None
    except Exception as e:
        logger.error(f"Error parsing song data: {str(e)}")
        return None


def _run_search_source(source, song_name, artist, target_key, log_mode):
    if source == 'hymns':
        return search_hymn(song_name, artist=artist, target_key=target_key)
    if source == 'hymn_charts':
        return search_hymn(
            song_name,
            artist=artist,
            target_key=target_key,
            include_lyrics=False,
        )
    if source == 'hymn_lyrics':
        return search_hymn_lyrics(
            song_name, artist=artist, target_key=target_key
        )
    if source == 'ultimate_guitar':
        return search_ultimate_guitar(song_name, artist=artist, target_key=target_key)
    if source == 'city_alight':
        return search_city_alight(song_name, artist=artist, target_key=target_key)
    if source == 'emu_music':
        return search_emu_music(song_name, artist=artist, target_key=target_key)
    if source == 'sovereign_grace':
        return search_sovereign_grace(
            song_name, artist=artist, target_key=target_key
        )
    if source == 'worship_together':
        return _search_worship_together(
            song_name,
            artist=artist,
            target_key=target_key,
            log_mode=log_mode,
        )
    if source == 'worship_commons':
        from src.utils.worship_commons_search import search_worship_commons

        return search_worship_commons(song_name, artist=artist, target_key=target_key)
    return None


def search_song(song_name, artist='', target_key=None, log_mode='preview'):
    """Search registered public chord/lyric sources for one song.

    Routes niche artists to public chord-chart and official lyric sources,
    traditional-song queries to public-domain traditional-song charts, and
    other searches in the existing Worship Together then WorshipCommons order.
    Returns the first
    matching result in the shared search-result shape, or ``None`` when no
    source finds the song. ``target_key`` transposes chords when the source
    key is known.
    """
    artist_key = canonical_artist_key(artist)
    if artist_key == 'cityalight':
        order = ['ultimate_guitar', 'city_alight', 'worship_together', 'worship_commons']
    elif artist_key == 'sovereign grace music':
        order = [
            'ultimate_guitar',
            'worship_together',
            'worship_commons',
            'sovereign_grace',
        ]
    elif artist_key == 'emu music':
        order = ['ultimate_guitar', 'emu_music', 'worship_together', 'worship_commons']
    elif is_generic_artist(artist):
        order = [
            'hymn_charts',
            'worship_commons',
            'worship_together',
            'ultimate_guitar',
            'hymn_lyrics',
        ]
    else:
        order = ['worship_together', 'worship_commons', 'ultimate_guitar', 'hymns']

    for source in order:
        result = _run_search_source(
            source,
            song_name,
            artist=artist,
            target_key=target_key,
            log_mode=log_mode,
        )
        if result:
            return result
    return None


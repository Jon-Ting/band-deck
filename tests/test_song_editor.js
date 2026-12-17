const assert = require('node:assert/strict');
const test = require('node:test');

const SongEditor = require('../src/static/js/song_editor.js');
const AudienceFont = require('../src/static/js/audience_font.js');

class FakeClassList {
  constructor() {
    this.values = new Set();
  }

  add(...names) {
    names.forEach((name) => this.values.add(name));
  }

  remove(...names) {
    names.forEach((name) => this.values.delete(name));
  }

  contains(name) {
    return this.values.has(name);
  }

  toggle(name, force) {
    if (force === undefined) {
      if (this.values.has(name)) {
        this.values.delete(name);
        return false;
      }
      this.values.add(name);
      return true;
    }
    if (force) {
      this.values.add(name);
      return true;
    }
    this.values.delete(name);
    return false;
  }
}

class FakeElement {
  constructor(tagName, ownerDocument) {
    this.tagName = tagName.toUpperCase();
    this.ownerDocument = ownerDocument;
    this.children = [];
    this.attributes = {};
    this.dataset = {};
    this.style = {};
    this.classList = new FakeClassList();
    this.eventListeners = {};
    this.hidden = false;
    this.disabled = false;
    this.checked = false;
    this.value = '';
    this.textContent = '';
    this.type = '';
    this.name = '';
  }

  appendChild(child) {
    this.children.push(child);
    child.parentNode = this;
    return child;
  }

  replaceChildren(...children) {
    this.children = [];
    children.forEach((child) => this.appendChild(child));
  }

  setAttribute(name, value) {
    this.attributes[name] = String(value);
    if (name.startsWith('data-')) {
      const key = name
        .slice(5)
        .replace(/-([a-z])/g, (_, letter) => letter.toUpperCase());
      this.dataset[key] = String(value);
    }
  }

  getAttribute(name) {
    return this.attributes[name];
  }

  addEventListener(type, callback) {
    this.eventListeners[type] = this.eventListeners[type] || [];
    this.eventListeners[type].push(callback);
  }

  dispatchEvent(event) {
    event.target = event.target || this;
    (this.eventListeners[event.type] || []).forEach((callback) => callback(event));
  }
}

class FakeDocument {
  constructor() {
    this.elementsById = {};
  }

  createElement(tagName) {
    return new FakeElement(tagName, this);
  }

  getElementById(id) {
    return this.elementsById[id] || null;
  }
}

class FakeEvent {
  constructor(type, init = {}) {
    this.type = type;
    this.key = init.key;
    this.detail = init.detail;
    this.ctrlKey = Boolean(init.ctrlKey);
    this.metaKey = Boolean(init.metaKey);
    this.shiftKey = Boolean(init.shiftKey);
    this.defaultPrevented = false;
  }

  preventDefault() {
    this.defaultPrevented = true;
  }
}

function makeTimers() {
  let nextId = 1;
  const callbacks = new Map();
  return {
    callbacks,
    setTimeout(callback, delay) {
      const id = nextId++;
      callbacks.set(id, { callback, delay });
      return id;
    },
    clearTimeout(id) {
      callbacks.delete(id);
    },
    async runOnlyTimer() {
      assert.equal(callbacks.size, 1);
      const [id, scheduled] = callbacks.entries().next().value;
      callbacks.delete(id);
      await scheduled.callback();
      return scheduled;
    },
  };
}

function makeSong() {
  return {
    title: 'Example Song',
    authors: ['Example Writer'],
    target_key: 'D',
    bpm: 72,
    time_signature: '4/4',
    sections: {
      'Verse 1': {
        name: 'Verse 1',
        type: 'verse',
        lines: [{ text: 'Placeholder lyric', chords: [{ chord: 'D', position: 0 }] }],
      },
      Chorus: {
        name: 'Chorus',
        type: 'chorus',
        lines: [{ text: 'Lift the hook', chords: [{ chord: 'G', position: 0 }] }],
      },
    },
    arrangement: ['Verse 1', 'Chorus'],
    practice_notes: { general: ['Watch the transition'] },
  };
}

function makeEditor(options = {}) {
  const fakeDocument = new FakeDocument();
  const container = new FakeElement('div', fakeDocument);
  fakeDocument.elementsById.editor = container;
  const timers = makeTimers();
  const fetchCalls = [];
  const previewLoads = [];
  const editor = new SongEditor('editor', {
    document: fakeDocument,
    Event: FakeEvent,
    timers,
    fetch: async (url, init) => {
      fetchCalls.push({ url, init });
      return {
        ok: true,
        json: async () => ({
          html_content: '<html><body><section>Updated</section></body></html>',
          warnings: ['Check section length'],
          slide_count: 2,
        }),
      };
    },
    preview: {
      loadHtml(html, previewOptions) {
        previewLoads.push({ html, previewOptions });
      },
    },
    debounceMs: 500,
    ...options,
  });
  return { container, editor, fetchCalls, previewLoads, timers };
}

test('renders editable metadata and section fields', () => {
  const { editor } = makeEditor();

  editor.setSongData(makeSong());

  assert.equal(editor.fields.title.value, 'Example Song');
  assert.equal(editor.fields.copyright.value, '');
  assert.equal(editor.fields.license_number.value, '');
  assert.equal(editor.fields.display_key.value, 'D');
  assert.equal(editor.fields.target_key.value, 'D');
  assert.equal(editor.fields.bpm.value, '72');
  assert.equal(editor.fields.show_song_map, undefined);
  assert.equal(editor.fields.show_metadata.name, 'show_metadata');
  assert.equal(editor.fields.arrangement, undefined);
  assert.equal(editor.fields.practice_notes_general, undefined);
  assert.equal(editor.sectionFields['Verse 1'].value.includes('[D]Placeholder lyric'), true);
});

test('changing target key recomputes capo from display key', () => {
  const { editor } = makeEditor();
  const song = makeSong();
  song.original_key = 'D';
  song.display_key = 'A';
  song.target_key = 'A';
  delete song.capo;
  editor.setSongData(song);

  assert.equal(editor.fields.capo.value, '');
  assert.equal(editor.songData.capo, null);

  editor.fields.target_key.value = 'D';
  editor.fields.target_key.dispatchEvent(new FakeEvent('input'));

  assert.equal(editor.songData.target_key, 'D');
  assert.equal(editor.songData.capo, '5');
  assert.equal(editor.fields.capo.value, '5');

  editor.fields.target_key.value = 'A';
  editor.fields.target_key.dispatchEvent(new FakeEvent('input'));

  assert.equal(editor.songData.capo, null);
  assert.equal(editor.fields.capo.value, '');
});


test('editor fills missing capo from display and target keys on load', () => {
  const { editor } = makeEditor();
  const song = makeSong();
  song.original_key = 'D';
  song.display_key = 'D';
  song.target_key = 'E';
  delete song.capo;
  editor.setSongData(song);

  assert.equal(editor.fields.capo.value, '2');
  assert.equal(editor.songData.capo, '2');
});


test('editor leaves capo empty when display and target keys match', () => {
  const { editor } = makeEditor();
  const song = makeSong();
  song.original_key = 'A';
  song.display_key = 'G';
  song.target_key = 'G';
  delete song.capo;
  editor.setSongData(song);

  assert.equal(editor.fields.capo.value, '');
  assert.equal(editor.songData.capo, null);
});


test('display key field loads from song data and edits update song data', () => {
  const { editor, fetchCalls, timers } = makeEditor();
  const song = makeSong();
  song.display_key = 'G';
  editor.setSongData(song);

  assert.equal(editor.fields.display_key.value, 'G');

  editor.fields.display_key.value = 'A';
  editor.fields.display_key.dispatchEvent(new FakeEvent('input'));
  timers.runOnlyTimer();

  assert.equal(editor.songData.display_key, 'A');
  assert.equal(JSON.parse(fetchCalls[0].init.body).song.display_key, 'A');
});


test('changing display key recomputes capo from display to target', () => {
  const { editor } = makeEditor();
  const song = makeSong();
  song.original_key = 'D';
  song.display_key = 'A';
  song.target_key = 'D';
  song.capo = '5';
  editor.setSongData(song);

  editor.fields.display_key.value = 'G';
  editor.fields.display_key.dispatchEvent(new FakeEvent('input'));

  assert.equal(editor.songData.display_key, 'G');
  assert.equal(editor.songData.capo, '7');
  assert.equal(editor.fields.capo.value, '7');
});


test('changing target key is not blocked when original key is unknown', () => {
  const { editor } = makeEditor();
  const song = makeSong();
  song.original_key = 'unknown';
  song.display_key = 'A';
  song.target_key = 'D';
  delete song.capo;
  editor.setSongData(song);

  assert.equal(editor.fields.capo.value, '5');

  editor.fields.target_key.value = 'A';
  editor.fields.target_key.dispatchEvent(new FakeEvent('input'));

  assert.equal(editor.songData.capo, null);
  assert.equal(editor.fields.capo.value, '');
});


test('missing target key displays blank in the editor', () => {
  const { editor } = makeEditor();
  const song = makeSong();
  delete song.target_key;

  editor.setSongData(song);

  assert.equal(editor.fields.display_key.value, 'D');
  assert.equal(editor.fields.target_key.value, '');
  assert.equal(editor.targetKeyHint, undefined);
});

test('input edits update song data and debounce regeneration for 500ms', async () => {
  const { editor, fetchCalls, previewLoads, timers } = makeEditor();
  editor.setSongData(makeSong());

  editor.fields.title.value = 'Edited Song';
  editor.fields.title.dispatchEvent(new FakeEvent('input'));

  assert.equal(editor.songData.title, 'Edited Song');
  assert.equal(timers.callbacks.size, 1);
  assert.equal([...timers.callbacks.values()][0].delay, 500);
  assert.equal(fetchCalls.length, 0);

  await timers.runOnlyTimer();

  assert.equal(fetchCalls.length, 1);
  assert.equal(fetchCalls[0].url, '/api/regenerate');
  const payload = JSON.parse(fetchCalls[0].init.body);
  assert.equal(payload.song.title, 'Edited Song');
  assert.equal(payload.style, 'musician');
  assert.deepEqual(payload.options, {
    show_metadata: true,
    font_size: 28,
    max_lines_per_slide: 6,
  });
  assert.equal(previewLoads[0].html.includes('<section>Updated</section>'), true);
  assert.deepEqual(editor.warnings, ['Check section length']);
});

test('blur and Ctrl+Enter flush pending regeneration immediately', async () => {
  const { editor, fetchCalls, timers } = makeEditor();
  editor.setSongData(makeSong());

  editor.fields.title.value = 'Edited Song';
  editor.fields.title.dispatchEvent(new FakeEvent('input'));
  editor.fields.title.dispatchEvent(new FakeEvent('blur'));
  await Promise.resolve();
  await Promise.resolve();

  assert.equal(timers.callbacks.size, 0);
  assert.equal(fetchCalls.length, 1);
  assert.equal(JSON.parse(fetchCalls[0].init.body).song.title, 'Edited Song');

  const sectionTextarea = editor.sectionFields['Verse 1'];
  sectionTextarea.value = '[D]Placeholder lyric';
  sectionTextarea.dispatchEvent(new FakeEvent('input'));
  const keyEvent = new FakeEvent('keydown', { key: 'Enter', ctrlKey: true });
  sectionTextarea.dispatchEvent(keyEvent);

  assert.equal(keyEvent.defaultPrevented, true);
  assert.equal(timers.callbacks.size, 0);
  assert.equal(fetchCalls.length, 2);
  assert.deepEqual(
    JSON.parse(fetchCalls[1].init.body).song.sections['Verse 1'].lines,
    [{ chordpro: '[D]Placeholder lyric' }],
  );
});

test('max lines per slide inserts blank rows and clamps to 2-10', () => {
  const { editor } = makeEditor();
  const song = makeSong();
  song.sections['Verse 1'].lines = Array.from({ length: 7 }, (_, index) => ({
    chordpro: `Line ${index + 1}`,
  }));
  editor.setSongData(song);

  const textarea = editor.sectionFields['Verse 1'];
  assert.equal(editor.fields.max_lines_per_slide.value, '6');
  assert.equal(textarea.rows, 5);
  assert.equal(textarea.value, 'Line 1\nLine 2\nLine 3\nLine 4\nLine 5\nLine 6\nLine 7');

  editor.fields.max_lines_per_slide.value = '3';
  editor.fields.max_lines_per_slide.dispatchEvent(new FakeEvent('input'));
  assert.equal(editor.options.max_lines_per_slide, 3);
  assert.equal(textarea.value, 'Line 1\nLine 2\nLine 3\n\nLine 4\nLine 5\nLine 6\n\nLine 7');
  assert.equal(
    editor.songData.sections['Verse 1'].lines.filter((line) => line.chordpro === '').length,
    2,
  );

  editor.fields.max_lines_per_slide.value = '4';
  editor.fields.max_lines_per_slide.dispatchEvent(new FakeEvent('input'));
  assert.equal(editor.options.max_lines_per_slide, 4);
  assert.equal(textarea.value, 'Line 1\nLine 2\nLine 3\nLine 4\n\nLine 5\nLine 6\nLine 7');
  assert.equal(textarea.rows, 5);

  editor.fields.max_lines_per_slide.value = '1';
  editor.fields.max_lines_per_slide.dispatchEvent(new FakeEvent('input'));
  assert.equal(editor.options.max_lines_per_slide, 2);
  assert.equal(editor.fields.max_lines_per_slide.value, '2');
  assert.equal(textarea.rows, 5);

  editor.fields.max_lines_per_slide.value = '11';
  editor.fields.max_lines_per_slide.dispatchEvent(new FakeEvent('input'));
  assert.equal(editor.options.max_lines_per_slide, 10);
  assert.equal(editor.fields.max_lines_per_slide.value, '10');
  assert.equal(textarea.value, 'Line 1\nLine 2\nLine 3\nLine 4\nLine 5\nLine 6\nLine 7');

  editor.fields.max_lines_per_slide.value = '';
  editor.fields.max_lines_per_slide.dispatchEvent(new FakeEvent('input'));
  assert.equal(editor.options.max_lines_per_slide, 10);
  assert.equal(editor.fields.max_lines_per_slide.value, '');
  editor.fields.max_lines_per_slide.value = '3';
  editor.fields.max_lines_per_slide.dispatchEvent(new FakeEvent('input'));
  assert.equal(editor.options.max_lines_per_slide, 3);
  assert.equal(editor.fields.max_lines_per_slide.value, '3');
});

test('max lines keeps auto blanks stable after editing and re-render', () => {
  const { editor } = makeEditor();
  const song = makeSong();
  song.sections['Verse 1'].lines = Array.from({ length: 10 }, (_, index) => ({
    chordpro: `Line ${index + 1}`,
  }));
  editor.setSongData(song);

  const textarea = editor.sectionFields['Verse 1'];
  editor.fields.max_lines_per_slide.value = '4';
  editor.fields.max_lines_per_slide.dispatchEvent(new FakeEvent('input'));
  textarea.value = textarea.value.replace('Line 1', 'Line 1 edited');
  textarea.dispatchEvent(new FakeEvent('input'));

  editor.fields.max_lines_per_slide.value = '3';
  editor.fields.max_lines_per_slide.dispatchEvent(new FakeEvent('input'));
  assert.equal(
    textarea.value,
    'Line 1 edited\nLine 2\nLine 3\n\nLine 4\nLine 5\nLine 6\n\nLine 7\nLine 8\nLine 9\n\nLine 10',
  );

  editor.setSongData(editor.songData);
  editor.fields.max_lines_per_slide.value = '6';
  editor.fields.max_lines_per_slide.dispatchEvent(new FakeEvent('input'));
  assert.equal(
    editor.sectionFields['Verse 1'].value,
    'Line 1 edited\nLine 2\nLine 3\nLine 4\nLine 5\nLine 6\n\nLine 7\nLine 8\nLine 9\nLine 10',
  );
});

test('copyright and license fields load, edit and clear song data', async () => {
  const { editor, fetchCalls, timers } = makeEditor();
  const song = makeSong();
  song.copyright = '© 2024 Writer';
  song.license_number = '1234567';
  editor.setSongData(song);

  assert.equal(editor.fields.copyright.value, '© 2024 Writer');
  assert.equal(editor.fields.license_number.value, '1234567');

  editor.fields.copyright.value = '© 2025 Publisher';
  editor.fields.copyright.dispatchEvent(new FakeEvent('input'));
  editor.fields.license_number.value = '7654321';
  editor.fields.license_number.dispatchEvent(new FakeEvent('input'));

  assert.equal(editor.songData.copyright, '© 2025 Publisher');
  assert.equal(editor.songData.license_number, '7654321');
  assert.equal(timers.callbacks.size, 1);

  await timers.runOnlyTimer();
  const payload = JSON.parse(fetchCalls[0].init.body);
  assert.equal(payload.song.copyright, '© 2025 Publisher');
  assert.equal(payload.song.license_number, '7654321');

  editor.fields.copyright.value = '   ';
  editor.fields.copyright.dispatchEvent(new FakeEvent('input'));
  editor.fields.license_number.value = '';
  editor.fields.license_number.dispatchEvent(new FakeEvent('input'));
  assert.equal(editor.songData.copyright, null);
  assert.equal(editor.songData.license_number, null);
});

test('license field shows legacy ccli_number when license_number is missing', () => {
  const { editor } = makeEditor();
  const song = makeSong();
  song.ccli_number = '22025';
  editor.setSongData(song);

  assert.equal(editor.fields.license_number.value, '22025');
});

test('Enter adds new lines in lyrics instead of flushing', () => {
  const { editor, fetchCalls } = makeEditor();
  editor.setSongData(makeSong());

  const sectionTextarea = editor.sectionFields['Verse 1'];
  sectionTextarea.value = '[D]Placeholder lyric';
  sectionTextarea.dispatchEvent(new FakeEvent('input'));
  const sectionEnter = new FakeEvent('keydown', { key: 'Enter' });
  sectionTextarea.dispatchEvent(sectionEnter);

  assert.equal(sectionEnter.defaultPrevented, false);
  assert.equal(fetchCalls.length, 0);
});

test('renders section name inputs, delete buttons, and add section button', () => {
  const { editor } = makeEditor();
  editor.setSongData(makeSong());

  assert.equal(editor.sectionNameInputs['Verse 1'].value, 'Verse 1');
  assert.equal(editor.sectionNameInputs.Chorus.value, 'Chorus');
  assert.equal(editor.sectionDeleteButtons['Verse 1'].disabled, false);
  assert.equal(editor.sectionDeleteButtons.Chorus.disabled, false);
  assert.equal(editor.addSectionButton.textContent, 'Add new section');
  assert.equal(editor.addSectionButton.disabled, false);
});

test('renaming a section updates sections, arrangement, repeats, notes, and preview payload', async () => {
  const { editor, fetchCalls, timers } = makeEditor();
  const song = makeSong();
  song.arrangement = ['Verse 1', 'Chorus', 'Verse 1'];
  song.section_repeats = { 'Verse 1': 2 };
  song.practice_notes = {
    general: ['Keep'],
    'Verse 1': ['First'],
    'Verse 1 (slide 2)': ['Split'],
    'Verse 1 (repeat 2)': ['Second time'],
    'Verse 1 (repeat 2, slide 2)': ['Both'],
    intro: ['Legacy'],
    Chorus: ['Hook'],
  };
  editor.setSongData(song);

  const input = editor.sectionNameInputs['Verse 1'];
  input.value = '  Verse A  ';
  input.dispatchEvent(new FakeEvent('change'));

  assert.deepEqual(Object.keys(editor.songData.sections), ['Verse A', 'Chorus']);
  assert.equal(editor.songData.sections['Verse A'].name, 'Verse A');
  assert.deepEqual(editor.songData.arrangement, ['Verse A', 'Chorus', 'Verse A']);
  assert.deepEqual(editor.songData.section_repeats, { 'Verse A': 2 });
  assert.deepEqual(Object.keys(editor.songData.practice_notes), [
    'general',
    'Verse A',
    'Verse A (slide 2)',
    'Verse A (repeat 2)',
    'Verse A (repeat 2, slide 2)',
    'intro',
    'Chorus',
  ]);
  assert.deepEqual(editor.songData.practice_notes['Verse A'], ['First']);
  assert.deepEqual(editor.songData.practice_notes['Verse A (slide 2)'], ['Split']);
  assert.equal(input.value, 'Verse A');
  assert.equal(editor.sectionFields['Verse 1'], undefined);
  assert.equal(
    editor.sectionFields['Verse A'].getAttribute('data-field'),
    'section:Verse A',
  );
  assert.equal(editor.sectionNameInputs['Verse A'], input);
  assert.equal(timers.callbacks.size, 1);

  const textarea = editor.sectionFields['Verse A'];
  textarea.value = '[D]New lyric';
  textarea.dispatchEvent(new FakeEvent('input'));
  assert.equal(editor.songData.sections['Verse A'].lines[0].chordpro, '[D]New lyric');

  await timers.runOnlyTimer();
  assert.equal(fetchCalls.length, 1);
  const payload = JSON.parse(fetchCalls[0].init.body);
  assert.equal(payload.song.sections['Verse A'].name, 'Verse A');
  assert.deepEqual(payload.song.arrangement, ['Verse A', 'Chorus', 'Verse A']);
});

test('renaming a section infers a new section type from the new name', () => {
  const { editor } = makeEditor();
  editor.setSongData(makeSong());

  const input = editor.sectionNameInputs['Verse 1'];
  input.value = 'Chorus 2';
  input.dispatchEvent(new FakeEvent('change'));

  assert.equal(editor.songData.sections['Chorus 2'].type, 'chorus');
});

test('empty or duplicate section names are rejected without changing song data', () => {
  const { editor, timers } = makeEditor();
  editor.setSongData(makeSong());

  const input = editor.sectionNameInputs['Verse 1'];
  input.value = 'Chorus';
  input.dispatchEvent(new FakeEvent('input'));
  assert.equal(editor.sectionStates['Verse 1'].error.hidden, false);
  assert.match(editor.sectionStates['Verse 1'].error.textContent, /already exists/);
  assert.equal(input.getAttribute('aria-invalid'), 'true');
  assert.equal(
    input.getAttribute('aria-describedby'),
    editor.sectionStates['Verse 1'].error.getAttribute('id'),
  );

  input.dispatchEvent(new FakeEvent('change'));
  assert.deepEqual(Object.keys(editor.songData.sections), ['Verse 1', 'Chorus']);
  assert.equal(timers.callbacks.size, 0);
  assert.equal(input.value, 'Verse 1');
  assert.equal(editor.sectionStates['Verse 1'].error.hidden, false);
  assert.match(editor.sectionStates['Verse 1'].error.textContent, /already exists/);

  input.value = '   ';
  input.dispatchEvent(new FakeEvent('change'));
  assert.deepEqual(Object.keys(editor.songData.sections), ['Verse 1', 'Chorus']);
  assert.equal(input.value, 'Verse 1');
  assert.match(editor.sectionStates['Verse 1'].error.textContent, /cannot be empty/);

  input.value = 'Verse A';
  input.dispatchEvent(new FakeEvent('input'));
  assert.equal(editor.sectionStates['Verse 1'].error.hidden, true);
  assert.equal(input.getAttribute('aria-invalid'), undefined);
  assert.deepEqual(Object.keys(editor.songData.sections), ['Verse 1', 'Chorus']);
});

test('Add section creates a unique section, appends it to the arrangement, and renders it', () => {
  const { editor, timers } = makeEditor();
  editor.setSongData(makeSong());

  editor.addSectionButton.dispatchEvent(new FakeEvent('click'));

  assert.deepEqual(Object.keys(editor.songData.sections), [
    'Verse 1',
    'Chorus',
    'New Section',
  ]);
  assert.equal(editor.songData.sections['New Section'].name, 'New Section');
  assert.equal(editor.songData.sections['New Section'].type, 'verse');
  assert.deepEqual(editor.songData.sections['New Section'].lines, []);
  assert.deepEqual(editor.songData.arrangement, ['Verse 1', 'Chorus', 'New Section']);
  assert.equal(editor.sectionNameInputs['New Section'].value, 'New Section');
  assert.equal(editor.sectionFields['New Section'].value, '');
  assert.equal(editor.sectionDeleteButtons['New Section'].disabled, false);
  assert.equal(timers.callbacks.size, 1);

  editor.addSectionButton.dispatchEvent(new FakeEvent('click'));
  assert.equal(editor.songData.sections['New Section 2'].name, 'New Section 2');
});

test('Delete section removes the section and its references, and keeps the last section', () => {
  const { editor, timers } = makeEditor();
  const song = makeSong();
  song.arrangement = ['Verse 1', 'Chorus', 'Verse 1'];
  song.section_repeats = { 'Verse 1': 2, Chorus: 3 };
  song.practice_notes = {
    general: ['Keep'],
    'Verse 1': ['Drop me'],
    'Verse 1 (slide 2)': ['Drop split'],
    'Verse 1 (repeat 2)': ['Drop repeat'],
    Chorus: ['Keep chorus'],
    intro: ['Legacy'],
  };
  editor.setSongData(song);

  editor.sectionDeleteButtons['Verse 1'].dispatchEvent(new FakeEvent('click'));

  assert.deepEqual(Object.keys(editor.songData.sections), ['Chorus']);
  assert.deepEqual(editor.songData.arrangement, ['Chorus']);
  assert.deepEqual(editor.songData.section_repeats, { Chorus: 3 });
  assert.deepEqual(editor.songData.practice_notes, {
    general: ['Keep'],
    Chorus: ['Keep chorus'],
    intro: ['Legacy'],
  });
  assert.equal(editor.sectionFields['Verse 1'], undefined);
  assert.equal(editor.sectionNameInputs['Verse 1'], undefined);
  assert.equal(editor.sectionDeleteButtons.Chorus.disabled, true);
  assert.equal(timers.callbacks.size, 1);

  editor._onDeleteSection('Chorus');
  assert.deepEqual(Object.keys(editor.songData.sections), ['Chorus']);
  assert.equal(editor.sectionStates.Chorus.error.hidden, false);
  assert.match(editor.sectionStates.Chorus.error.textContent, /at least one section/);
});

test('Delete section asks for confirmation and keeps the section when cancelled', () => {
  const { editor, timers } = makeEditor();
  editor.setSongData(makeSong());
  const originalWindow = global.window;
  const answers = [false, true];
  const questions = [];
  global.window = {
    confirm(message) {
      questions.push(message);
      return answers.shift();
    },
  };
  try {
    editor.sectionDeleteButtons.Chorus.dispatchEvent(new FakeEvent('click'));
    assert.deepEqual(Object.keys(editor.songData.sections), ['Verse 1', 'Chorus']);
    assert.equal(timers.callbacks.size, 0);
    assert.match(questions[0], /Delete section "Chorus"/);

    editor.sectionDeleteButtons.Chorus.dispatchEvent(new FakeEvent('click'));
    assert.deepEqual(Object.keys(editor.songData.sections), ['Verse 1']);
    assert.equal(timers.callbacks.size, 1);
  } finally {
    if (originalWindow === undefined) {
      delete global.window;
    } else {
      global.window = originalWindow;
    }
  }
});

test('a real section named like a derived note key keeps its practice notes', () => {
  const { editor } = makeEditor();
  const song = {
    title: 'Example Song',
    authors: ['Example Writer'],
    target_key: 'C',
    sections: {
      Verse: { name: 'Verse', type: 'verse', lines: [] },
      'Verse (slide 2)': { name: 'Verse (slide 2)', type: 'verse', lines: [] },
      Chorus: { name: 'Chorus', type: 'chorus', lines: [] },
    },
    arrangement: ['Verse', 'Verse (slide 2)', 'Chorus'],
    practice_notes: {
      Verse: ['Main note'],
      'Verse (repeat 2)': ['Derived note'],
      'Verse (slide 2)': ['Real section note'],
    },
  };
  editor.setSongData(song);

  const input = editor.sectionNameInputs.Verse;
  input.value = 'Verse A';
  input.dispatchEvent(new FakeEvent('change'));

  assert.deepEqual(Object.keys(editor.songData.sections), [
    'Verse A',
    'Verse (slide 2)',
    'Chorus',
  ]);
  assert.deepEqual(editor.songData.practice_notes, {
    'Verse A': ['Main note'],
    'Verse A (repeat 2)': ['Derived note'],
    'Verse (slide 2)': ['Real section note'],
  });

  editor._onDeleteSection('Verse A');
  assert.deepEqual(Object.keys(editor.songData.sections), [
    'Verse (slide 2)',
    'Chorus',
  ]);
  assert.deepEqual(editor.songData.practice_notes, {
    'Verse (slide 2)': ['Real section note'],
  });
});

test('editor textarea shows scripture markers with chords and keeps them on edit', () => {
  const { editor, timers } = makeEditor();
  const song = makeSong();
  song.sections['Verse 1'].lines = [{
    text: 'For God so loved',
    chords: [{ chord: 'D', position: 0 }, { chord: 'G', position: 11 }],
    scriptures: [{ start: 4, end: 7 }],
  }];

  editor.setSongData(song);

  const textarea = editor.sectionFields['Verse 1'];
  assert.equal(textarea.value, '[D]For {{God}} so [G]loved');
  assert.equal(
    editor._lineToChordPro({
      text: 'For God so loved',
      chords: [{ chord: 'G', position: 11 }],
      scriptures: [{ start: 0, end: 3 }, { start: 4, end: 7 }],
    }),
    '{{For}} {{God}} so [G]loved',
  );
  assert.equal(
    editor._lineToChordPro({
      text: 'For God',
      chords: [{ chord: 'G', position: 7 }],
      scriptures: [{ start: 4, end: 7 }],
    }),
    'For {{God}}[G]',
  );
  assert.equal(
    editor._lineToChordPro({
      text: 'For God so loved',
      chords: [{ chord: 'G', position: 0 }],
      scriptures: [{ start: 0, end: 3 }, { start: 2, end: 7 }, { start: 4, end: 7 }],
    }),
    '[G]{{For God}} so loved',
  );
  assert.equal(
    editor._lineToChordPro({
      text: '\u{1f3b5} God so loved',
      chords: [{ chord: 'G', position: 2 }],
      scriptures: [{ start: 2, end: 5 }],
    }),
    '\u{1f3b5} [G]{{God}} so loved',
  );

  textarea.value = textarea.value.replace('God', 'Christ');
  textarea.dispatchEvent(new FakeEvent('input'));

  assert.deepEqual(editor.songData.sections['Verse 1'].lines, [
    { chordpro: '[D]For {{Christ}} so [G]loved' },
  ]);
  assert.equal(timers.callbacks.size, 1);
});

test('audience style starts at 60px for short lyrics and font size edits apply', async () => {
  const { editor, fetchCalls, timers } = makeEditor();
  editor.setSongData(makeSong());

  editor.fields.style.value = 'audience';
  editor.fields.style.dispatchEvent(new FakeEvent('change'));
  assert.equal(editor.style, 'audience');
  assert.equal(editor.options.font_size, 60);
  assert.equal(editor.fields.font_size.value, '60');
  await timers.runOnlyTimer();
  assert.equal(fetchCalls.length, 1);
  let payload = JSON.parse(fetchCalls[0].init.body);
  assert.equal(payload.style, 'audience');
  assert.equal(payload.options.font_size, 60);

  editor.fields.font_size.value = '44';
  editor.fields.font_size.dispatchEvent(new FakeEvent('input'));
  assert.equal(editor.options.font_size, 44);
  await timers.runOnlyTimer();
  assert.equal(fetchCalls.length, 2);
  payload = JSON.parse(fetchCalls[1].init.body);
  assert.equal(payload.style, 'audience');
  assert.equal(payload.options.font_size, 44);

  editor.fields.style.value = 'musician';
  editor.fields.style.dispatchEvent(new FakeEvent('change'));
  assert.equal(editor.style, 'musician');
  assert.equal(editor.options.font_size, 28);
  assert.equal(editor.fields.font_size.value, '28');
});

test('loading an audience deck guesses 60px for short lyrics and keeps an existing custom size', () => {
  const { editor } = makeEditor();
  const audienceSong = makeSong();
  audienceSong.style = 'audience';
  editor.setSongData(audienceSong);
  assert.equal(editor.style, 'audience');
  assert.equal(editor.options.font_size, 60);
  assert.equal(editor.fields.font_size.value, '60');

  editor.setDisplayOptions({ font_size: 44 });
  assert.equal(editor.options.font_size, 44);
  assert.equal(editor.fields.font_size.value, '44');
  editor.setSongData(audienceSong);
  assert.equal(editor.options.font_size, 44);
});

test('audience style guesses font size from the longest lyric line', async () => {
  const { editor, fetchCalls, timers } = makeEditor();
  const song = makeSong();
  song.sections['Verse 1'].lines = [
    {
      text: 'This is a much longer lyric line that should fit on one line',
      chords: [],
    },
  ];
  editor.setSongData(song);

  editor.fields.style.value = 'audience';
  editor.fields.style.dispatchEvent(new FakeEvent('change'));
  assert.equal(editor.style, 'audience');
  assert.ok(editor.options.font_size >= 16 && editor.options.font_size < 60);
  assert.equal(
    editor.fields.font_size.value,
    String(editor.options.font_size),
  );
  await timers.runOnlyTimer();
  assert.equal(fetchCalls.length, 1);
  const payload = JSON.parse(fetchCalls[0].init.body);
  assert.equal(payload.options.font_size, editor.options.font_size);
});

test('audience font guess uses glyph widths, aspect ratio, and chordpro text', () => {
  const normal = {
    sections: {
      'Verse 1': {
        lines: [
          {
            text: 'This is a much longer lyric line that should fit on one line',
            chords: [],
          },
        ],
      },
    },
  };
  const wide = {
    sections: { 'Verse 1': { lines: [{ text: 'W'.repeat(30), chords: [] }] } },
  };
  const chordpro = {
    sections: {
      'Verse 1': {
        lines: [{ chordpro: '[G]' + 'x'.repeat(60), chords: [] }],
      },
    },
  };
  const plain = {
    sections: {
      'Verse 1': { lines: [{ text: 'x'.repeat(60), chords: [] }] },
    },
  };

  const normalSize = AudienceFont.guessFontSize(normal);
  const wideSize = AudienceFont.guessFontSize(wide);
  assert.equal(normalSize, 46);
  assert.equal(wideSize, 40);
  assert.equal(AudienceFont.guessFontSize(normal, '4:3'), 34);
  assert.equal(
    AudienceFont.guessFontSize(chordpro),
    AudienceFont.guessFontSize(plain),
  );

  const withUnused = {
    sections: {
      ...normal.sections,
      Unused: { lines: [{ text: 'W'.repeat(80), chords: [] }] },
    },
    arrangement: ['Verse 1'],
  };
  assert.equal(AudienceFont.guessFontSize(withUnused), normalSize);

  const mixed = {
    sections: {
      'Verse 1': {
        lines: [{ text: '', chordpro: '[G]' + 'x'.repeat(60), chords: [] }],
      },
    },
  };
  assert.equal(
    AudienceFont.guessFontSize(mixed),
    AudienceFont.guessFontSize(plain),
  );
});

test('audience editor keeps explicit preview font size on first load', () => {
  const { editor } = makeEditor({
    style: 'audience',
    previewOptions: { font_size: 22 },
  });
  const song = makeSong();
  song.style = 'audience';
  editor.setSongData(song);
  assert.equal(editor.options.font_size, 22);
  assert.equal(editor.fields.font_size.value, '22');
  assert.equal(editor.isFontSizeGuessed(), false);
});

test('audience editor keeps explicit preview font size when first song switches style', () => {
  const { editor } = makeEditor({
    previewOptions: { font_size: 22 },
  });
  const song = makeSong();
  song.style = 'audience';
  editor.setSongData(song);
  assert.equal(editor.options.font_size, 22);
  assert.equal(editor.isFontSizeGuessed(), false);
});

test('manual font size edit clears guess state even with the same value', () => {
  const { editor } = makeEditor();
  const song = makeSong();
  song.style = 'audience';
  song.sections['Verse 1'].lines = [
    {
      text: 'This is a much longer lyric line that should fit on one line',
      chords: [],
    },
  ];
  editor.setSongData(song);
  assert.equal(editor.isFontSizeGuessed(), true);
  editor.fields.font_size.value = String(editor.options.font_size);
  editor.fields.font_size.dispatchEvent(new FakeEvent('input'));
  assert.equal(editor.isFontSizeGuessed(), false);
});

test('audience editor guesses with the configured aspect ratio', () => {
  const { editor } = makeEditor({
    previewOptions: { aspect_ratio: '4:3' },
  });
  const song = makeSong();
  song.style = 'audience';
  song.sections['Verse 1'].lines = [
    {
      text: 'This is a much longer lyric line that should fit on one line',
      chords: [],
    },
  ];
  editor.setSongData(song);
  assert.equal(editor.options.font_size, 34);
});

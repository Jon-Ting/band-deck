const assert = require('node:assert/strict');
const test = require('node:test');

const ArrangementEditor = require('../src/static/js/arrangement_editor.js');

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
    this.draggable = false;
    this.placeholder = '';
    this.min = '';
    this.max = '';
    this.rows = 0;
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

  querySelectorAll(selector) {
    // Simplified for our usage: collect elements with a matching attribute.
    // Supports `[attr]` (presence), `[attr="value"]` (exact), and `[attr=foo]`.
    const attrMatch = selector.match(/\[([a-zA-Z0-9_-]+)(?:=["']?([^"'\]]+)["']?)?\]/);
    const matches = [];
    const visit = (node) => {
      if (!node) return;
      if (attrMatch && node.attributes) {
        const attrName = attrMatch[1];
        if (!(attrName in node.attributes)) {
          // fall through to children
        } else if (attrMatch[2] === undefined) {
          matches.push(node);
        } else if (node.attributes[attrName] === attrMatch[2]) {
          matches.push(node);
        }
      }
      if (node.children) {
        node.children.forEach(visit);
      }
    };
    visit(this);
    return matches;
  }

  querySelector(selector) {
    const matches = this.querySelectorAll(selector);
    return matches.length ? matches[0] : null;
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
    this.dataTransfer = init.dataTransfer || null;
    this.currentTarget = init.currentTarget || null;
    this.target = init.target || null;
    this.clientY = init.clientY;
    this.ctrlKey = Boolean(init.ctrlKey);
    this.metaKey = Boolean(init.metaKey);
    this.shiftKey = Boolean(init.shiftKey);
    this.defaultPrevented = false;
  }

  preventDefault() {
    this.defaultPrevented = true;
  }
}

class FakeDataTransfer {
  constructor(initial = {}) {
    this.data = new Map();
    Object.entries(initial).forEach(([k, v]) => this.data.set(k, v));
    this.effectAllowed = 'all';
    this.dropEffect = 'none';
  }

  setData(format, value) {
    this.data.set(format, value);
  }

  getData(format) {
    return this.data.get(format) || '';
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
    sections: {
      'Verse 1': { name: 'Verse 1', type: 'verse', lines: [] },
      'Verse 2': { name: 'Verse 2', type: 'verse', lines: [] },
      Chorus: { name: 'Chorus', type: 'chorus', lines: [] },
      Bridge: { name: 'Bridge', type: 'bridge', lines: [] },
    },
    arrangement: ['Verse 1', 'Chorus', 'Verse 2', 'Bridge'],
    practice_notes: {
      general: ['Wait 4 beats before starting'],
    },
  };
}

function makeEditor(options = {}) {
  const fakeDocument = new FakeDocument();
  const container = new FakeElement('div', fakeDocument);
  fakeDocument.elementsById.editor = container;
  const timers = makeTimers();
  const fetchCalls = [];
  const previewLoads = [];
  const editor = new ArrangementEditor('editor', {
    document: fakeDocument,
    Event: FakeEvent,
    timers,
    fetch: async (url, init) => {
      fetchCalls.push({ url, init });
      return {
        ok: true,
        json: async () => ({
          html_content: '<html><body><section>Regenerated</section></body></html>',
          warnings: [],
          slide_count: 3,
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
  return { container, editor, fetchCalls, previewLoads, timers, fakeDocument };
}

function findRow(container, sectionName) {
  return container.querySelector(
    `[data-section="${sectionName}"]`,
  );
}

test('renders arrangement rows, then practice notes below the add section box', () => {
  const { container, editor } = makeEditor();

  editor.setSongData(makeSong());

  const rows = container.querySelectorAll('[data-section]').map((r) => r.attributes['data-section']);
  assert.deepEqual(rows, ['Verse 1', 'Chorus', 'Verse 2', 'Bridge']);

  // The adder reflects the song's section catalogue.
  const options = editor.adderSelect.children.map((c) => c.value);
  assert.deepEqual(options, ['', 'Bridge', 'Chorus', 'Verse 1', 'Verse 2']);

  // Section Notes and the arrangement text field are gone.
  assert.equal(container.querySelectorAll('[data-note-kind]').length, 0);
  assert.equal(container.querySelectorAll('[data-field]').length, 0);

  // Practice Notes sits below the Add section box.
  const adderIndex = editor.root.children.indexOf(editor.adder);
  const notesIndex = editor.root.children.indexOf(editor.practiceNotesSection);
  assert.equal(notesIndex > adderIndex, true);

  assert.equal(editor.noteBoxes.length, 1);
  assert.equal(editor.noteBoxes[0].key, 'general');
  assert.equal(editor.noteBoxes[0].textarea.value, 'Wait 4 beats before starting');
});

test('rows use compact duplicate and remove buttons and have no repeat controls', () => {
  const { editor, container } = makeEditor();
  editor.setSongData(makeSong());

  const chorusRow = findRow(container, 'Chorus');
  assert.equal(chorusRow.children.some((c) => c.tagName === 'LABEL'), false);
  assert.equal(chorusRow.children.some((c) => c.textContent === 'Repeats'), false);

  const duplicateBtn = chorusRow.children.find(
    (c) => c.className === 'arrangement-editor__duplicate',
  );
  const removeBtn = chorusRow.children.find(
    (c) => c.className === 'arrangement-editor__remove',
  );
  assert.equal(duplicateBtn.textContent, '+');
  assert.equal(removeBtn.textContent, '-');
  assert.equal(
    duplicateBtn.attributes['aria-label'],
    'Duplicate Chorus after this row',
  );
  assert.equal(
    removeBtn.attributes['aria-label'],
    'Remove Chorus from arrangement',
  );
});

test('dragover shows an insertion line before or after the hovered row', () => {
  const { editor } = makeEditor();
  editor.setSongData(makeSong());

  editor._dragIndex = 0;
  editor._dragKey = 'Verse 1';
  const bridgeRow = editor.itemNodes[3];
  bridgeRow.getBoundingClientRect = () => ({ top: 100, height: 40 });

  bridgeRow.dispatchEvent(new FakeEvent('dragover', { clientY: 105 }));
  assert.equal(bridgeRow.classList.contains('is-drop-before'), true);
  assert.equal(bridgeRow.classList.contains('is-drop-after'), false);

  bridgeRow.dispatchEvent(new FakeEvent('dragover', { clientY: 135 }));
  assert.equal(bridgeRow.classList.contains('is-drop-before'), false);
  assert.equal(bridgeRow.classList.contains('is-drop-after'), true);

  const marked = editor.itemNodes.filter((row) => (
    row.classList.contains('is-drop-before')
    || row.classList.contains('is-drop-after')
  ));
  assert.equal(marked.length, 1);
});

test('drop after a row moves the dragged row below it', () => {
  const { editor } = makeEditor();
  editor.setSongData(makeSong());

  editor._dragIndex = 0;
  editor._dragKey = 'Verse 1';
  const bridgeRow = editor.itemNodes[3];
  bridgeRow.getBoundingClientRect = () => ({ top: 100, height: 40 });
  bridgeRow.dispatchEvent(new FakeEvent('drop', { clientY: 135 }));

  assert.deepEqual(
    editor.songData.arrangement,
    ['Chorus', 'Verse 2', 'Bridge', 'Verse 1'],
  );
});

test('drop with a current dragKey reorders the arrangement', () => {
  const { editor, container } = makeEditor();
  editor.setSongData(makeSong());

  const verse1Row = findRow(container, 'Verse 1');
  const bridgeRow = findRow(container, 'Bridge');
  editor._dragKey = 'Verse 1';

  const dropEvent = new FakeEvent('drop', { currentTarget: bridgeRow });
  bridgeRow.dispatchEvent(dropEvent);

  assert.deepEqual(editor.songData.arrangement, ['Chorus', 'Verse 2', 'Verse 1', 'Bridge']);

  const sectionsAfter = container.querySelectorAll('[data-section]').map(
    (r) => r.attributes['data-section'],
  );
  assert.deepEqual(sectionsAfter, ['Chorus', 'Verse 2', 'Verse 1', 'Bridge']);
});

test('drop on the same row is a no-op', () => {
  const { editor, container } = makeEditor();
  editor.setSongData(makeSong());

  const verse1Row = findRow(container, 'Verse 1');
  editor._dragKey = 'Verse 1';

  const dropEvent = new FakeEvent('drop', { currentTarget: verse1Row });
  verse1Row.dispatchEvent(dropEvent);

  assert.deepEqual(editor.songData.arrangement, ['Verse 1', 'Chorus', 'Verse 2', 'Bridge']);
});

test('add and remove buttons mirror songData.arrangement updates', () => {
  const { editor, container } = makeEditor();
  editor.setSongData(makeSong());

  // Remove "Chorus"
  const chorusRow = findRow(container, 'Chorus');
  const removeBtn = chorusRow.children.find(
    (c) => c.className === 'arrangement-editor__remove',
  );
  removeBtn.dispatchEvent(new FakeEvent('click'));
  assert.deepEqual(editor.songData.arrangement, ['Verse 1', 'Verse 2', 'Bridge']);

  // Add "Verse 2" again via the adder.
  editor.adderSelect.value = 'Verse 2';
  editor.adderButton.dispatchEvent(new FakeEvent('click'));
  assert.deepEqual(editor.songData.arrangement, ['Verse 1', 'Verse 2', 'Bridge', 'Verse 2']);
});

test('plus button duplicates the clicked row right after it', () => {
  const { editor, container, timers } = makeEditor();
  editor.setSongData(makeSong());

  const chorusRow = findRow(container, 'Chorus');
  const duplicateBtn = chorusRow.children.find(
    (c) => c.className === 'arrangement-editor__duplicate',
  );
  duplicateBtn.dispatchEvent(new FakeEvent('click'));

  assert.deepEqual(
    editor.songData.arrangement,
    ['Verse 1', 'Chorus', 'Chorus', 'Verse 2', 'Bridge'],
  );
  const rowsAfter = editor.itemNodes.map(
    (row) => row.attributes['data-section'],
  );
  assert.deepEqual(
    rowsAfter,
    ['Verse 1', 'Chorus', 'Chorus', 'Verse 2', 'Bridge'],
  );
  assert.equal(timers.callbacks.size, 1);
});

test('minus button removes only the clicked row when a section repeats', () => {
  const { editor } = makeEditor();
  const song = makeSong();
  song.arrangement = ['Verse 1', 'Chorus', 'Chorus', 'Bridge'];
  editor.setSongData(song);

  const secondChorus = editor.itemNodes[2];
  assert.equal(secondChorus.attributes['data-section'], 'Chorus');
  const removeBtn = secondChorus.children.find(
    (c) => c.className === 'arrangement-editor__remove',
  );
  removeBtn.dispatchEvent(new FakeEvent('click'));

  assert.deepEqual(
    editor.songData.arrangement,
    ['Verse 1', 'Chorus', 'Bridge'],
  );
  assert.deepEqual(
    editor.itemNodes.map((row) => row.attributes['data-section']),
    ['Verse 1', 'Chorus', 'Bridge'],
  );
});

test('removing a row clears its section_repeats entry', () => {
  const { editor, container } = makeEditor();
  const song = makeSong();
  song.section_repeats = { Chorus: 2 };
  editor.setSongData(song);

  const chorusRow = findRow(container, 'Chorus');
  const removeBtn = chorusRow.children.find(
    (c) => c.className === 'arrangement-editor__remove',
  );
  removeBtn.dispatchEvent(new FakeEvent('click'));

  assert.equal(editor.songData.section_repeats.Chorus, undefined);
});

test('practice note boxes target slides and split slide parts', async () => {
  const { editor, fetchCalls, timers } = makeEditor();
  const song = makeSong();
  song.practice_notes = { general: ['Opening note'], intro: ['Keep intro cue'] };
  song.sections['Verse 1'].lines = [
    { chordpro: '[D]Line one' },
    { chordpro: '' },
    { chordpro: '[G]Line two' },
  ];
  editor.setSongData(song);

  assert.deepEqual(
    editor.slideTargets.map((target) => target.key),
    ['general', 'Verse 1', 'Verse 1 (slide 2)', 'Chorus', 'Verse 2', 'Bridge'],
  );
  assert.equal(editor.noteBoxes.length, 1);
  assert.equal(editor.noteBoxes[0].select.value, 'general');

  editor.addNoteButton.dispatchEvent(new FakeEvent('click'));
  assert.equal(editor.noteBoxes.length, 2);
  const verseOneBox = editor.noteBoxes[1];
  assert.equal(verseOneBox.key, 'Verse 1');
  verseOneBox.textarea.value = 'Watch the drums';
  verseOneBox.textarea.dispatchEvent(new FakeEvent('input'));
  assert.deepEqual(editor.songData.practice_notes['Verse 1'], ['Watch the drums']);
  assert.deepEqual(editor.songData.practice_notes.intro, ['Keep intro cue']);

  editor.addNoteButton.dispatchEvent(new FakeEvent('click'));
  assert.equal(editor.noteBoxes.length, 3);
  const verseTwoBox = editor.noteBoxes[2];
  assert.equal(verseTwoBox.key, 'Verse 1 (slide 2)');
  verseTwoBox.textarea.value = 'Quiet on part two';
  verseTwoBox.textarea.dispatchEvent(new FakeEvent('input'));
  assert.deepEqual(
    editor.songData.practice_notes['Verse 1 (slide 2)'],
    ['Quiet on part two'],
  );

  await timers.runOnlyTimer();
  const payload = JSON.parse(fetchCalls[0].init.body);
  assert.deepEqual(payload.song.practice_notes['Verse 1 (slide 2)'], [
    'Quiet on part two',
  ]);
  assert.equal(editor.addNoteButton.disabled, false);
});

test('section blank line creates a new note target and updates labels', () => {
  const { editor } = makeEditor();
  const song = makeSong();
  editor.setSongData(song);

  assert.deepEqual(
    editor.slideTargets.map((target) => target.key),
    ['general', 'Verse 1', 'Chorus', 'Verse 2', 'Bridge'],
  );

  song.sections['Verse 1'].lines = [
    { chordpro: '[D]Placeholder lyric' },
    { chordpro: '' },
    { chordpro: '[G]Second slide' },
  ];
  editor.setSongData(song);

  assert.deepEqual(
    editor.slideTargets.map((target) => target.key),
    ['general', 'Verse 1', 'Verse 1 (slide 2)', 'Chorus', 'Verse 2', 'Bridge'],
  );
  const labels = editor.slideTargets.map((target) => target.label);
  assert.equal(labels.includes('Verse 1 (slide 1 of 2)'), true);
  assert.equal(labels.includes('Verse 1 (slide 2 of 2)'), true);
});

test('repeated sections get separate note targets and legacy labels', () => {
  const { editor, fetchCalls, timers } = makeEditor();
  const song = makeSong();
  song.arrangement = ['Verse 1', 'Chorus', 'Verse 1'];
  song.practice_notes = { 'Verse 1': ['Both repeats'] };
  editor.setSongData(song);

  assert.deepEqual(
    editor.slideTargets.map((target) => target.key),
    ['general', 'Verse 1 (repeat 1)', 'Chorus', 'Verse 1 (repeat 2)'],
  );
  assert.equal(editor.noteBoxes.length, 1);
  assert.equal(editor.noteBoxes[0].key, 'Verse 1');
  const legacyOption = editor.noteBoxes[0].select.children.find(
    (option) => option.value === 'Verse 1',
  );
  assert.equal(legacyOption.textContent, 'Verse 1 (all 2 repeats)');

  editor.addNoteButton.dispatchEvent(new FakeEvent('click'));
  const repeatBox = editor.noteBoxes[1];
  repeatBox.select.value = 'Verse 1 (repeat 2)';
  repeatBox.select.dispatchEvent(new FakeEvent('change'));
  repeatBox.textarea.value = 'Second time only';
  repeatBox.textarea.dispatchEvent(new FakeEvent('input'));
  assert.deepEqual(editor.songData.practice_notes['Verse 1 (repeat 2)'], [
    'Second time only',
  ]);

  return timers.runOnlyTimer().then(() => {
    const payload = JSON.parse(fetchCalls[0].init.body);
    assert.deepEqual(payload.song.practice_notes['Verse 1 (repeat 2)'], [
      'Second time only',
    ]);
  });
});

test('section repeats expand split slide targets with repeat labels', () => {
  const { editor } = makeEditor();
  const song = makeSong();
  song.arrangement = ['Verse 1', 'Chorus'];
  song.section_repeats = { Chorus: 2 };
  song.sections.Chorus.lines = [
    { chordpro: '[G]Chorus line' },
    { chordpro: '' },
    { chordpro: '[C]Chorus tag' },
  ];
  editor.setSongData(song);

  assert.deepEqual(
    editor.slideTargets.map((target) => target.key),
    [
      'general',
      'Verse 1',
      'Chorus (repeat 1)',
      'Chorus (repeat 1, slide 2)',
      'Chorus (repeat 2)',
      'Chorus (repeat 2, slide 2)',
    ],
  );
  const labels = editor.slideTargets.map((target) => target.label);
  assert.equal(
    labels.includes('Chorus (repeat 2 of 2, slide 2 of 2)'),
    true,
  );
});

test('renamed sections from the song editor update rows, adder options, and note targets', () => {
  const { editor, container } = makeEditor();
  const song = makeSong();
  song.sections['Verse A'] = { ...song.sections['Verse 1'], name: 'Verse A' };
  delete song.sections['Verse 1'];
  song.arrangement = ['Verse A', 'Chorus', 'Verse 2', 'Bridge'];
  song.practice_notes = { 'Verse A': ['Watch the turn'] };
  editor.setSongData(song);

  const rows = container
    .querySelectorAll('[data-section]')
    .map((row) => row.attributes['data-section']);
  assert.deepEqual(rows, ['Verse A', 'Chorus', 'Verse 2', 'Bridge']);
  assert.deepEqual(
    editor.adderSelect.children.map((child) => child.value),
    ['', 'Bridge', 'Chorus', 'Verse 2', 'Verse A'],
  );
  assert.equal(editor.noteBoxes[0].key, 'Verse A');
  assert.equal(editor.noteBoxes[0].textarea.value, 'Watch the turn');
});

test('changing note target moves the note and removing clears it', () => {
  const { editor } = makeEditor();
  const song = makeSong();
  song.practice_notes = { general: ['Title note'], Chorus: ['Hold the chord'] };
  editor.setSongData(song);

  const titleBox = editor.noteBoxes[0];
  titleBox.select.value = 'Verse 1';
  titleBox.select.dispatchEvent(new FakeEvent('change'));
  assert.equal(editor.songData.practice_notes.general, undefined);
  assert.deepEqual(editor.songData.practice_notes['Verse 1'], ['Title note']);
  assert.deepEqual(editor.songData.practice_notes.Chorus, ['Hold the chord']);

  titleBox.removeButton.dispatchEvent(new FakeEvent('click'));
  assert.equal(editor.noteBoxes.length, 1);
  assert.equal(editor.songData.practice_notes['Verse 1'], undefined);
  assert.deepEqual(editor.songData.practice_notes.Chorus, ['Hold the chord']);
});

test('style changes reset the default font size for the new style', () => {
  const { editor } = makeEditor();
  editor.setSongData(makeSong());
  assert.equal(editor.style, 'musician');
  assert.equal(editor.options.font_size, 28);

  const audienceSong = makeSong();
  audienceSong.style = 'audience';
  editor.setSongData(audienceSong);
  assert.equal(editor.style, 'audience');
  assert.equal(editor.options.font_size, 60);

  editor.setDisplayOptions({ font_size: 44 });
  editor.setSongData(audienceSong);
  assert.equal(editor.options.font_size, 44);
});

test('style changes guess font size from the longest lyric line', () => {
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
  assert.equal(editor.style, 'audience');
  assert.equal(editor.options.font_size, 46);
});

test('audience arrangement keeps explicit preview font size on first load', () => {
  const { editor } = makeEditor({
    style: 'audience',
    previewOptions: { font_size: 22 },
  });
  const song = makeSong();
  song.style = 'audience';
  editor.setSongData(song);
  assert.equal(editor.options.font_size, 22);
});

test('audience arrangement keeps explicit preview font size when first song switches style', () => {
  const { editor } = makeEditor({
    previewOptions: { font_size: 22 },
  });
  const song = makeSong();
  song.style = 'audience';
  editor.setSongData(song);
  assert.equal(editor.options.font_size, 22);
});

test('audience arrangement guesses with the configured aspect ratio', () => {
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

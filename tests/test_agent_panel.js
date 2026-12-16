const assert = require('node:assert/strict');
const test = require('node:test');

const AgentPanel = require('../src/static/js/agent_panel.js');

class FakeElement {
  constructor(tagName) {
    this.tagName = tagName.toUpperCase();
    this.children = [];
    this.hidden = false;
    this.textContent = '';
  }

  appendChild(child) {
    this.children.push(child);
    return child;
  }

  replaceChildren(...children) {
    this.children = [];
    children.forEach((child) => this.appendChild(child));
  }
}

class FakeDocument {
  createElement(tagName) {
    return new FakeElement(tagName);
  }
}

test('renders the G4 rights review panel with full song facts', () => {
  const document = new FakeDocument();
  const container = new FakeElement('section');
  const list = new FakeElement('ul');
  list.ownerDocument = document;

  const artefacts = {
    rights_review: {
      songs: [
        {
          title: 'Amazing Grace',
          authors: ['John Newton', 'Public Domain'],
          license_status: 'missing',
          license_number: '',
          copyright_status: 'public-domain',
          copyright: 'Public domain',
          sources: [
            { url: 'https://example.test/grace', confidence: 'high' },
            { url: '', confidence: '' },
          ],
        },
      ],
    },
  };

  const count = AgentPanel.renderRightsPanel(container, list, artefacts, document);

  assert.equal(count, 5);
  assert.equal(container.hidden, false);
  assert.deepEqual(
    list.children.map((item) => item.textContent),
    [
      'Amazing Grace — Authors: John Newton, Public Domain',
      'Licence: missing (number: not recorded)',
      'Copyright: public-domain (Public domain)',
      'Source: https://example.test/grace (confidence: high)',
      'Source: No source URL recorded (confidence: unknown)',
    ],
  );
});

test('uses unknown defaults in the G4 rights panel when facts are missing', () => {
  const document = new FakeDocument();
  const container = new FakeElement('section');
  const list = new FakeElement('ul');
  list.ownerDocument = document;

  AgentPanel.renderRightsPanel(
    container,
    list,
    { rights_review: { songs: [{ title: 'Untitled Song' }] } },
    document,
  );

  assert.equal(container.hidden, false);
  assert.deepEqual(
    list.children.map((item) => item.textContent),
    [
      'Untitled Song — Authors: unknown',
      'Licence: unknown (number: not recorded)',
      'Copyright: unknown (not recorded)',
    ],
  );
});

test('hides the G4 rights panel when there is no rights review', () => {
  const document = new FakeDocument();
  const container = new FakeElement('section');
  const list = new FakeElement('ul');
  list.ownerDocument = document;
  list.appendChild(new FakeElement('li'));

  AgentPanel.renderRightsPanel(container, list, {}, document);

  assert.equal(container.hidden, true);
  assert.equal(list.children.length, 0);
});

test('an open-deck rights goal still uses G4 and sends the open deck', () => {
  const song = {
    title: 'Amazing Grace',
    target_key: 'G',
    sections: { Verse: { name: 'Verse', lines: [] } },
  };
  const body = AgentPanel.buildRunRequest('Check sources and rights for this deck', {
    song,
    style: { style_name: 'Folk' },
  });

  assert.equal(body.goal, 'G4');
  assert.equal(body.request.text, 'Check sources and rights for this deck');
  assert.deepEqual(body.request.song, song);
  assert.deepEqual(body.request.style, { style_name: 'Folk' });
});

test('a rights goal without an open deck sends only the text', () => {
  const body = AgentPanel.buildRunRequest('Check sources and rights for Amazing Grace', {});

  assert.equal(body.goal, 'G4');
  assert.deepEqual(body.request, { text: 'Check sources and rights for Amazing Grace' });
});

test('other goals keep their existing routing', () => {
  const song = { title: 'Example Song' };
  const style = { style_name: 'Folk' };

  const fix = AgentPanel.buildRunRequest('Fix the overflow', { song, style });
  assert.equal(fix.goal, 'G2');
  assert.deepEqual(fix.request, { song, style, text: 'Fix the overflow' });

  const setlist = AgentPanel.buildRunRequest('Build a set for Sunday', { song, style });
  assert.equal(setlist.goal, 'G3');
  assert.deepEqual(setlist.request, { text: 'Build a set for Sunday' });

  const make = AgentPanel.buildRunRequest('Make a new deck', { song, style });
  assert.equal(make.goal, 'G1');
  assert.deepEqual(make.request, { text: 'Make a new deck' });
});

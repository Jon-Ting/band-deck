// Band-Deck Arrangement editor
//
// Provides a UI for editing the song arrangement order (with HTML5 drag-and-drop
// reorder), adding/removing sections, and practice notes targeted at slides.
// Edits debounce a single POST to /api/regenerate so the live preview updates
// as changes settle.

(function(root, factory) {
    if (typeof module === 'object' && module.exports) {
        module.exports = factory();
    } else {
        root.ArrangementEditor = factory();
    }
}(typeof window !== 'undefined' ? window : globalThis, function() {
    'use strict';

    const TITLE_SLIDE_KEY = 'general';
    const TITLE_SLIDE_LABEL = 'Title slide';
    const STRUCTURAL_NOTE_KEYS = new Set(['intro', 'interlude', 'outro']);
    const DEFAULT_STYLE = 'musician';
    const VALID_STYLES = ['musician', 'audience'];
    const DEFAULT_FONT_SIZE = 28;
    const AudienceFont = (typeof window !== 'undefined' && window.AudienceFont)
        || (typeof globalThis !== 'undefined' && globalThis.AudienceFont)
        || (typeof require === 'function' ? require('./audience_font.js') : null);

    function styleDefaultFontSize(style, songData, aspectRatio) {
        if (AudienceFont && typeof AudienceFont.defaultFontSizeForStyle === 'function') {
            return AudienceFont.defaultFontSizeForStyle(style, songData, aspectRatio);
        }
        return style === 'audience' ? 60 : DEFAULT_FONT_SIZE;
    }

    class ArrangementEditor {
        constructor(containerOrId, options = {}) {
            this.document = options.document || document;
            this.Event = options.Event || this.document.defaultView?.Event || Event;
            this.container = this._resolveContainer(containerOrId);
            this.fetch = options.fetch || fetch.bind(globalThis);
            this.debounceMs = Number.isInteger(options.debounceMs) ? options.debounceMs : 500;
            this.timers = options.timers || {
                setTimeout: setTimeout.bind(globalThis),
                clearTimeout: clearTimeout.bind(globalThis),
            };
            this.endpoint = options.endpoint || '/api/regenerate';
            const requestedStyle = String(options.style || '').trim().toLowerCase();
            this.style = VALID_STYLES.includes(requestedStyle)
                ? requestedStyle
                : DEFAULT_STYLE;
            const previewOptions = options.previewOptions || {};
            this._hasExplicitFontSize = Object.prototype.hasOwnProperty.call(
                previewOptions,
                'font_size'
            );
            this.options = {
                show_metadata: true,
                font_size: styleDefaultFontSize(this.style, null),
                max_lines_per_slide: 6,
                ...previewOptions,
            };
            this.preview = options.preview || null;
            // See song_editor.js: the host page can own the warnings surface.
            this.showWarnings = options.showWarnings !== false;
            this.onWarnings = typeof options.onWarnings === 'function'
                ? options.onWarnings
                : null;
            this.onChange = typeof options.onChange === 'function'
                ? options.onChange
                : null;

            this.songData = null;
            this.debounceTimer = null;
            this.regenerating = false;
            this.pendingRegeneration = false;
            this.warnings = [];
            this.itemNodes = []; // visible arrangement rows keyed by `index`
            this.noteBoxes = [];
            this.slideTargets = [];
            this.preservedPracticeNotes = {};
            this.isDisabled = false;

            this._build();
        }

        setSongData(songData) {
            const previousStyle = this.style;
            const hadSongData = Boolean(this.songData);
            this.songData = this._clone(songData || {});
            if (this.songData.style) {
                const nextStyle = String(this.songData.style).trim().toLowerCase();
                this.style = VALID_STYLES.includes(nextStyle)
                    ? nextStyle
                    : DEFAULT_STYLE;
            }
            const preserveInitialExplicit = !hadSongData && this._hasExplicitFontSize;
            if (
                !preserveInitialExplicit
                && (
                    this.style !== previousStyle
                    || (!hadSongData && this.style === 'audience')
                )
            ) {
                this.options.font_size = styleDefaultFontSize(
                    this.style,
                    this.songData,
                    this.options.aspect_ratio
                );
            }
            this._normaliseArrangement();
            this._renderNoteFields();
            this._renderList();
            this._setStatus('');
        }

        setDisplayOptions(displayOptions) {
            if (!displayOptions || typeof displayOptions !== 'object') {
                return;
            }
            this.options = { ...this.options, ...displayOptions };
        }

        async flushRegeneration() {
            this._clearDebounce();
            return this.regeneratePreview();
        }

        async regeneratePreview() {
            if (!this.songData) {
                return null;
            }
            if (this.regenerating) {
                // Coalesce edits made while a request is in flight.
                this.pendingRegeneration = true;
                return null;
            }

            this.regenerating = true;
            this.pendingRegeneration = false;
            this._setStatus('Updating preview…');

            try {
                const response = await this.fetch(this.endpoint, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        song: this.songData,
                        style: this.style,
                        options: this.options,
                    }),
                });
                const result = await response.json();

                if (!response.ok) {
                    throw new Error(result.error || 'Failed to regenerate preview');
                }

                this.warnings = Array.isArray(result.warnings) ? result.warnings : [];
                this._renderWarnings();
                if (this.onWarnings) {
                    this.onWarnings(this.songData, this.style, this.warnings);
                }

                if (result.html_content && this.preview) {
                    const loadHtml = this.preview.loadHtml || this.preview.loadPreview;
                    if (loadHtml) {
                        loadHtml.call(this.preview, result.html_content, {
                            slideCount: result.slide_count,
                            warnings: this.showWarnings ? this.warnings : [],
                        });
                    }
                }

                this._setStatus('Preview updated');
                return result;
            } catch (error) {
                this._setStatus(error.message || 'Failed to update preview', true);
                if (this.onWarnings) {
                    this.onWarnings(this.songData, this.style, this.warnings);
                }
                throw error;
            } finally {
                this.regenerating = false;
                if (this.pendingRegeneration) {
                    this.pendingRegeneration = false;
                    this.regeneratePreview().catch(() => {});
                }
            }
        }

        _build() {
            this.root = this._element('div', 'arrangement-editor');

            const heading = this._element('h3', 'arrangement-editor__title');
            heading.textContent = 'Arrangement order';
            this.root.appendChild(heading);

            const help = this._element('p', 'arrangement-editor__help');
            help.textContent =
                'Drag rows to the line that shows where they will go, or use the arrow buttons to change the order. Use + on a row to duplicate it right after itself, or the Add section box below to append a section. Use - to remove a single row. Rename, add, or delete sections in Edit song details. Add practice notes below and they show as cues on the slides.';
            this.root.appendChild(help);

            this.list = this._element('ol', 'arrangement-editor__list');
            this.list.setAttribute('aria-label', 'Song arrangement, draggable rows');
            this.root.appendChild(this.list);

            this.emptyState = this._element('div', 'arrangement-editor__empty');
            this.emptyState.textContent =
                'No arrangement yet. Add a section below or copy one from the song structure.';
            this.emptyState.hidden = true;
            this.root.appendChild(this.emptyState);

            // Available insertions come from the song's section catalogue.
            this.adder = this._element('div', 'arrangement-editor__adder');
            const adderLabel = this._element('span', 'arrangement-editor__label');
            adderLabel.textContent = 'Add section:';
            this.adder.appendChild(adderLabel);
            this.adderSelect = this.document.createElement('select');
            this.adderSelect.setAttribute('aria-label', 'Add a section to the arrangement');
            this.adder.appendChild(this.adderSelect);
            this.adderButton = this._element('button', 'arrangement-editor__add');
            this.adderButton.type = 'button';
            this.adderButton.textContent = 'Add';
            this.adder.appendChild(this.adderButton);
            this.adderButton.addEventListener('click', () => this._onAdd());
            this.root.appendChild(this.adder);

            // Practice notes, below the Add section box.
            this.practiceNotesSection = this._element('div', 'arrangement-editor__section');
            this.practiceNotesSection.appendChild(this._sectionTitle('Practice Notes'));
            const notesHint = this._element('p', 'arrangement-editor__section-hint');
            notesHint.textContent =
                'Add a note and choose the slide it belongs to. Notes show under that slide.';
            this.practiceNotesSection.appendChild(notesHint);
            this.notesContainer = this._element('div', 'song-editor__practice-notes');
            this.practiceNotesSection.appendChild(this.notesContainer);
            this.addNoteButton = this._element(
                'button', 'secondary song-editor__add-note'
            );
            this.addNoteButton.type = 'button';
            this.addNoteButton.textContent = 'Add note';
            this.addNoteButton.addEventListener('click', () => this._onAddNote());
            this.noteActions = this._element('div', 'song-editor__note-actions');
            this.noteActions.appendChild(this.addNoteButton);
            this.practiceNotesSection.appendChild(this.noteActions);
            this.root.appendChild(this.practiceNotesSection);

            this.status = this._element('div', 'arrangement-editor__status');
            this.status.setAttribute('aria-live', 'polite');
            this.warningList = this._element('div', 'arrangement-editor__warnings');
            this.warningList.hidden = true;
            this.root.appendChild(this.status);
            this.root.appendChild(this.warningList);

            this.container.replaceChildren(this.root);
        }

        _renderList() {
            const arrangement = Array.isArray(this.songData?.arrangement)
                ? this.songData.arrangement
                : [];
            this.itemNodes = [];

            this.list.replaceChildren();
            this.emptyState.hidden = arrangement.length > 0;

            arrangement.forEach((sectionName, index) => {
                const row = this._buildRow(sectionName, index);
                this.list.appendChild(row);
                this.itemNodes.push(row);
            });

            // Disable controls that cannot move past the ends of the list.
            this.itemNodes.forEach((row, index) => {
                const controls = row.querySelectorAll('.arrangement-editor__move button');
                if (controls[0]) { controls[0].disabled = index === 0; }
                if (controls[1]) { controls[1].disabled = index === arrangement.length - 1; }
            });

            this._renderAdderOptions();
            this._refreshNoteTargets();
        }

        _sectionNames() {
            return this.songData?.sections
                ? Object.keys(this.songData.sections).sort()
                : [];
        }

        _renderAdderOptions() {
            const catalogue = this._sectionNames();
            this.adderSelect.replaceChildren();

            if (!catalogue.length) {
                const option = this.document.createElement('option');
                option.value = '';
                option.textContent = 'No sections available';
                this.adderSelect.appendChild(option);
                this.adderSelect.disabled = true;
                this.adderButton.disabled = true;
                return;
            }

            this.adderSelect.disabled = false;
            this.adderButton.disabled = false;

            const placeholder = this.document.createElement('option');
            placeholder.value = '';
            placeholder.textContent = 'Select a section…';
            placeholder.disabled = true;
            placeholder.selected = true;
            this.adderSelect.appendChild(placeholder);

            catalogue.forEach((name) => {
                const option = this.document.createElement('option');
                option.value = name;
                option.textContent = name;
                this.adderSelect.appendChild(option);
            });
        }

        _buildRow(sectionName, index) {
            const row = this._element('li', 'arrangement-editor__row');
            row.setAttribute('data-section', sectionName);
            row.draggable = true;
            row.setAttribute('aria-label', `Arrangement row for ${sectionName}`);

            // Drag handle (visual affordance; the whole row is draggable).
            const handle = this._element('span', 'arrangement-editor__handle');
            handle.textContent = '⋮⋮';
            handle.setAttribute('aria-hidden', 'true');
            handle.title = 'Drag to reorder';
            row.appendChild(handle);

            // Section name (non-editable display).
            const name = this._element('span', 'arrangement-editor__name');
            name.textContent = sectionName;
            row.appendChild(name);

            // Duplicate and remove controls for this row.
            const duplicateBtn = this._element(
                'button', 'arrangement-editor__duplicate'
            );
            duplicateBtn.type = 'button';
            duplicateBtn.textContent = '+';
            duplicateBtn.title = `Duplicate ${sectionName}`;
            duplicateBtn.setAttribute(
                'aria-label', `Duplicate ${sectionName} after this row`
            );
            duplicateBtn.addEventListener('click', () => this._onDuplicate(index));
            row.appendChild(duplicateBtn);

            const removeBtn = this._element(
                'button', 'arrangement-editor__remove'
            );
            removeBtn.type = 'button';
            removeBtn.textContent = '-';
            removeBtn.title = `Remove ${sectionName} from arrangement`;
            removeBtn.setAttribute('aria-label', `Remove ${sectionName} from arrangement`);
            removeBtn.addEventListener('click', () => this._onRemove(index));
            row.appendChild(removeBtn);

            // Keyboard/touch friendly reorder controls.
            const moveWrap = this._element('div', 'arrangement-editor__move');
            const upBtn = this.document.createElement('button');
            upBtn.type = 'button';
            upBtn.textContent = '↑';
            upBtn.title = 'Move up';
            upBtn.setAttribute('aria-label', `Move ${sectionName} up`);
            upBtn.addEventListener('click', () => this._onMove(sectionName, -1));
            const downBtn = this.document.createElement('button');
            downBtn.type = 'button';
            downBtn.textContent = '↓';
            downBtn.title = 'Move down';
            downBtn.setAttribute('aria-label', `Move ${sectionName} down`);
            downBtn.addEventListener('click', () => this._onMove(sectionName, 1));
            moveWrap.appendChild(upBtn);
            moveWrap.appendChild(downBtn);
            row.appendChild(moveWrap);

            // Wire DnD handlers on the row.
            row.addEventListener('dragstart', (e) => {
                this._onDragStart(e, sectionName, index, row);
            });
            row.addEventListener('dragover', (e) => this._onDragOver(e, index));
            row.addEventListener('dragleave', (e) => this._onDragLeave(e, row));
            row.addEventListener('drop', (e) => this._onDrop(e, index));
            row.addEventListener('dragend', () => {
                row.classList.remove('dragging');
                this._onDragEnd();
            });

            return row;
        }

        _onDuplicate(index) {
            const arrangement = this._safeArrangement();
            if (index < 0 || index >= arrangement.length) {
                return;
            }
            arrangement.splice(index + 1, 0, arrangement[index]);
            this.songData.arrangement = arrangement;
            this._scheduleRegeneration();
            this._renderList();
        }

        _onDragStart(event, sectionName, index, row) {
            this._dragKey = sectionName;
            this._dragIndex = index;
            if (row) {
                row.classList.add('dragging');
            }
            this.list.classList.add('is-dragging');
            if (event.dataTransfer) {
                event.dataTransfer.effectAllowed = 'move';
                try { event.dataTransfer.setData('text/plain', sectionName); } catch (_) { /* some browsers throw */ }
            }
        }

        _onDragOver(event, targetIndex) {
            event.preventDefault();
            if (event.dataTransfer) {
                event.dataTransfer.dropEffect = 'move';
            }
            const position = this._dropPosition(event, targetIndex);
            this._clearDropIndicator();
            if (this._dragIndex === targetIndex) {
                return;
            }
            const row = this.itemNodes[targetIndex];
            if (row) {
                row.classList.add(
                    position === 'before' ? 'is-drop-before' : 'is-drop-after'
                );
            }
            this._dropPositionValue = position;
        }

        _dropPosition(event, targetIndex) {
            const row = this.itemNodes[targetIndex];
            if (row && typeof row.getBoundingClientRect === 'function'
                && typeof event.clientY === 'number') {
                const rect = row.getBoundingClientRect();
                if (rect && rect.height > 0) {
                    return event.clientY < rect.top + rect.height / 2
                        ? 'before'
                        : 'after';
                }
            }
            return this._dropPositionValue || 'before';
        }

        _clearDropIndicator() {
            this.itemNodes.forEach((row) => {
                row.classList.remove('is-drop-before', 'is-drop-after');
            });
        }

        _onDragLeave(event, row) {
            if (event?.relatedTarget && typeof row?.contains === 'function'
                && row.contains(event.relatedTarget)) {
                return;
            }
            this._clearDropIndicator();
        }

        _onDragEnd() {
            this.list.classList.remove('is-dragging');
            this.itemNodes.forEach((row) => {
                row.classList.remove('is-drop-before', 'is-drop-after', 'dragging');
            });
            this._dragKey = null;
            this._dragIndex = null;
            this._dropPositionValue = null;
        }

        _onDrop(event, targetIndex) {
            event.preventDefault();
            const draggedKey = this._dragKey
                || (event.dataTransfer ? event.dataTransfer.getData('text/plain') : null);
            const arrangement = this._safeArrangement();
            const fromIndex = Number.isInteger(this._dragIndex)
                ? this._dragIndex
                : arrangement.indexOf(draggedKey);
            if (fromIndex < 0 || fromIndex >= arrangement.length
                || targetIndex < 0 || targetIndex >= arrangement.length
                || fromIndex === targetIndex) {
                this._onDragEnd();
                return;
            }

            const position = this._dropPosition(event, targetIndex);
            const [moved] = arrangement.splice(fromIndex, 1);
            let insertIndex = targetIndex + (position === 'after' ? 1 : 0);
            if (fromIndex < insertIndex) {
                insertIndex -= 1;
            }
            arrangement.splice(insertIndex, 0, moved);
            this.songData.arrangement = arrangement;
            this._onDragEnd();
            this._scheduleRegeneration();
            this._renderList();
        }

        _onAdd() {
            // Arrangements are ordered lists and are allowed to repeat sections
            // (e.g., "Verse 1, Chorus, Verse 1, Chorus"); always append.
            const name = this.adderSelect.value;
            if (!name) return;
            const arrangement = this._safeArrangement();
            arrangement.push(name);
            this.songData.arrangement = arrangement;
            this.adderSelect.value = '';
            this._scheduleRegeneration();
            this._renderList();
        }

        _onRemove(index) {
            const arrangement = this._safeArrangement();
            if (index < 0 || index >= arrangement.length) {
                return;
            }
            const [removed] = arrangement.splice(index, 1);
            this.songData.arrangement = arrangement;
            if (!arrangement.includes(removed)) {
                this._clearRepeatFor(removed);
            }
            this._scheduleRegeneration();
            this._renderList();
        }

        _onMove(sectionName, delta) {
            const arrangement = this._safeArrangement();
            const fromIdx = arrangement.indexOf(sectionName);
            const toIdx = fromIdx + delta;
            if (fromIdx === -1 || toIdx < 0 || toIdx >= arrangement.length) {
                return;
            }
            [arrangement[fromIdx], arrangement[toIdx]] = [arrangement[toIdx], arrangement[fromIdx]];
            this.songData.arrangement = arrangement;
            this._scheduleRegeneration();
            this._renderList();
        }

        _clearRepeatFor(sectionName) {
            const counts = this._repeatCounts();
            if (counts[sectionName]) {
                delete counts[sectionName];
            }
            this.songData.section_repeats = counts;
        }

        _scheduleRegeneration() {
            if (this.onChange) {
                this.onChange(this.songData, this.style, this.options);
            }
            this._clearDebounce();
            this.debounceTimer = this.timers.setTimeout(() => {
                this.debounceTimer = null;
                this.regeneratePreview();
            }, this.debounceMs);
        }

        _clearDebounce() {
            if (this.debounceTimer !== null) {
                this.timers.clearTimeout(this.debounceTimer);
                this.debounceTimer = null;
            }
        }

        _repeatCounts() {
            const existing = this.songData?.section_repeats || {};
            return { ...existing };
        }

        _safeArrangement() {
            return Array.isArray(this.songData?.arrangement)
                ? [...this.songData.arrangement]
                : [];
        }

        /** Coerce stored arrangement data into the canonical shape used by
         *  arrangement editing. Repeated/compound arrangements ("V1 x2, Chorus")
         *  are handled by the section_repeats map rather than duplicated rows. */
        _normaliseArrangement() {
            if (!this.songData) return;
            if (!Array.isArray(this.songData.arrangement)) {
                this.songData.arrangement = [];
            }
        }

        _noteLines(value) {
            return String(value || '')
                .split(/\r?\n/)
                .map((line) => line.trim())
                .filter(Boolean);
        }

        _stringList(value) {
            if (Array.isArray(value)) {
                return value
                    .map((item) => String(item ?? '').trim())
                    .filter(Boolean);
            }
            if (typeof value === 'string') {
                return this._noteLines(value);
            }
            return [];
        }

        _renderNoteFields() {
            const rawNotes = this.songData?.practice_notes;
            const notes = rawNotes && typeof rawNotes === 'object' && !Array.isArray(rawNotes)
                ? rawNotes
                : {};
            this.preservedPracticeNotes = {};
            const boxes = [];

            Object.entries(notes).forEach(([key, value]) => {
                const lines = this._stringList(value);
                if (STRUCTURAL_NOTE_KEYS.has(key)) {
                    if (lines.length) {
                        this.preservedPracticeNotes[key] = lines;
                    }
                    return;
                }
                if (lines.length) {
                    boxes.push({ key, notes: lines });
                }
            });

            this.noteBoxes = boxes;
            this._renderNoteCards();
        }

        _renderNoteCards() {
            if (!this.notesContainer) {
                return;
            }
            this.notesContainer.replaceChildren();
            this.noteBoxes.forEach((box, index) => {
                this.notesContainer.appendChild(this._buildNoteCard(box, index));
            });
            if (!this.noteBoxes.length) {
                const empty = this._element('p', 'song-editor__notes-empty');
                empty.textContent =
                    'No practice notes yet. Select Add note to add one.';
                this.notesContainer.appendChild(empty);
            }
            this._refreshNoteTargets();
        }

        _buildNoteCard(box, index) {
            const card = this._element('div', 'song-editor__note-card');
            const head = this._element('div', 'song-editor__note-head');

            const targetGroup = this._element(
                'label', 'song-editor__field song-editor__note-target'
            );
            const targetLabel = this._element('span', 'song-editor__label');
            targetLabel.textContent = 'Slide';
            const select = this.document.createElement('select');
            select.setAttribute('data-note-target', 'true');
            select.addEventListener('change', () => this._onNoteTargetChange(box));
            targetGroup.appendChild(targetLabel);
            targetGroup.appendChild(select);
            head.appendChild(targetGroup);

            const removeButton = this._element(
                'button',
                'secondary secondary--quiet song-editor__note-remove'
            );
            removeButton.type = 'button';
            removeButton.textContent = 'Remove';
            removeButton.addEventListener('click', () => this._onRemoveNote(box));
            head.appendChild(removeButton);
            card.appendChild(head);

            const noteGroup = this._element(
                'label', 'song-editor__field song-editor__field--wide'
            );
            const noteLabel = this._element('span', 'song-editor__label');
            noteLabel.textContent = 'Note';
            const textarea = this.document.createElement('textarea');
            textarea.rows = 2;
            textarea.placeholder = 'One note per line';
            textarea.value = (box.notes || []).join('\n');
            textarea.addEventListener('input', () => this._onNoteInput(box));
            textarea.addEventListener('blur', () => this.flushRegeneration());
            textarea.addEventListener('keydown', (event) => {
                if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
                    event.preventDefault?.();
                    this.flushRegeneration();
                }
            });
            noteGroup.appendChild(noteLabel);
            noteGroup.appendChild(textarea);
            card.appendChild(noteGroup);

            box.card = card;
            box.select = select;
            box.textarea = textarea;
            box.removeButton = removeButton;
            box.index = index;
            return card;
        }

        _slideTargets() {
            const targets = [{ key: TITLE_SLIDE_KEY, label: TITLE_SLIDE_LABEL }];
            const sections = this.songData?.sections || {};
            const baseArrangement = Array.isArray(this.songData?.arrangement)
                && this.songData.arrangement.length
                ? this.songData.arrangement
                : Object.keys(sections);
            const sectionRepeats = this.songData?.section_repeats || {};
            const arrangement = [];
            baseArrangement.forEach((name) => {
                if (!name) { return; }
                const rawCount = Number(sectionRepeats[name]);
                const repeatCount = Number.isFinite(rawCount) && rawCount > 1
                    ? Math.min(9, Math.floor(rawCount))
                    : 1;
                for (let i = 0; i < repeatCount; i += 1) {
                    arrangement.push(name);
                }
            });

            const occurrenceTotals = {};
            arrangement.forEach((name) => {
                if (!sections[name]) { return; }
                occurrenceTotals[name] = (occurrenceTotals[name] || 0) + 1;
            });
            this.sectionOccurrenceTotals = occurrenceTotals;

            const occurrenceSeen = {};
            const seenKeys = new Set();
            arrangement.forEach((sectionName) => {
                const section = sections[sectionName];
                if (!section) { return; }
                occurrenceSeen[sectionName] = (occurrenceSeen[sectionName] || 0) + 1;
                const occurrenceNumber = occurrenceSeen[sectionName];
                const occurrenceTotal = occurrenceTotals[sectionName] || 1;
                const partCount = this._sectionSlideCount(section);
                for (let part = 1; part <= partCount; part += 1) {
                    let key;
                    if (occurrenceTotal > 1) {
                        key = part === 1
                            ? `${sectionName} (repeat ${occurrenceNumber})`
                            : `${sectionName} (repeat ${occurrenceNumber}, slide ${part})`;
                    } else {
                        key = part === 1
                            ? sectionName
                            : `${sectionName} (slide ${part})`;
                    }
                    if (seenKeys.has(key)) { continue; }
                    seenKeys.add(key);
                    let label;
                    if (occurrenceTotal > 1) {
                        label = partCount > 1
                            ? `${sectionName} (repeat ${occurrenceNumber} of ${occurrenceTotal}, slide ${part} of ${partCount})`
                            : `${sectionName} (repeat ${occurrenceNumber} of ${occurrenceTotal})`;
                    } else {
                        label = partCount > 1
                            ? `${sectionName} (slide ${part} of ${partCount})`
                            : sectionName;
                    }
                    targets.push({ key, label });
                }
            });
            return targets;
        }

        _slideTargetLabel(key) {
            const target = (this.slideTargets || []).find(
                (entry) => entry.key === key
            );
            if (target) {
                return target.label;
            }
            const sections = this.songData?.sections || {};
            const totals = this.sectionOccurrenceTotals || {};
            for (const [sectionName, total] of Object.entries(totals)) {
                if (total <= 1 || !sections[sectionName]) { continue; }
                if (key === sectionName) {
                    return `${sectionName} (all ${total} repeats)`;
                }
                const prefix = `${sectionName} (slide `;
                if (key.startsWith(prefix) && key.endsWith(')')) {
                    const part = key.slice(prefix.length, -1);
                    if (/^\d+$/.test(part)) {
                        return `${sectionName} (slide ${part}, all ${total} repeats)`;
                    }
                }
            }
            return `${key} (slide not in deck)`;
        }

        _sectionSlideCount(section) {
            const lines = Array.isArray(section?.lines) ? section.lines : [];
            let parts = 0;
            let hasLines = false;
            lines.forEach((line) => {
                if (this._isBlankLine(line)) {
                    if (hasLines) {
                        parts += 1;
                        hasLines = false;
                    }
                } else {
                    hasLines = true;
                }
            });
            if (hasLines) { parts += 1; }
            return Math.max(parts, 1);
        }

        _isBlankLine(line) {
            if (typeof line === 'string') {
                return line.trim() === '';
            }
            if (!line || typeof line !== 'object') {
                return true;
            }
            if (line.chordpro !== undefined || line.raw !== undefined) {
                const raw = line.chordpro !== undefined ? line.chordpro : line.raw;
                return String(raw ?? '').trim() === '';
            }
            const text = String(line.text || '');
            const chords = Array.isArray(line.chords) ? line.chords : [];
            return text.trim() === '' && chords.length === 0;
        }

        _refreshNoteTargets() {
            this.slideTargets = this._slideTargets();
            this.noteBoxes.forEach((box, index) => {
                this._populateNoteSelect(box);
                this._updateNoteBoxLabels(box, index);
            });
            this._updateAddNoteButton();
        }

        _populateNoteSelect(box) {
            const select = box.select;
            if (!select) {
                return;
            }
            const targets = Array.isArray(this.slideTargets) ? this.slideTargets : [];
            const usedByOthers = new Set(
                this.noteBoxes
                    .filter((other) => other !== box && other.key)
                    .map((other) => other.key)
            );
            const options = targets.map((target) => ({
                key: target.key,
                label: target.label,
            }));
            if (box.key && !options.some((option) => option.key === box.key)) {
                options.push({
                    key: box.key,
                    label: this._slideTargetLabel(box.key),
                });
            }

            select.replaceChildren();
            options.forEach((optionInfo) => {
                const option = this.document.createElement('option');
                option.value = optionInfo.key;
                option.textContent = optionInfo.label;
                option.disabled = usedByOthers.has(optionInfo.key)
                    && optionInfo.key !== box.key;
                select.appendChild(option);
            });
            select.value = box.key;
        }

        _updateNoteBoxLabels(box, index) {
            const label = this._slideTargetLabel(box.key);
            if (box.select) {
                box.select.setAttribute('aria-label', `Slide for note ${index + 1}`);
            }
            if (box.textarea) {
                box.textarea.setAttribute('aria-label', `Note for ${label}`);
            }
            if (box.removeButton) {
                box.removeButton.setAttribute(
                    'aria-label', `Remove note for ${label}`
                );
            }
        }

        _updateAddNoteButton() {
            if (!this.addNoteButton) {
                return;
            }
            const used = new Set(this.noteBoxes.map((box) => box.key));
            const available = (this.slideTargets || []).some(
                (target) => !used.has(target.key)
            );
            this.addNoteButton.disabled = Boolean(this.isDisabled || !available);
            this.addNoteButton.title = available
                ? 'Add a note for a slide'
                : 'Every slide already has a note.';
        }

        _onAddNote() {
            if (this.isDisabled) {
                return;
            }
            const used = new Set(this.noteBoxes.map((box) => box.key));
            const target = (this.slideTargets || []).find(
                (entry) => !used.has(entry.key)
            );
            if (!target) {
                return;
            }
            this.noteBoxes.push({ key: target.key, notes: [] });
            this._renderNoteCards();
            const added = this.noteBoxes[this.noteBoxes.length - 1];
            if (added?.textarea && typeof added.textarea.focus === 'function') {
                added.textarea.focus();
            }
        }

        _onNoteInput(box) {
            box.notes = this._noteLines(box.textarea?.value ?? '');
            this._applyPracticeNotesFromBoxes();
            this._scheduleRegeneration();
        }

        _onNoteTargetChange(box) {
            const nextKey = box.select?.value;
            if (!nextKey || nextKey === box.key) {
                return;
            }
            if (this.noteBoxes.some(
                (other) => other !== box && other.key === nextKey
            )) {
                box.select.value = box.key;
                return;
            }
            box.key = nextKey;
            box.notes = this._noteLines(box.textarea?.value ?? '');
            this._applyPracticeNotesFromBoxes();
            this._refreshNoteTargets();
            this._scheduleRegeneration();
        }

        _onRemoveNote(box) {
            const index = this.noteBoxes.indexOf(box);
            if (index === -1) {
                return;
            }
            this.noteBoxes.splice(index, 1);
            this._applyPracticeNotesFromBoxes();
            this._renderNoteCards();
            this._scheduleRegeneration();
        }

        _applyPracticeNotesFromBoxes() {
            const next = {};
            Object.entries(this.preservedPracticeNotes || {}).forEach(
                ([key, lines]) => {
                    if (Array.isArray(lines) && lines.length) {
                        next[key] = [...lines];
                    }
                }
            );
            this.noteBoxes.forEach((box) => {
                const key = String(box.key || '').trim();
                const lines = this._noteLines((box.notes || []).join('\n'));
                if (key && lines.length) {
                    next[key] = lines;
                }
            });
            if (Object.keys(next).length) {
                this.songData.practice_notes = next;
            } else {
                delete this.songData.practice_notes;
            }
        }

        _renderWarnings() {
            if (!this.showWarnings) {
                this.warningList.hidden = true;
                this.warningList.replaceChildren();
                return;
            }

            this.warningList.hidden = this.warnings.length === 0;
            if (!this.warnings.length) {
                this.warningList.replaceChildren();
                return;
            }

            const list = this.document.createElement('ul');
            this.warnings.forEach((warning) => {
                const item = this.document.createElement('li');
                item.textContent = warning;
                list.appendChild(item);
            });
            this.warningList.replaceChildren(list);
        }

        _setStatus(message, isError = false) {
            this.status.textContent = message;
            this.status.classList.toggle('is-error', isError);
        }

        _setDisabled(disabled) {
            this.isDisabled = Boolean(disabled);
            this.itemNodes.forEach((row) => {
                row.querySelectorAll('input, button').forEach((control) => {
                    control.disabled = disabled;
                });
            });
            if (this.adderButton) this.adderButton.disabled = disabled;
            if (this.adderSelect) this.adderSelect.disabled = disabled;
            this.noteBoxes.forEach((box) => {
                if (box.select) { box.select.disabled = disabled; }
                if (box.textarea) { box.textarea.disabled = disabled; }
                if (box.removeButton) { box.removeButton.disabled = disabled; }
            });
            this._updateAddNoteButton();
        }

        _sectionTitle(text) {
            const heading = this.document.createElement('h4');
            heading.className = 'arrangement-editor__section-title';
            heading.textContent = text;
            return heading;
        }

        _element(tagName, className) {
            const element = this.document.createElement(tagName);
            element.className = className;
            return element;
        }

        _resolveContainer(containerOrId) {
            const container = typeof containerOrId === 'string'
                ? this.document.getElementById(containerOrId)
                : containerOrId;
            if (!container) {
                throw new Error('ArrangementEditor container not found');
            }
            return container;
        }

        _clone(value) {
            return JSON.parse(JSON.stringify(value));
        }
    }

    return ArrangementEditor;
}));

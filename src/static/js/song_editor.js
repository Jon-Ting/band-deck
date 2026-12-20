(function(root, factory) {
    if (typeof module === 'object' && module.exports) {
        module.exports = factory();
    } else {
        root.SongEditor = factory();
    }
}(typeof window !== 'undefined' ? window : globalThis, function() {
    'use strict';

    const MIN_FONT_SIZE = 16;
    const MAX_FONT_SIZE = 60;
    const MIN_MAX_LINES = 2;
    const MAX_MAX_LINES = 10;
    const DEFAULT_MAX_LINES = 6;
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
        return style === 'audience' ? MAX_FONT_SIZE : DEFAULT_FONT_SIZE;
    }

    class SongEditor {
        constructor(containerOrId, options = {}) {
            this.document = options.document || document;
            this.Event = options.Event || this.document.defaultView?.Event || Event;
            this.container = this._resolveContainer(containerOrId);
            this.fetch = options.fetch || fetch.bind(globalThis);
            this.preview = options.preview || null;
            this.debounceMs = Number.isInteger(options.debounceMs) ? options.debounceMs : 500;
            this.timers = options.timers || {
                setTimeout: setTimeout.bind(globalThis),
                clearTimeout: clearTimeout.bind(globalThis),
            };
            this.endpoint = options.endpoint || '/api/regenerate';
            this.songData = null;
            this.debounceTimer = null;
            this.regenerating = false;
            this.pendingRegeneration = false;
            this.warnings = [];
            this.fields = {};
            this.fieldGroups = {};
            this.sectionFields = {};
            this.sectionNameInputs = {};
            this.sectionCards = {};
            this.sectionRenameButtons = {};
            this.sectionDeleteButtons = {};
            this.sectionStates = {};
            this.sectionSummaries = {};
            this.autoBlankIndices = {};
            this.isDisabled = false;
            this._sectionErrorSeq = 0;
            const requestedStyle = String(options.style || '').trim().toLowerCase();
            this.style = VALID_STYLES.includes(requestedStyle)
                ? requestedStyle
                : DEFAULT_STYLE;
            // The host page can own the single warnings surface. When
            // showWarnings is false, this editor reports warnings through
            // onWarnings instead of drawing its own list.
            this.showWarnings = options.showWarnings !== false;
            this.onWarnings = typeof options.onWarnings === 'function'
                ? options.onWarnings
                : null;
            // Notifies the host page as soon as the user edits a field, so
            // Save/Download and the other editor never work from stale data.
            this.onChange = typeof options.onChange === 'function'
                ? options.onChange
                : null;
            const previewOptions = options.previewOptions || {};
            this._hasExplicitFontSize = Object.prototype.hasOwnProperty.call(
                previewOptions,
                'font_size'
            );
            this.options = {
                show_metadata: true,
                font_size: styleDefaultFontSize(this.style, null),
                max_lines_per_slide: DEFAULT_MAX_LINES,
                ...previewOptions,
            };
            this._fontSizeIsGuess = this.style === 'audience'
                && !this._hasExplicitFontSize;
            this.options.max_lines_per_slide = this._clampMaxLines(
                this.options.max_lines_per_slide
            );

            this._build();
        }

        setSongData(songData) {
            const previousSections = this.songData?.sections || {};
            const previousMarkers = this.autoBlankIndices || {};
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
                this._fontSizeIsGuess = this.style === 'audience';
            } else if (preserveInitialExplicit) {
                this._fontSizeIsGuess = false;
            }
            const carriedMarkers = {};
            Object.entries(this.songData.sections || {}).forEach(([sectionName, section]) => {
                const markers = previousMarkers[sectionName];
                const previousSection = previousSections[sectionName];
                if (!markers || !markers.length || !previousSection) {
                    return;
                }
                const previousLines = this._sectionToLines(previousSection);
                const nextLines = this._sectionToLines(section);
                if (
                    previousLines.length === nextLines.length &&
                    previousLines.every((line, index) => line === nextLines[index])
                ) {
                    carriedMarkers[sectionName] = markers;
                }
            });
            this._populateFields();
            this._renderSectionFields(carriedMarkers);
            this._setStatus('');
        }

        setDisplayOptions(displayOptions, meta) {
            if (!displayOptions || typeof displayOptions !== 'object') {
                return;
            }
            this.options = { ...this.options, ...displayOptions };
            if (meta && typeof meta.fontSizeIsGuess === 'boolean') {
                this._fontSizeIsGuess = meta.fontSizeIsGuess;
            }
            if (this.fields.font_size) {
                this.fields.font_size.value = String(this.options.font_size);
            }
        }

        isFontSizeGuessed() {
            return Boolean(this._fontSizeIsGuess);
        }

        onFieldEdit(field, value) {
            this._updateField(field, value);
            this._scheduleRegeneration();
        }

        onBlur() {
            this._normalizeMaxLinesField();
            return this.flushRegeneration();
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
                // Keep the edits that arrived during the current request:
                // run one more regeneration when this one finishes.
                this.pendingRegeneration = true;
                return null;
            }

            this.regenerating = true;
            this.pendingRegeneration = false;
            this._setStatus('Updating preview...');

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
                    const loadPreview = this.preview.loadHtml || this.preview.loadPreview;
                    if (loadPreview) {
                        loadPreview.call(this.preview, result.html_content, {
                            slideCount: result.slide_count,
                            warnings: this.showWarnings ? this.warnings : [],
                        });
                    }
                }

                this._setStatus('Preview updated');
                return result;
            } catch (error) {
                this._setStatus(error.message || 'Failed to update preview', true);
                // A rejected edit still needs a fresh validation result so
                // the Checks panel can explain what is blocking the action.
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
            this.root = this._element('div', 'song-editor');
            const form = this._element('form', 'song-editor__form');
            form.addEventListener('submit', (event) => {
                event.preventDefault();
                this.flushRegeneration();
            });

            form.appendChild(this._sectionTitle('Song Details'));
            const detailsRow = this._element('div', 'song-editor__details-row');
            this.fields.title = this._field(detailsRow, 'Title', 'title');
            this.fields.display_key = this._field(detailsRow, 'Display Key', 'display_key');
            this.fields.target_key = this._field(detailsRow, 'Target Key', 'target_key');
            form.appendChild(detailsRow);
            const metaRow = this._element(
                'div', 'song-editor__details-row song-editor__details-row--meta'
            );
            this.fields.capo = this._field(metaRow, 'Capo', 'capo');
            this.fields.bpm = this._field(metaRow, 'BPM', 'bpm', 'number');
            this.fields.time_signature = this._field(metaRow, 'Time Signature', 'time_signature');
            this.fields.copyright = this._field(metaRow, 'Copyright', 'copyright');
            this.fields.copyright.placeholder = '© 2024 Writer';
            this.fields.license_number = this._field(metaRow, 'License Number', 'license_number');
            this.fields.license_number.placeholder = 'e.g. 1234567';
            form.appendChild(metaRow);

            form.appendChild(this._sectionTitle('Display'));
            form.appendChild(this._styleGuide());
            const displayRow = this._element('div', 'song-editor__display-row');
            this.fields.style = this._selectField(displayRow, 'Style', 'style', [
                ['musician', 'Musician'],
                ['audience', 'Audience'],
            ]);
            this.fields.font_size = this._field(displayRow, 'Font Size', 'font_size', 'number');
            this.fields.font_size.min = String(MIN_FONT_SIZE);
            this.fields.font_size.max = String(MAX_FONT_SIZE);
            this._appendHint(
                this.fieldGroups.font_size,
                `Capped: ${MIN_FONT_SIZE} to ${MAX_FONT_SIZE} px`
            );
            this.fields.max_lines_per_slide = this._field(
                displayRow,
                'Max Lines per Slide',
                'max_lines_per_slide',
                'number'
            );
            this.fields.max_lines_per_slide.min = String(MIN_MAX_LINES);
            this.fields.max_lines_per_slide.max = String(MAX_MAX_LINES);
            this._appendHint(
                this.fieldGroups.max_lines_per_slide,
                `Capped: ${MIN_MAX_LINES} to ${MAX_MAX_LINES} lines`
            );
            const checkboxStack = this._element('div', 'song-editor__checkbox-stack');
            this.fields.show_metadata = this._checkboxField(checkboxStack, 'Show Metadata', 'show_metadata');
            displayRow.appendChild(checkboxStack);
            form.appendChild(displayRow);

            this.sectionsContainer = this._element('div', 'song-editor__sections');
            form.appendChild(this._sectionTitle('Lyrics and Chords'));
            const lyricsHint = this._element('p', 'editor-description');
            lyricsHint.textContent = 'Put chords in square brackets before the syllable that changes, and wrap highlighted lyric text in double curly brackets, for example: ';
            const lyricsHintExample = this._element('code');
            lyricsHintExample.textContent = '[G]We {{sing}} with [C]joy';
            lyricsHint.appendChild(lyricsHintExample);
            form.appendChild(lyricsHint);
            const splitHint = this._element('p', 'song-editor__section-hint');
            splitHint.textContent =
                'Change a section name and press Enter to rename it in the song, arrangement, notes, and repeats. Leave an empty line between lines to split a section into more slides.';
            form.appendChild(splitHint);
            form.appendChild(this.sectionsContainer);

            this.addSectionButton = this._element(
                'button', 'secondary song-editor__add-section'
            );
            this.addSectionButton.type = 'button';
            this.addSectionButton.textContent = 'Add new section';
            this.addSectionButton.addEventListener('click', () => this._onAddSection());
            this.sectionActions = this._element('div', 'song-editor__section-actions');
            this.sectionActions.appendChild(this.addSectionButton);

            this.status = this._element('div', 'song-editor__status');
            this.status.setAttribute('aria-live', 'polite');
            this.warningList = this._element('div', 'song-editor__warnings');
            this.warningList.hidden = true;

            this.root.appendChild(form);
            this.root.appendChild(this.status);
            this.root.appendChild(this.warningList);
            this.container.replaceChildren(this.root);
        }

        _styleGuide() {
            const guide = this._element('div', 'song-editor__style-guide');
            const intro = this._element('p', 'song-editor__style-guide-intro');
            intro.textContent =
                'Each style changes what appears on each slide. You can change Font Size and Max Lines per Slide. The Audience style starts with a guessed size that fits the longest lyric line. The Show Metadata checkbox applies to the Musician style.';
            guide.appendChild(intro);
            const list = this._element('ul', 'song-editor__style-guide-list');
            const items = [
                [
                    'Musician',
                    'Shows chords above the lyrics, the metadata bar, the navigation strip, and practice notes on the right. Uses smaller lyric text.',
                ],
                [
                    'Audience',
                    'Centers lyrics and uses the Font Size setting (starts with a guessed size for the longest lyric line), with the copyright and license number at the bottom. Hides chords, section names, metadata, navigation strip, and practice notes.',
                ],
            ];
            items.forEach(([label, description]) => {
                const item = this._element('li', 'song-editor__style-guide-item');
                const name = this._element('strong', 'song-editor__style-guide-name');
                name.textContent = label;
                const text = this._element('span', 'song-editor__style-guide-text');
                text.textContent = description;
                item.appendChild(name);
                item.appendChild(text);
                list.appendChild(item);
            });
            guide.appendChild(list);
            return guide;
        }

        _field(parent, labelText, name, type = 'text') {
            const input = this.document.createElement('input');
            input.type = type;
            return this._wrapControl(parent, labelText, name, input);
        }

        _selectField(parent, labelText, name, options) {
            const select = this.document.createElement('select');
            options.forEach(([value, text]) => {
                const option = this.document.createElement('option');
                option.value = value;
                option.textContent = text;
                select.appendChild(option);
            });
            return this._wrapControl(parent, labelText, name, select);
        }

        _checkboxField(parent, labelText, name) {
            const checkbox = this.document.createElement('input');
            checkbox.type = 'checkbox';
            return this._wrapControl(parent, labelText, name, checkbox);
        }

        _wrapControl(parent, labelText, name, control) {
            const group = this._element('label', 'song-editor__field');
            if (control.type === 'checkbox') {
                group.classList.add('song-editor__field--checkbox');
            }
            if (control.tagName === 'TEXTAREA') {
                group.classList.add('song-editor__field--wide');
            }
            const label = this._element('span', 'song-editor__label');
            label.textContent = labelText;
            control.name = name;
            control.setAttribute('data-field', name);
            this._bindControl(control);
            group.appendChild(label);
            group.appendChild(control);
            parent.appendChild(group);
            this.fieldGroups[name] = group;
            return control;
        }

        _appendHint(group, text) {
            const hint = this._element('span', 'song-editor__hint');
            hint.textContent = text;
            group.appendChild(hint);
            return hint;
        }

        _bindControl(control) {
            control.addEventListener('input', () => {
                this.onFieldEdit(control.dataset.field, this._controlValue(control));
            });
            control.addEventListener('change', () => {
                this.onFieldEdit(control.dataset.field, this._controlValue(control));
                if (control.dataset.field === 'max_lines_per_slide') {
                    this._normalizeMaxLinesField();
                }
            });
            control.addEventListener('blur', () => {
                this.onBlur();
            });
            control.addEventListener('keydown', (event) => {
                if (control.tagName === 'TEXTAREA') {
                    if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
                        event.preventDefault?.();
                        this.flushRegeneration();
                    }
                    return;
                }
                if (event.key === 'Enter' && !event.shiftKey) {
                    event.preventDefault?.();
                    this.flushRegeneration();
                }
            });
        }

        _populateFields() {
            if (!this.songData) {
                return;
            }

            const title = this._capitalizeWords(this.songData.title || '');
            if (title) {
                this.songData.title = title;
            }
            this.fields.title.value = title;
            const displayKey = this._resolveDisplayKey();
            this.fields.display_key.value = displayKey;
            if (displayKey) {
                this.songData.display_key = displayKey;
            }
            const targetKey = String(this.songData.target_key ?? '').trim();
            this.fields.target_key.value = ['', 'unknown', 'none'].includes(targetKey.toLowerCase())
                ? ''
                : targetKey;
            const explicitCapo = this.songData.capo || '';
            const computedCapo = this._computeCapo(displayKey, targetKey);
            this.fields.capo.value = explicitCapo || computedCapo;
            if (!explicitCapo) {
                this.songData.capo = computedCapo || null;
            }
            this.fields.bpm.value = this.songData.bpm == null ? '' : String(this.songData.bpm);
            this.fields.time_signature.value = this.songData.time_signature || '';
            this.fields.copyright.value = this.songData.copyright || '';
            this.fields.license_number.value = this.songData.license_number
                || this.songData.ccli_number
                || '';
            this.fields.style.value = this.style;
            this.fields.font_size.value = String(this.options.font_size);
            this.fields.max_lines_per_slide.value = String(this.options.max_lines_per_slide);
            this.fields.show_metadata.checked = Boolean(this.options.show_metadata);
        }

        _renderSectionFields(carriedMarkers = {}) {
            this.sectionFields = {};
            this.sectionNameInputs = {};
            this.sectionCards = {};
            this.sectionSummaries = {};
            this.sectionRenameButtons = {};
            this.sectionDeleteButtons = {};
            this.sectionStates = {};
            this.autoBlankIndices = { ...carriedMarkers };
            this.sectionsContainer.replaceChildren();
            const sections = this.songData?.sections || {};

            this._orderedSectionNames(sections).forEach((sectionName) => {
                this.sectionsContainer.appendChild(
                    this._buildSectionCard(sectionName, sections[sectionName])
                );
            });

            if (this.sectionActions) {
                this.sectionsContainer.appendChild(this.sectionActions);
            }
            this._updateSectionActionStates();
        }

        _orderedSectionNames(sections) {
            const names = [];
            const seen = new Set();
            const arrangement = Array.isArray(this.songData?.arrangement)
                ? this.songData.arrangement
                : [];
            arrangement.forEach((name) => {
                if (
                    !Object.prototype.hasOwnProperty.call(sections, name) ||
                    seen.has(name)
                ) {
                    return;
                }
                seen.add(name);
                names.push(name);
            });
            Object.keys(sections).forEach((name) => {
                if (seen.has(name)) {
                    return;
                }
                seen.add(name);
                names.push(name);
            });
            return names;
        }

        _buildSectionCard(sectionName, section) {
            const card = this._element('details', 'song-editor__section-card');
            card.open = true;
            card.setAttribute('data-section-card', sectionName);

            const summary = this._element('summary', 'song-editor__section-summary');
            const summaryName = this._element('span', 'song-editor__section-summary-name');
            summaryName.textContent = sectionName;

            const nameInput = this.document.createElement('input');
            nameInput.type = 'text';
            nameInput.className = 'song-editor__section-name-input';
            nameInput.value = sectionName;
            nameInput.name = `section-name:${sectionName}`;
            nameInput.hidden = true;
            nameInput.setAttribute('data-section-name', sectionName);
            nameInput.setAttribute('aria-label', `Section name for ${sectionName}`);
            this._sectionErrorSeq += 1;
            const errorId = `song-editor-section-error-${this._sectionErrorSeq}`;
            nameInput.setAttribute('aria-describedby', errorId);
            const tools = this._element('span', 'song-editor__section-tools');
            const renameButton = this._element(
                'button', 'song-editor__icon-button song-editor__section-rename'
            );
            renameButton.type = 'button';
            renameButton.innerHTML = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>';
            renameButton.setAttribute('aria-label', `Rename section ${sectionName}`);
            renameButton.title = `Rename section ${sectionName}`;
            const deleteButton = this._element(
                'button', 'song-editor__icon-button song-editor__section-delete'
            );
            deleteButton.type = 'button';
            deleteButton.innerHTML = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/></svg>';
            deleteButton.setAttribute('aria-label', `Delete section ${sectionName}`);
            deleteButton.title = `Delete section ${sectionName}`;
            tools.appendChild(renameButton);
            tools.appendChild(deleteButton);
            summary.appendChild(summaryName);
            summary.appendChild(nameInput);
            summary.appendChild(tools);
            card.appendChild(summary);

            const body = this._element('div', 'song-editor__section-body');
            card.appendChild(body);

            const error = this._element('p', 'song-editor__section-error');
            error.setAttribute('id', errorId);
            error.setAttribute('role', 'alert');
            error.hidden = true;
            body.appendChild(error);

            const state = { name: sectionName, input: nameInput, error };
            renameButton.addEventListener('click', (event) => {
                // Keep clicks on the row buttons from opening or closing the row.
                event.preventDefault?.();
                event.stopPropagation?.();
                this._setSectionNameError(state, '');
                this._setSectionRenaming(state.name, true);
            });
            nameInput.addEventListener('click', (event) => {
                event.preventDefault?.();
                event.stopPropagation?.();
            });
            nameInput.addEventListener('input', () => {
                const message = this._validateSectionName(nameInput.value, state.name);
                this._setSectionNameError(state, message);
            });
            nameInput.addEventListener('change', () => {
                this._onSectionNameChange(state, nameInput);
            });
            nameInput.addEventListener('keydown', (event) => {
                if (event.key === 'Escape') {
                    event.preventDefault?.();
                    nameInput.value = state.name;
                    this._setSectionNameError(state, '');
                    this._setSectionRenaming(state.name, false);
                    return;
                }
                if (event.key === 'Enter') {
                    event.preventDefault?.();
                    this._onSectionNameChange(state, nameInput);
                }
            });
            deleteButton.addEventListener('click', (event) => {
                event.preventDefault?.();
                event.stopPropagation?.();
                this._onDeleteSection(state.name);
            });

            const textarea = this.document.createElement('textarea');
            textarea.rows = 5;
            textarea.value = this._sectionToChordPro(section);
            textarea.setAttribute('data-field', `section:${sectionName}`);
            textarea.setAttribute('aria-label', `${sectionName} lyrics and chords`);
            this._bindControl(textarea);

            const group = this._element('div', 'song-editor__field song-editor__field--wide');
            group.appendChild(textarea);
            body.appendChild(group);

            this.sectionFields[sectionName] = textarea;
            this.sectionSummaries[sectionName] = summaryName;
            this.sectionNameInputs[sectionName] = nameInput;
            this.sectionCards[sectionName] = card;
            this.sectionRenameButtons[sectionName] = renameButton;
            this.sectionDeleteButtons[sectionName] = deleteButton;
            this.sectionStates[sectionName] = state;
            return card;
        }

        _setSectionRenaming(sectionName, editing) {
            const summaryName = this.sectionSummaries?.[sectionName];
            const nameInput = this.sectionNameInputs?.[sectionName];
            if (!summaryName || !nameInput) {
                return;
            }
            summaryName.hidden = Boolean(editing);
            nameInput.hidden = !editing;
            if (editing) {
                if (typeof nameInput.focus === 'function') {
                    nameInput.focus();
                }
                if (typeof nameInput.select === 'function') {
                    nameInput.select();
                }
            }
        }

        _validateSectionName(rawValue, currentName) {
            const nextName = String(rawValue ?? '').trim();
            if (!nextName) {
                return 'Section name cannot be empty.';
            }
            const sections = this.songData?.sections || {};
            if (
                nextName !== currentName &&
                Object.prototype.hasOwnProperty.call(sections, nextName)
            ) {
                return `A section named "${nextName}" already exists.`;
            }
            return '';
        }

        _setSectionNameError(state, message) {
            if (!state) {
                return;
            }
            if (state.error) {
                state.error.textContent = message || '';
                state.error.hidden = !message;
            }
            if (state.input) {
                if (state.input.classList) {
                    if (message) {
                        state.input.classList.add('is-invalid');
                    } else {
                        state.input.classList.remove('is-invalid');
                    }
                }
                if (message) {
                    state.input.setAttribute('aria-invalid', 'true');
                } else if (typeof state.input.removeAttribute === 'function') {
                    state.input.removeAttribute('aria-invalid');
                } else if (state.input.attributes) {
                    delete state.input.attributes['aria-invalid'];
                }
            }
        }

        _onSectionNameChange(state, input) {
            if (!this.songData || !state) {
                return;
            }
            const nextName = String(input?.value ?? '').trim();
            const message = this._validateSectionName(nextName, state.name);
            if (message) {
                if (input) {
                    input.value = state.name;
                }
                this._setSectionNameError(state, message);
                this._setSectionRenaming(state.name, false);
                return;
            }
            this._setSectionNameError(state, '');
            if (input) {
                input.value = nextName;
            }
            if (nextName === state.name) {
                this._setSectionRenaming(state.name, false);
                return;
            }
            this._renameSection(state.name, nextName);
            this._setSectionRenaming(nextName, false);
        }

        _renameSection(oldName, newName) {
            const sections = this.songData?.sections || {};
            if (!Object.prototype.hasOwnProperty.call(sections, oldName)) {
                return;
            }

            const renamedSections = {};
            Object.entries(sections).forEach(([key, value]) => {
                if (key !== oldName) {
                    renamedSections[key] = value;
                    return;
                }
                const nextSection = { ...value, name: newName };
                const oldInferredType = this._inferSectionType(oldName);
                const newInferredType = this._inferSectionType(newName);
                if (!nextSection.type || nextSection.type === oldInferredType) {
                    nextSection.type = newInferredType;
                }
                renamedSections[newName] = nextSection;
            });
            // Rename notes before swapping section keys so note keys that
            // belong to another real section are not treated as derived keys.
            this._renamePracticeNotes(oldName, newName);
            this.songData.sections = renamedSections;

            if (Array.isArray(this.songData.arrangement)) {
                this.songData.arrangement = this.songData.arrangement.map(
                    (name) => (name === oldName ? newName : name)
                );
            }

            this._renameKeyedObject('section_repeats', oldName, newName);

            if (
                this.autoBlankIndices &&
                Object.prototype.hasOwnProperty.call(this.autoBlankIndices, oldName)
            ) {
                const nextIndices = {};
                Object.entries(this.autoBlankIndices).forEach(([key, value]) => {
                    nextIndices[key === oldName ? newName : key] = value;
                });
                this.autoBlankIndices = nextIndices;
            }

            const moveEntry = (map) => {
                if (map && Object.prototype.hasOwnProperty.call(map, oldName)) {
                    map[newName] = map[oldName];
                    delete map[oldName];
                }
            };
            moveEntry(this.sectionFields);
            moveEntry(this.sectionNameInputs);
            moveEntry(this.sectionCards);
            moveEntry(this.sectionSummaries);
            moveEntry(this.sectionRenameButtons);
            moveEntry(this.sectionDeleteButtons);
            moveEntry(this.sectionStates);

            const state = this.sectionStates[newName];
            const card = this.sectionCards[newName];
            const nameInput = this.sectionNameInputs[newName];
            const summaryName = this.sectionSummaries[newName];
            const renameButton = this.sectionRenameButtons[newName];
            const textarea = this.sectionFields[newName];
            if (state) {
                state.name = newName;
                this._setSectionNameError(state, '');
            }
            if (card?.setAttribute) {
                card.setAttribute('data-section-card', newName);
            }
            if (summaryName) {
                summaryName.textContent = newName;
            }
            if (renameButton) {
                renameButton.setAttribute('aria-label', `Rename section ${newName}`);
                renameButton.title = `Rename section ${newName}`;
            }
            if (nameInput) {
                nameInput.value = newName;
                nameInput.name = `section-name:${newName}`;
                nameInput.setAttribute('data-section-name', newName);
                nameInput.setAttribute('aria-label', `Section name for ${newName}`);
            }
            if (textarea) {
                textarea.setAttribute('data-field', `section:${newName}`);
                textarea.setAttribute('aria-label', `${newName} lyrics and chords`);
            }
            this._updateSectionActionStates();
            this._scheduleRegeneration();
        }

        _renameKeyedObject(property, oldName, newName) {
            const source = this.songData?.[property];
            if (!source || typeof source !== 'object' || Array.isArray(source)) {
                return;
            }
            if (!Object.prototype.hasOwnProperty.call(source, oldName)) {
                return;
            }
            const next = {};
            Object.entries(source).forEach(([key, value]) => {
                if (key !== oldName) {
                    next[key] = value;
                }
            });
            next[newName] = source[oldName];
            this.songData[property] = next;
        }

        _sectionNoteKeySuffix(key, sectionName) {
            if (key === sectionName) {
                return '';
            }
            const sections = this.songData?.sections || {};
            if (Object.prototype.hasOwnProperty.call(sections, key)) {
                return null;
            }
            const prefix = `${sectionName} (`;
            if (!key.startsWith(prefix) || !key.endsWith(')')) {
                return null;
            }
            const inner = key.slice(prefix.length, -1);
            if (
                /^slide \d+$/.test(inner) ||
                /^repeat \d+(?:, slide \d+)?$/.test(inner)
            ) {
                return key.slice(sectionName.length);
            }
            return null;
        }

        _rewritePracticeNotes(sectionName, mapSuffix) {
            const notes = this.songData?.practice_notes;
            if (!notes || typeof notes !== 'object' || Array.isArray(notes)) {
                return;
            }
            const next = {};
            Object.entries(notes).forEach(([key, value]) => {
                const suffix = this._sectionNoteKeySuffix(key, sectionName);
                const targetKey = suffix === null ? key : mapSuffix(suffix);
                if (targetKey === null) {
                    return;
                }
                if (!Object.prototype.hasOwnProperty.call(next, targetKey)) {
                    next[targetKey] = value;
                } else if (
                    Array.isArray(next[targetKey]) && Array.isArray(value)
                ) {
                    next[targetKey] = [...new Set([...next[targetKey], ...value])];
                }
            });
            if (Object.keys(next).length) {
                this.songData.practice_notes = next;
            } else {
                delete this.songData.practice_notes;
            }
        }

        _renamePracticeNotes(oldName, newName) {
            this._rewritePracticeNotes(oldName, (suffix) => `${newName}${suffix}`);
        }

        _deletePracticeNotesForSection(sectionName) {
            this._rewritePracticeNotes(sectionName, () => null);
        }

        _inferSectionType(sectionName) {
            const normalized = String(sectionName || '')
                .trim()
                .toLowerCase()
                .replace(/\.+$/, '');
            if (normalized.startsWith('verse')) {
                return 'verse';
            }
            if (
                normalized.startsWith('pre-chorus') ||
                normalized.startsWith('chorus')
            ) {
                return 'chorus';
            }
            if (normalized.startsWith('bridge')) {
                return 'bridge';
            }
            if (normalized.startsWith('intro')) {
                return 'intro';
            }
            if (normalized.startsWith('outro')) {
                return 'outro';
            }
            if (normalized.startsWith('interlude')) {
                return 'interlude';
            }
            if (
                normalized.startsWith('instrumental') ||
                normalized.startsWith('tag')
            ) {
                return 'instrumental';
            }
            return 'verse';
        }

        _nextSectionName() {
            const sections = this.songData?.sections || {};
            let candidate = 'New Section';
            let counter = 2;
            while (Object.prototype.hasOwnProperty.call(sections, candidate)) {
                candidate = `New Section ${counter}`;
                counter += 1;
            }
            return candidate;
        }

        _onAddSection() {
            if (!this.songData || this.isDisabled) {
                return;
            }
            if (
                !this.songData.sections ||
                typeof this.songData.sections !== 'object' ||
                Array.isArray(this.songData.sections)
            ) {
                this.songData.sections = {};
            }
            const name = this._nextSectionName();
            this.songData.sections[name] = {
                name,
                type: this._inferSectionType(name),
                lines: [],
            };
            if (!Array.isArray(this.songData.arrangement)) {
                this.songData.arrangement = [];
            }
            this.songData.arrangement.push(name);
            this._renderSectionFields(this.autoBlankIndices);
            this._setSectionRenaming(name, true);
            this._scheduleRegeneration();
        }

        _onDeleteSection(sectionName) {
            if (!this.songData) {
                return;
            }
            const sections = this.songData.sections || {};
            const names = this._orderedSectionNames(sections);
            if (!Object.prototype.hasOwnProperty.call(sections, sectionName)) {
                return;
            }
            if (names.length <= 1) {
                const state = this.sectionStates[sectionName];
                this._setSectionNameError(
                    state, 'A song needs at least one section.'
                );
                return;
            }
            const confirmed =
                typeof window !== 'undefined' &&
                typeof window.confirm === 'function'
                    ? window.confirm(
                        `Delete section "${sectionName}"? Its lyrics, repeat count, and practice notes will be removed. This cannot be undone.`
                    )
                    : true;
            if (!confirmed) {
                return;
            }
            const removedIndex = names.indexOf(sectionName);
            const focusName = names[removedIndex + 1] || names[removedIndex - 1] || null;

            delete sections[sectionName];
            this.songData.sections = sections;
            if (Array.isArray(this.songData.arrangement)) {
                this.songData.arrangement = this.songData.arrangement.filter(
                    (name) => name !== sectionName
                );
                if (!this.songData.arrangement.length) {
                    const remaining = Object.keys(sections);
                    if (remaining.length) {
                        this.songData.arrangement = [remaining[0]];
                    }
                }
            }
            const repeats = this.songData.section_repeats;
            if (repeats && typeof repeats === 'object' && !Array.isArray(repeats)) {
                delete repeats[sectionName];
                if (!Object.keys(repeats).length) {
                    delete this.songData.section_repeats;
                }
            }
            this._deletePracticeNotesForSection(sectionName);
            if (this.autoBlankIndices) {
                delete this.autoBlankIndices[sectionName];
            }

            this._renderSectionFields(this.autoBlankIndices);
            if (focusName) {
                const nextInput = this.sectionNameInputs[focusName];
                if (nextInput && typeof nextInput.focus === 'function') {
                    nextInput.focus();
                }
            } else if (this.addSectionButton && typeof this.addSectionButton.focus === 'function') {
                this.addSectionButton.focus();
            }
            this._scheduleRegeneration();
        }

        _updateSectionActionStates() {
            const onlyOne = Object.keys(this.songData?.sections || {}).length <= 1;
            Object.entries(this.sectionDeleteButtons || {}).forEach(
                ([sectionName, button]) => {
                    button.disabled = Boolean(this.isDisabled || onlyOne);
                    button.title = onlyOne
                        ? 'A song needs at least one section.'
                        : `Delete section ${sectionName}`;
                }
            );
            Object.values(this.sectionRenameButtons || {}).forEach((button) => {
                button.disabled = Boolean(this.isDisabled);
            });
            if (this.addSectionButton) {
                this.addSectionButton.disabled = Boolean(this.isDisabled);
            }
        }

        _updateField(field, value) {
            if (!this.songData || !field) {
                return;
            }

            if (field.startsWith('section:')) {
                this._updateSection(field.slice('section:'.length), value);
                return;
            }

            if (field === 'style') {
                const previousStyle = this.style;
                const nextStyle = String(value || '').trim().toLowerCase();
                this.style = VALID_STYLES.includes(nextStyle)
                    ? nextStyle
                    : DEFAULT_STYLE;
                this.songData.style = this.style;
                if (this.style !== previousStyle) {
                    this.options.font_size = styleDefaultFontSize(
                        this.style,
                        this.songData,
                        this.options.aspect_ratio
                    );
                    this._fontSizeIsGuess = this.style === 'audience';
                    if (this.fields.font_size) {
                        this.fields.font_size.value = String(this.options.font_size);
                    }
                }
            } else if (field === 'font_size') {
                const parsed = Number(value);
                const valid = Number.isFinite(parsed) && parsed > 0;
                this.options.font_size = valid
                    ? Math.min(MAX_FONT_SIZE, Math.max(MIN_FONT_SIZE, Math.round(parsed)))
                    : styleDefaultFontSize(
                        this.style,
                        this.songData,
                        this.options.aspect_ratio
                    );
                this._fontSizeIsGuess = !valid && this.style === 'audience';
            } else if (field === 'max_lines_per_slide') {
                if (String(value ?? '').trim() === '') {
                    return;
                }
                const previous = this.options.max_lines_per_slide;
                this.options.max_lines_per_slide = this._clampMaxLines(value);
                this._normalizeMaxLinesField();
                if (this.options.max_lines_per_slide !== previous) {
                    this._applyMaxLinesToSections();
                }
            } else if (field === 'show_metadata') {
                this.options[field] = Boolean(value);
            } else if (field === 'title') {
                const title = this._capitalizeWords(value);
                this.songData.title = title;
                const input = this.fields.title;
                if (input && input.value !== title) {
                    const start = input.selectionStart;
                    const end = input.selectionEnd;
                    input.value = title;
                    if (typeof start === 'number' && typeof input.setSelectionRange === 'function') {
                        input.setSelectionRange(start, end);
                    }
                }
            } else if (field === 'display_key') {
                const displayKey = String(value ?? '').trim();
                this.songData.display_key = displayKey || null;
                this._updateCapoFromKeys(displayKey, this.songData.target_key);
            } else if (field === 'target_key') {
                const targetKey = String(value ?? '').trim();
                this.songData.target_key = targetKey;
                this._updateCapoFromKeys(this.songData.display_key, targetKey);
            } else if (field === 'bpm') {
                this.songData.bpm = value === '' ? null : Number(value);
            } else if (field === 'copyright' || field === 'license_number') {
                this.songData[field] = String(value ?? '').trim() === '' ? null : value;
            } else {
                this.songData[field] = value;
            }
        }

        _resolveDisplayKey() {
            const unknown = new Set(['', 'unknown', 'none']);
            const direct = String(this.songData?.display_key ?? '').trim();
            if (!unknown.has(direct.toLowerCase())) {
                return direct;
            }
            const providedKey = String(this.songData?.key ?? '').trim();
            if (!unknown.has(providedKey.toLowerCase())) {
                return providedKey;
            }
            const targetKey = String(this.songData?.target_key ?? '').trim();
            if (!unknown.has(targetKey.toLowerCase())) {
                return targetKey;
            }
            return this._guessKeyFromSections() || '';
        }

        _guessKeyFromSections() {
            const sections = this.songData?.sections || {};
            const arrangement = Array.isArray(this.songData?.arrangement)
                ? this.songData.arrangement
                : [];
            const orderedNames = [];
            const seen = new Set();
            [...arrangement, ...Object.keys(sections)].forEach((name) => {
                if (!seen.has(name) && Object.prototype.hasOwnProperty.call(sections, name)) {
                    seen.add(name);
                    orderedNames.push(name);
                }
            });
            for (const name of orderedNames) {
                const lines = sections[name]?.lines || [];
                for (const line of lines) {
                    const chordValues = [];
                    if (Array.isArray(line?.chords)) {
                        line.chords.forEach((entry) => {
                            const chord = typeof entry === 'string' ? entry : entry?.chord;
                            if (chord) { chordValues.push(String(chord)); }
                        });
                    } else if (typeof line === 'string' || typeof line?.chordpro === 'string' || typeof line?.raw === 'string') {
                        const text = typeof line === 'string' ? line : (line.chordpro || line.raw);
                        const matches = [...text.matchAll(/\[([A-G][^\]]*)\]/g)];
                        matches.forEach((match) => chordValues.push(match[1]));
                    }
                    for (const chord of chordValues) {
                        const match = chord.trim().match(/^([A-G][b#]?)/);
                        if (match) {
                            return match[1];
                        }
                    }
                }
            }
            return '';
        }

        _updateCapoFromKeys(displayKey, targetKey) {
            const capo = this._computeCapo(displayKey, targetKey);
            this.songData.capo = capo || null;
            if (this.fields.capo) {
                this.fields.capo.value = capo;
            }
        }

        _computeCapo(displayKey, targetKey) {
            const source = String(displayKey ?? '').trim();
            const target = String(targetKey ?? '').trim();
            const keyPattern = /^[A-G][b#]?$/;
            if (!keyPattern.test(source) || !keyPattern.test(target)) {
                return '';
            }
            const scale = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
            const flats = { Db: 'C#', Eb: 'D#', Gb: 'F#', Ab: 'G#', Bb: 'A#' };
            const noteIndex = (note) => scale.indexOf(flats[note] || note);
            const sourceIndex = noteIndex(source);
            const targetIndex = noteIndex(target);
            if (sourceIndex < 0 || targetIndex < 0) {
                return '';
            }
            const shift = (targetIndex - sourceIndex + 12) % 12;
            return shift === 0 ? '' : String(shift);
        }

        _clampMaxLines(value) {
            const parsed = Number(value);
            if (!Number.isFinite(parsed) || parsed <= 0) {
                return DEFAULT_MAX_LINES;
            }
            return Math.min(MAX_MAX_LINES, Math.max(MIN_MAX_LINES, Math.round(parsed)));
        }

        _normalizeMaxLinesField() {
            const field = this.fields.max_lines_per_slide;
            if (!field) {
                return;
            }
            const raw = String(field.value ?? '').trim();
            const source = raw === '' ? this.options.max_lines_per_slide : raw;
            const previous = this.options.max_lines_per_slide;
            this.options.max_lines_per_slide = this._clampMaxLines(source);
            field.value = String(this.options.max_lines_per_slide);
            if (this.options.max_lines_per_slide !== previous) {
                this._applyMaxLinesToSections();
            }
        }

        _applyMaxLinesToSections() {
            const limit = this._clampMaxLines(this.options.max_lines_per_slide);
            const sections = this.songData?.sections || {};
            Object.entries(sections).forEach(([sectionName, section]) => {
                const textarea = this.sectionFields[sectionName];
                const lines = this._sectionToLines(section);
                const previousAuto = new Set(
                    this.autoBlankIndices[sectionName] || []
                );
                const manualLines = lines.filter(
                    (_, index) => !previousAuto.has(index)
                );
                const groups = [];
                let current = [];
                manualLines.forEach((line) => {
                    if (!String(line || '').trim()) {
                        if (current.length) {
                            groups.push(current);
                            current = [];
                        }
                        return;
                    }
                    current.push(line);
                });
                if (current.length) {
                    groups.push(current);
                }

                if (!groups.length) {
                    this.autoBlankIndices[sectionName] = [];
                    if (textarea) {
                        textarea.value = '';
                    }
                    return;
                }

                const result = [];
                const autoIndices = new Set();
                groups.forEach((group, groupIndex) => {
                    if (groupIndex > 0) {
                        result.push('');
                    }
                    group.forEach((line, lineIndex) => {
                        if (lineIndex > 0 && lineIndex % limit === 0) {
                            result.push('');
                            autoIndices.add(result.length - 1);
                        }
                        result.push(line);
                    });
                });

                this.autoBlankIndices[sectionName] = [...autoIndices];
                if (textarea) {
                    textarea.value = result.join('\n');
                }
                if (autoIndices.size || previousAuto.size) {
                    section.lines = result.map((line) => ({ chordpro: line }));
                }
            });
        }

        _sectionToLines(section) {
            return (section?.lines || []).map((line) => {
                if (typeof line === 'string') {
                    return line;
                }
                if (line.chordpro || line.raw) {
                    return line.chordpro || line.raw;
                }
                return this._lineToChordPro(line);
            });
        }

        _updateSection(sectionName, value) {
            const section = this.songData.sections?.[sectionName];
            if (!section) {
                return;
            }
            const previousLines = this._sectionToLines(section);
            const nextLines = String(value || '').split(/\r?\n/);
            this.autoBlankIndices[sectionName] = this._mapAutoBlankIndices(
                previousLines,
                nextLines,
                new Set(this.autoBlankIndices[sectionName] || [])
            );
            section.lines = nextLines.map((line) => ({ chordpro: line }));
        }

        _mapAutoBlankIndices(previousLines, nextLines, previousAuto) {
            if (!previousAuto.size) {
                return [];
            }
            const previousLength = previousLines.length;
            const nextLength = nextLines.length;
            let prefix = 0;
            while (
                prefix < previousLength &&
                prefix < nextLength &&
                previousLines[prefix] === nextLines[prefix]
            ) {
                prefix += 1;
            }
            let suffix = 0;
            while (
                suffix < previousLength - prefix &&
                suffix < nextLength - prefix &&
                previousLines[previousLength - 1 - suffix] ===
                    nextLines[nextLength - 1 - suffix]
            ) {
                suffix += 1;
            }
            const delta = nextLength - previousLength;
            const mapped = new Set();
            previousAuto.forEach((index) => {
                if (index < prefix) {
                    mapped.add(index);
                } else if (index >= previousLength - suffix) {
                    mapped.add(index + delta);
                }
            });
            return [...mapped]
                .filter((index) => nextLines[index] === '')
                .sort((a, b) => a - b);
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

        _controlValue(control) {
            if (control.type === 'checkbox') {
                return control.checked;
            }
            return control.value;
        }

        _sectionToChordPro(section) {
            return this._sectionToLines(section).join('\n');
        }

        _lineToChordPro(line) {
            const text = String(line?.text || '');
            const chords = Array.isArray(line?.chords) ? line.chords : [];
            const scriptures = Array.isArray(line?.scriptures) ? line.scriptures : [];
            const events = [];
            // Server positions count Unicode code points. Convert them to
            // JavaScript UTF-16 string offsets so emoji and other non-BMP
            // characters do not shift chord or highlight boundaries.
            const codePointOffsets = [0];
            for (const character of text) {
                codePointOffsets.push(
                    codePointOffsets[codePointOffsets.length - 1] + character.length,
                );
            }
            const codePointLength = codePointOffsets.length - 1;
            const clamp = (value) => {
                const position = Number(value);
                if (!Number.isFinite(position)) {
                    return 0;
                }
                return Math.max(0, Math.min(Math.trunc(position), codePointLength));
            };
            const toTextOffset = (value) => codePointOffsets[clamp(value)];

            chords.forEach((chordInfo, index) => {
                const chord = typeof chordInfo === 'string'
                    ? chordInfo
                    : (chordInfo?.chord || '');
                events.push({
                    position: toTextOffset(chordInfo?.position ?? 0),
                    priority: 1,
                    index,
                    marker: `[${chord}]`,
                });
            });

            const ranges = [];
            scriptures.forEach((span) => {
                const start = clamp(span?.start ?? 0);
                const end = clamp(span?.end ?? 0);
                if (end > start) {
                    ranges.push([start, end]);
                }
            });
            ranges.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
            const mergedRanges = [];
            ranges.forEach(([start, end]) => {
                const last = mergedRanges[mergedRanges.length - 1];
                if (last && start <= last[1]) {
                    last[1] = Math.max(last[1], end);
                } else {
                    mergedRanges.push([start, end]);
                }
            });
            mergedRanges.forEach(([start, end], index) => {
                events.push({
                    position: toTextOffset(end),
                    priority: 0,
                    index,
                    marker: '}}',
                });
                events.push({
                    position: toTextOffset(start),
                    priority: 2,
                    index,
                    marker: '{{',
                });
            });

            events.sort((a, b) => (
                a.position - b.position ||
                a.priority - b.priority ||
                a.index - b.index
            ));

            let result = '';
            let cursor = 0;
            events.forEach((event) => {
                if (event.position > cursor) {
                    result += text.slice(cursor, event.position);
                    cursor = event.position;
                }
                result += event.marker;
            });
            result += text.slice(cursor);
            return result;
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

        _setDisabled(disabled) {
            this.isDisabled = Boolean(disabled);
            [
                ...Object.values(this.fields),
                ...Object.values(this.sectionFields),
                ...Object.values(this.sectionNameInputs || {}),
                ...Object.values(this.sectionRenameButtons || {}),
            ].forEach((field) => {
                field.disabled = this.isDisabled;
            });
            this._updateSectionActionStates();
        }

        _setStatus(message, isError = false) {
            this.status.textContent = message;
            this.status.classList.toggle('is-error', isError);
        }

        _capitalizeWords(value) {
            return String(value ?? '').replace(
                /(^|\s)(\p{L})/gu,
                (_, space, letter) => space + letter.toUpperCase()
            );
        }

        _sectionTitle(text) {
            const heading = this.document.createElement('h3');
            heading.className = 'song-editor__section-title';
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
                throw new Error('SongEditor container not found');
            }
            return container;
        }

        _clone(value) {
            return JSON.parse(JSON.stringify(value));
        }
    }

    return SongEditor;
}));

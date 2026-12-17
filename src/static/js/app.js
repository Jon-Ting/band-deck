// Band-Deck — frontend
document.addEventListener('DOMContentLoaded', function() {
    const searchForm = document.getElementById('search-form');
    const searchButton = document.getElementById('search-button');
    const downloadButton = document.getElementById('download-button');
    const downloadFormatSelect = document.getElementById('download-format');
    const errorMessage = document.getElementById('error-message');
    const loadingIndicator = document.getElementById('loading');
    const arrangementEditorContainer = document.getElementById('arrangement-editor-container');
    const previewContainer = document.getElementById('preview-container');
    const saveSlideButton = document.getElementById('save-slide-button');
    const savedSlidesContainer = document.getElementById('saved-slides-container');
    const savedSlidesList = document.getElementById('saved-slides-list');
    const savedSlidesCount = document.getElementById('saved-slides-count');
    const savedSlidesToolbar = document.getElementById('saved-slides-toolbar');
    const savedPreviewDialog = document.getElementById('saved-slide-preview-dialog');
    const savedPreviewTitle = document.getElementById('saved-slide-preview-title');
    const savedPreviewStatus = document.getElementById('saved-slide-preview-status');
    const savedPreviewBody = document.getElementById('saved-slide-preview-body');
    const closeSavedPreviewButton = document.getElementById('close-saved-slide-preview');
    const selectAllSlides = document.getElementById('select-all-slides');
    const selectionStatus = document.getElementById('selection-status');
    const compileSlidesButton = document.getElementById('compile-slides-button');
    const loadingText = document.getElementById('loading-text');
    const actionStatus = document.getElementById('action-status');
    const errorMessageText = document.getElementById('error-message-text');
    const dismissErrorButton = document.getElementById('dismiss-error');
    const checksSummary = document.getElementById('checks-summary');
    const checksStatus = document.getElementById('checks-status');
    const dismissChecksButton = document.getElementById('dismiss-checks');
    const agentForm = document.getElementById('agent-form');
    const agentGoalInput = document.getElementById('agent-goal-input');
    const agentRunButton = document.getElementById('agent-run-button');
    const agentRunPanel = document.getElementById('agent-run-panel');
    const agentRunStatus = document.getElementById('agent-run-status');
    const agentRunMessage = document.getElementById('agent-run-message');
    const agentRunSteps = document.getElementById('agent-run-steps');
    const agentRunSources = document.getElementById('agent-run-sources');
    const agentRunSourcesList = document.getElementById('agent-run-sources-list');
    const agentRunRights = document.getElementById('agent-run-rights');
    const agentRunRightsList = document.getElementById('agent-run-rights-list');
    const agentRunReview = document.getElementById('agent-run-review');
    const agentRunReviewList = document.getElementById('agent-run-review-list');
    const agentRunFixes = document.getElementById('agent-run-fixes');
    const agentRunFixesList = document.getElementById('agent-run-fixes-list');
    const agentRunOutput = document.getElementById('agent-run-output');
    const agentRunOutputList = document.getElementById('agent-run-output-list');
    const agentApproveButton = document.getElementById('agent-approve-button');
    const agentPanel = document.getElementById('agent-panel');
    const aiStatusLink = document.getElementById('ai-status');
    const aiStatusLabel = document.getElementById('ai-status-label');
    const agentAiNote = document.getElementById('agent-ai-note');
    const agentAiNoteText = document.getElementById('agent-ai-note-text');
    const supportCard = document.getElementById('support-card');
    const supportButton = document.getElementById('support-button');
    const supportLink = document.getElementById('support-link');
    const supportCost = document.getElementById('support-cost');
    const supportCostNote = document.getElementById('support-cost-note');
    let supportConfig = null;
    const checks = {
        errors: {
            group: document.getElementById('checks-errors-group'),
            count: document.getElementById('checks-errors-count'),
            list: document.getElementById('checks-errors-list'),
        },
        warnings: {
            group: document.getElementById('checks-warnings-group'),
            count: document.getElementById('checks-warnings-count'),
            list: document.getElementById('checks-warnings-list'),
        },
        overflow: {
            group: document.getElementById('checks-overflow-group'),
            count: document.getElementById('checks-overflow-count'),
            list: document.getElementById('checks-overflow-list'),
        },
        licensing: {
            group: document.getElementById('checks-licensing-group'),
            count: document.getElementById('checks-licensing-count'),
            list: document.getElementById('checks-licensing-list'),
        },
        fix_notes: {
            group: document.getElementById('checks-fix-notes-group'),
            count: document.getElementById('checks-fix-notes-count'),
            list: document.getElementById('checks-fix-notes-list'),
        },
    };

    // The error notice stays until the user closes it or a new search starts.
    if (dismissErrorButton) {
        dismissErrorButton.addEventListener('click', hideError);
    }

    // The checks summary collapses to one panel. Hide dismisses it until the
    // next validation result arrives. New errors open it again.
    let checksDismissed = false;
    if (dismissChecksButton) {
        dismissChecksButton.addEventListener('click', () => {
            checksDismissed = true;
            if (checksSummary) { checksSummary.hidden = true; }
        });
    }

    // One checks summary covers errors, warnings, overflow and licensing.
    // Each group shows a count and opens on demand.
    function setCheckGroup(key, items) {
        const entry = checks[key];
        if (!entry || !entry.group || !entry.list || !entry.count) { return; }
        entry.count.textContent = String(items.length);
        entry.list.replaceChildren();
        items.forEach(item => {
            const li = document.createElement('li');
            li.textContent = typeof item === 'string'
                ? item
                : (item.message || JSON.stringify(item));
            entry.list.appendChild(li);
        });
        entry.group.hidden = items.length === 0;
    }

    function overflowText(entry) {
        const name = entry.section_name || 'Section';
        const est = entry.estimated_lines;
        const max = entry.max_lines;
        const suggestion = entry.suggestion || '';
        return `${name}: ${est} lines (max ${max}).${suggestion ? ' ' + suggestion : ''}`;
    }

    function renderValidationResult(result) {
        if (!result || typeof result !== 'object' || !checksSummary) { return; }

        const errors = Array.isArray(result.errors) ? result.errors : [];
        const warnings = Array.isArray(result.warnings) ? result.warnings : [];
        const overflow = Array.isArray(result.overflow) ? result.overflow : [];
        const licensing = Array.isArray(result.licensing_warnings) ? result.licensing_warnings : [];
        const fixNotes = Array.isArray(result.plain_fix_notes) && result.plain_fix_notes.length
            ? result.plain_fix_notes
            : (Array.isArray(result.fix_notes) ? result.fix_notes : []);

        setCheckGroup('errors', errors);
        setCheckGroup('warnings', warnings);
        setCheckGroup('overflow', overflow.map(overflowText));
        setCheckGroup('licensing', licensing);
        setCheckGroup('fix_notes', fixNotes);

        validationBlocked = errors.length > 0;
        updateActionControls();

        const total = errors.length + warnings.length + overflow.length + licensing.length;
        if (total === 0) {
            checksSummary.hidden = true;
            return;
        }

        // Errors always reopen the summary and the errors group.
        if (errors.length > 0) {
            checksDismissed = false;
            if (checks.errors.group) { checks.errors.group.open = true; }
        }

        checksStatus.textContent = errors.length > 0
            ? `${errors.length} error${errors.length === 1 ? '' : 's'} must be fixed before saving.`
            : `${total} item${total === 1 ? '' : 's'} to review.`;
        checksStatus.classList.toggle('is-error', errors.length > 0);
        checksSummary.classList.toggle('is-blocking', errors.length > 0);
        checksSummary.hidden = checksDismissed;
    }

    /**
     * Pop the structured validation warnings onto the live preview flow.
     * Returns a promise so the editor wait path can optionally await the
     * results before showing them.
     */
    async function refreshValidation(songData, style) {
        try {
            const response = await fetch('/api/validate', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    song: songData,
                    style: style || 'musician',
                    check_placeholders: false,
                }),
            });
            if (!response.ok) { return; }
            const result = await response.json();
            renderValidationResult(result);
            return result;
        } catch (err) {
            console.error('Validation refresh failed:', err);
            return null;
        }
    }
    
    // Track current song data
    let currentSongData = null;
    let slidePreview = null;
    let songEditor = null;
    let arrangementEditor = null;
    let previewReady = false;
    let validationBlocked = false;
    let savedSlidesCache = [];
    let compilingDeck = false;
    let savedSlidePreview = null;
    let savedPreviewRequestId = 0;
    function defaultFontSizeForStyle(style, song, aspectRatio) {
        if (
            typeof window !== 'undefined'
            && window.AudienceFont
            && typeof window.AudienceFont.defaultFontSizeForStyle === 'function'
        ) {
            return window.AudienceFont.defaultFontSizeForStyle(style, song, aspectRatio);
        }
        return style === 'audience' ? 60 : 28;
    }
    let currentStyle = 'musician';
    let currentDisplayOptions = {
        show_metadata: true,
        font_size: 28,
        max_lines_per_slide: 6,
    };
    let currentFontSizeIsGuess = false;
    const selectedSlideIds = new Set();

    // Keep the host page and the other editor in sync. Both editors clone
    // their copy of the song, so without this Save/Download and the next
    // edit could overwrite each other's changes.
    function syncSongData(source, song, style, displayOptions) {
        if (!song) { return; }
        const previousStyle = currentStyle;
        currentSongData = song;
        if (style) { currentStyle = style; }
        if (source === 'song' && displayOptions) {
            const previousFontSize = currentDisplayOptions.font_size;
            currentDisplayOptions = { ...currentDisplayOptions, ...displayOptions };
            if (songEditor && typeof songEditor.isFontSizeGuessed === 'function') {
                currentFontSizeIsGuess = songEditor.isFontSizeGuessed();
            } else if (currentStyle !== previousStyle) {
                currentFontSizeIsGuess = currentStyle === 'audience';
            } else if (
                Object.prototype.hasOwnProperty.call(displayOptions, 'font_size')
                && displayOptions.font_size !== previousFontSize
            ) {
                currentFontSizeIsGuess = false;
            }
            if (arrangementEditor && typeof arrangementEditor.setDisplayOptions === 'function') {
                arrangementEditor.setDisplayOptions(currentDisplayOptions);
            }
        }
        if (source !== 'song' && songEditor) {
            songEditor.setSongData(song);
        }
        if (source !== 'arrangement' && arrangementEditor) {
            arrangementEditor.setSongData(song);
        }
    }

    // Initialize SlidePreview and SongEditor components
    function initializeComponents() {
        if (!slidePreview) {
            slidePreview = new SlidePreview('html-slide-preview');
        }
        if (!songEditor) {
            songEditor = new SongEditor('song-editor', {
                preview: slidePreview,
                endpoint: '/api/regenerate',
                // The checks summary is the only place that shows warnings.
                showWarnings: false,
                previewOptions: currentDisplayOptions,
                onWarnings: (song, style) => refreshValidation(song, style),
                onChange: (song, style, displayOptions) =>
                    syncSongData('song', song, style, displayOptions),
            });
        }
        if (!arrangementEditor) {
            arrangementEditor = new ArrangementEditor('arrangement-editor', {
                preview: slidePreview,
                endpoint: '/api/regenerate',
                showWarnings: false,
                previewOptions: currentDisplayOptions,
                onWarnings: (song, style) => refreshValidation(song, style),
                onChange: (song, style) => syncSongData('arrangement', song, style),
            });
        }
    }

    // Show the donation appeal only when the server has a donation link.
    function applySupportStatus(status) {
        supportConfig = null;
        if (!status || !status.enabled || typeof status.url !== 'string') { return; }
        let donateUrl;
        try {
            donateUrl = new URL(status.url, window.location.origin);
        } catch (error) {
            return;
        }
        if (donateUrl.protocol !== 'http:' && donateUrl.protocol !== 'https:') { return; }

        const supportLabel = typeof status.button_label === 'string' && status.button_label.trim()
            ? status.button_label.trim()
            : 'Support Band-Deck';
        supportConfig = { url: donateUrl.href, label: supportLabel };

        if (supportButton) {
            supportButton.href = donateUrl.href;
            supportButton.textContent = supportLabel;
        }
        if (supportLink) {
            supportLink.href = donateUrl.href;
            supportLink.hidden = false;
        }
        if (supportCost && supportCostNote && typeof status.cost_note === 'string' && status.cost_note.trim()) {
            supportCostNote.textContent = status.cost_note.trim();
            supportCost.hidden = false;
        }
        if (supportCard) { supportCard.hidden = false; }
    }

    function loadSupportStatus() {
        if (!supportCard && !supportLink) { return; }
        fetch('/api/support')
            .then(response => (response.ok ? response.json() : null))
            .then(applySupportStatus)
            .catch(() => {});
    }

    // Load saved slides on page load
    loadSavedSlides();
    loadSupportStatus();

    // Handle download format selection
    if (downloadFormatSelect && downloadButton) {
        downloadFormatSelect.addEventListener('change', function() {
            const format = this.value;
            const formatLabels = {
                html: 'HTML slide deck',
                marp: 'Marp Markdown',
                yaml: 'YAML source',
                pdf: 'PDF',
                pptx: 'PowerPoint (PPTX)',
            };
            downloadButton.textContent = `Download ${formatLabels[format] || format.toUpperCase()}`;
        });
    }

    // Handle form submission
    searchForm.addEventListener('submit', function(e) {
        e.preventDefault();
        if (loadingIndicator && !loadingIndicator.hidden) { return; }
        
        // Get form values
        const songName = document.getElementById('song-name').value.trim();
        const artistName = document.getElementById('artist-name').value.trim();
        const key = document.getElementById('key').value.trim();
        
        if (!songName) {
            showError('Please enter a song name');
            return;
        }
        
        // Hide error message if previously shown
        hideError();
        checksDismissed = false;
        if (checksSummary) { checksSummary.hidden = true; }
        previewReady = false;
        validationBlocked = false;
        currentSongData = null;
        updateActionControls();
        
        // Hide preview if previously shown
        previewContainer.hidden = true;
        
        // Show loading indicator with the first step of the pipeline
        setLoadingMessage('Searching for your song...');
        loadingIndicator.hidden = false;
        
        // Disable search button during request
        searchButton.disabled = true;
        searchButton.textContent = 'Searching...';
        
        // Make API request to backend
        fetchSongData(songName, artistName, key);
    });
    
    // Handle download button click
    if (downloadButton) {
        downloadButton.addEventListener('click', async function() {
            if (!currentSongData) {
                showError('No song data available for download');
                return;
            }
            
            const format = downloadFormatSelect.value;
            
            // Show loading state
            downloadButton.disabled = true;
            const originalText = downloadButton.textContent;
            downloadButton.textContent = 'Generating...';
            
            // New format downloads (HTML, Marp, YAML, PDF)
            try {
                await downloadFormat(format);
            } finally {
                updateActionControls();
                downloadButton.textContent = originalText;
            }
        });
    }

    function setLoadingMessage(message) {
        if (loadingText) { loadingText.textContent = message; }
    }
    
    // Function to fetch song data from backend
    function fetchSongData(songName, artistName, key) {
        // Create query parameters
        const params = new URLSearchParams();
        params.append('song', songName);
        if (artistName) {
            params.append('artist', artistName);
        }
        if (key) {
            params.append('key', key);
        }
        
        // Make API request
        fetch(`/api/search?${params.toString()}`)
            .then(response => {
                if (!response.ok) {
                    if (response.status === 404) {
                        throw new Error('Song not found');
                    } else {
                        throw new Error('Server error');
                    }
                }
                return response.json();
            })
            .then(data => {
                // Store current song data. The search button stays disabled
                // until the deck finishes rendering so two searches cannot race.
                currentSongData = data;
                setLoadingMessage('Building the song structure...');
                
                // Display preview
                displayPreview(data);
            })
            .catch(error => {
                // Hide loading indicator
                loadingIndicator.hidden = true;
                
                // Enable search button
                searchButton.disabled = false;
                searchButton.textContent = 'Generate slides';
                
                // Show appropriate error message
                setActionsEnabled(false);
                if (error.message === 'Song not found') {
                    const artistPart = artistName ? ` by ${artistName}` : '';
                    showError(`We could not find "${songName}"${artistPart}. Check the spelling, or try another song.`);
                } else {
                    showError('Something went wrong. Please try again later.');
                }
                
                console.error('Error:', error);
            });
    }
    
    // Function to display preview with HTML slides and editor
    function displayPreview(data) {
        initializeComponents();

        // /api/search returns a search-result shape (raw title/artist/key/
        // content text) rather than the structured SongYAML that
        // /api/preview expects. Ask the backend to parse the raw content
        // into sections + arrangement via /api/generate_yaml, then hand the
        // resulting YAML off to the preview pipeline.
        fetch('/api/generate_yaml', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            // The raw /api/search payload already carries every field
            // /api/generate_yaml understands (``title``, ``artist``,
            // ``content``, ``original_key``, plus ``key`` for the
            // user-requested target). The endpoint's normalizer resolves
            // target_key with the precedence target_key → key → original_key,
            // so no field needs to be renamed or forwarded here.
            body: JSON.stringify(data),
        })
        .then(response => {
            if (!response.ok) {
                throw new Error('Failed to convert song data to structured YAML');
            }
            return response.json();
        })
        .then(result => {
            const yamlSongData = (result && result.yaml) || {};
            currentSongData = yamlSongData;
            setLoadingMessage('Rendering slides...');

            // Request preview generation from backend. The preview opens only
            // after it renders, so a new search never shows the old deck.
            generatePreview(yamlSongData);
        })
        .catch(error => {
            loadingIndicator.hidden = true;
            resetSearchButton();
            setActionsEnabled(false);
            console.error('Song YAML conversion failed:', error);
            showError('Failed to prepare song for preview: ' + error.message);
        });
    }

    function resetSearchButton() {
        if (!searchButton) { return; }
        searchButton.disabled = false;
        searchButton.textContent = 'Generate slides';
    }

    // Function to generate HTML preview via API
    function generatePreview(songData) {
        // Initialize components if not already done
        initializeComponents();
        
        if (currentStyle === 'audience' && currentFontSizeIsGuess) {
            currentDisplayOptions = {
                ...currentDisplayOptions,
                font_size: defaultFontSizeForStyle(
                    'audience',
                    songData,
                    currentDisplayOptions.aspect_ratio
                ),
            };
        }
        fetch('/api/preview', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                song: songData,
                style: currentStyle,
                options: currentDisplayOptions,
            }),
        })
        .then(response => {
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${response.statusText}`);
            }
            return response.json();
        })
        .then(result => {
            loadingIndicator.hidden = true;
            if (result.error) {
                resetSearchButton();
                setActionsEnabled(false);
                showError(result.error);
                return;
            }

            // Load HTML content into SlidePreview. Warnings stay in the checks
            // summary so they are not shown twice.
            if (result.html_content && slidePreview) {
                slidePreview.loadPreview(result.html_content, {
                    slideCount: result.slide_count,
                    warnings: [],
                });
            }

            // Set song data in SongEditor
            if (songEditor) {
                songEditor.setSongData(songData);
                if (typeof songEditor.setDisplayOptions === 'function') {
                    songEditor.setDisplayOptions(currentDisplayOptions, {
                        fontSizeIsGuess: currentFontSizeIsGuess,
                    });
                }
            }

            // Set song data in ArrangementEditor
            if (arrangementEditor) {
                arrangementEditor.setSongData(songData);
                if (typeof arrangementEditor.setDisplayOptions === 'function') {
                    arrangementEditor.setDisplayOptions(currentDisplayOptions);
                }
            }

            resetSearchButton();
            setActionsEnabled(true);
            previewContainer.hidden = false;
            if (arrangementEditorContainer) {
                arrangementEditorContainer.hidden = false;
            }
            previewContainer.scrollIntoView({ behavior: 'smooth', block: 'start' });
            // One summary covers warnings, overflow and licensing.
            refreshValidation(songData, currentStyle);
        })
        .catch(error => {
            loadingIndicator.hidden = true;
            resetSearchButton();
            console.error('Preview generation failed:', error);
            setActionsEnabled(false);
            showError('Failed to generate preview: ' + error.message);
        });
    }

    // Function to download specific format
    async function downloadFormat(format) {
        if (!currentSongData) {
            showError('No song data available');
            return;
        }

        let downloaded = false;
        try {
            if (format === 'yaml') {
                // Download YAML source from the current editor state.
                const yamlContent = convertToYAMLString(currentSongData);
                const blob = new Blob([yamlContent], { type: 'text/yaml' });
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `${currentSongData.title || 'song'}.yaml`;
                document.body.appendChild(a);
                a.click();
                document.body.removeChild(a);
                window.URL.revokeObjectURL(url);
                downloaded = true;
            } else if (format === 'html' || format === 'marp' || format === 'pdf' || format === 'pptx') {
                // Render server-side from the current editor state so the
                // file always matches the latest edits and display options.
                const response = await fetch(`/api/download/${format}`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        song: currentSongData,
                        style: currentStyle || 'musician',
                        options: currentDisplayOptions,
                    }),
                });

                if (!response.ok) {
                    let message = `Failed to generate ${format.toUpperCase()} file`;
                    try {
                        const body = await response.json();
                        if (body && body.error) { message = body.error; }
                    } catch (_) {
                        // Non-JSON error response; keep the generic message.
                    }
                    throw new Error(message);
                }

                // Download the file. The Marp markdown source uses
                // ``.md`` rather than ``.marp.md`` so the dropdown label
                // reads naturally when downloaded locally.
                const blob = await response.blob();
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                const extension = format === 'marp' ? 'md' : format;
                a.download = `${currentSongData.title || 'song'}.${extension}`;
                document.body.appendChild(a);
                a.click();
                document.body.removeChild(a);
                window.URL.revokeObjectURL(url);
                downloaded = true;
            } else {
                showError(`Download format "${format}" is not yet implemented.`);
            }
            if (downloaded) { showSupportReminder(); }
        } catch (error) {
            console.error('Download failed:', error);
            showError(`Failed to download ${format.toUpperCase()}: ${error.message}`);
        }
    }

    function filenameFromResponse(response, fallback) {
        const disposition = response.headers.get('Content-Disposition') || '';
        const utf8Match = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
        const plainMatch = /filename="?([^";]+)"?/i.exec(disposition);
        const rawName = (utf8Match && utf8Match[1]) || (plainMatch && plainMatch[1]);
        if (!rawName) { return fallback; }
        try {
            return decodeURIComponent(rawName);
        } catch (_) {
            return rawName;
        }
    }

    function saveBlob(blob, filename) {
        const url = window.URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        link.remove();
        window.URL.revokeObjectURL(url);
    }

    async function downloadUrlAsFile(href, fallbackName) {
        const response = await fetch(href);
        if (!response.ok) {
            let message = 'Failed to download the file.';
            try {
                const body = await response.json();
                if (body && body.error) { message = body.error; }
            } catch (_) {
                // Non-JSON error response; keep the generic message.
            }
            throw new Error(message);
        }
        const blob = await response.blob();
        saveBlob(blob, filenameFromResponse(response, fallbackName));
    }

    // Helper: convert song data to YAML string
    function convertToYAMLString(songData) {
        // Simple YAML serializer for song data
        let yaml = `title: ${songData.title || ''}\n`;
        if (songData.authors && songData.authors.length > 0) {
            yaml += 'authors:\n';
            songData.authors.forEach(author => {
                yaml += `  - ${author}\n`;
            });
        }
        if (songData.license_number) {
            yaml += `license_number: ${songData.license_number}\n`;
        } else if (songData.ccli_number) {
            yaml += `license_number: ${songData.ccli_number}\n`;
        }
        if (songData.copyright) {
            yaml += `copyright: "${songData.copyright}"\n`;
        }
        if (songData.original_key) {
            yaml += `original_key: ${songData.original_key}\n`;
        }
        if (songData.display_key) {
            yaml += `display_key: ${songData.display_key}\n`;
        }
        yaml += `target_key: ${songData.target_key || 'unknown'}\n`;
        if (songData.bpm) {
            yaml += `bpm: ${songData.bpm}\n`;
        }
        if (songData.time_signature) {
            yaml += `time_signature: ${songData.time_signature}\n`;
        }
        if (songData.capo) {
            yaml += `capo: ${songData.capo}\n`;
        }

        if (songData.arrangement && songData.arrangement.length > 0) {
            yaml += '\narrangement:\n';
            songData.arrangement.forEach(section => {
                yaml += `  - ${section}\n`;
            });
        }

        if (songData.section_repeats && Object.keys(songData.section_repeats).length > 0) {
            yaml += '\nsection_repeats:\n';
            Object.entries(songData.section_repeats).forEach(([section, count]) => {
                yaml += `  ${section}: ${count}\n`;
            });
        }

        if (songData.sections) {
            yaml += '\nsections:\n';
            Object.entries(songData.sections).forEach(([name, section]) => {
                yaml += `  ${name}:\n`;
                yaml += `    type: ${section.type || 'verse'}\n`;
                if (section.lines && section.lines.length > 0) {
                    yaml += '    lines:\n';
                    section.lines.forEach(line => {
                        const chordpro = line.chordpro || line.raw || '';
                        yaml += `      - chordpro: "${chordpro.replace(/"/g, '\\"')}"\n`;
                    });
                }
            });
        }

        if (songData.practice_notes) {
            yaml += '\npractice_notes:\n';
            Object.entries(songData.practice_notes).forEach(([key, notes]) => {
                if (Array.isArray(notes) && notes.length > 0) {
                    yaml += `  ${key}:\n`;
                    notes.forEach(note => {
                        yaml += `    - "${note.replace(/"/g, '\\"')}"\n`;
                    });
                }
            });
        }

        return yaml;
    }
    
    // Function to show error message
    function showError(message) {
        errorMessageText.textContent = message;
        errorMessage.hidden = false;
        errorMessage.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }

    function hideError() {
        if (errorMessage) { errorMessage.hidden = true; }
    }

    // Download and Save stay locked until a deck exists and validation has
    // no blocking errors.
    function setActionsEnabled(enabled) {
        previewReady = Boolean(enabled);
        updateActionControls();
    }

    function updateActionControls() {
        const blocked = previewReady && validationBlocked;
        const enabled = previewReady && !validationBlocked;
        if (downloadButton) { downloadButton.disabled = !enabled; }
        if (saveSlideButton) { saveSlideButton.disabled = !enabled; }
        if (actionStatus) {
            if (blocked) {
                actionStatus.textContent = 'Fix the errors in Checks before you download or save.';
                actionStatus.hidden = false;
            } else {
                actionStatus.textContent = '';
                actionStatus.hidden = true;
            }
        }
    }

    // Save Slide button handler
    if (saveSlideButton) {
        saveSlideButton.addEventListener('click', function() {
            if (!currentSongData) {
                showError('No song data available to save');
                return;
            }
            hideError();
            const saveButtonText = saveSlideButton.textContent;
            saveSlideButton.disabled = true;
            saveSlideButton.textContent = 'Saving...';
            const savePayload = {
                ...currentSongData,
                // /api/save_slide reads the display metadata from these keys,
                // while generated SongYAML stores them as title/authors/target_key.
                search_name: currentSongData.title || currentSongData.search_name || '',
                artist: currentSongData.artist
                    || (Array.isArray(currentSongData.authors) ? currentSongData.authors.join(', ') : ''),
                key: currentSongData.key || currentSongData.target_key || 'unknown',
                style: currentStyle || 'musician',
                display_options: { ...currentDisplayOptions },
            };
            fetch('/api/save_slide', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(savePayload)
            })
            .then(async response => {
                const data = await response.json();
                if (!response.ok || data.error) {
                    throw new Error(data.error || 'Failed to save slide.');
                }
                return data;
            })
            .then(() => {
                showSuccess('Slide saved to your library.');
                showSupportReminder();
                loadSavedSlides();
            })
            .catch(error => showError(error.message || 'Failed to save slide.'))
            .finally(() => {
                saveSlideButton.textContent = saveButtonText;
                updateActionControls();
            });
        });
    }

    // The "Download All" PowerPoint button was removed when PPTX export was
    // deprecated; multi-slide decks are now produced through the HTML compile
    // pipeline (/api/compile).

    // Load and render saved slides
    function loadSavedSlides() {
        fetch('/api/saved_slides')
            .then(response => {
                if (!response.ok) {
                    throw new Error('Failed to load saved slides');
                }
                return response.json();
            })
            .then(data => renderSavedSlides(Array.isArray(data) ? data : []))
            .catch(() => {
                if (!savedSlidesList) { return; }
                const message = document.createElement('p');
                message.className = 'saved-slides__empty';
                message.textContent = 'Could not load saved slides. Reload the page to try again.';
                savedSlidesList.replaceChildren(message);
            });
    }

    function openSavedSlidePreview(slideId, title) {
        if (!savedPreviewDialog) { return; }
        const requestId = ++savedPreviewRequestId;

        if (savedPreviewTitle) {
            savedPreviewTitle.textContent = title || 'Saved slide preview';
        }
        if (savedPreviewStatus) {
            savedPreviewStatus.textContent = 'Loading preview...';
            savedPreviewStatus.classList.remove('is-error');
            savedPreviewStatus.hidden = false;
        }
        if (savedPreviewBody) { savedPreviewBody.hidden = true; }

        if (typeof savedPreviewDialog.showModal === 'function') {
            if (!savedPreviewDialog.open) { savedPreviewDialog.showModal(); }
        } else {
            savedPreviewDialog.setAttribute('open', '');
        }

        fetch(`/api/saved_slide/${encodeURIComponent(slideId)}/preview`)
            .then(async response => {
                let data = null;
                try {
                    data = await response.json();
                } catch (_) {
                    data = null;
                }
                return { ok: response.ok, data };
            })
            .then(({ ok, data }) => {
                if (requestId !== savedPreviewRequestId) { return; }
                if (!ok || !data || data.error || !data.html_content) {
                    throw new Error((data && data.error) || 'Failed to load preview.');
                }
                if (savedPreviewBody) { savedPreviewBody.hidden = false; }
                if (savedPreviewStatus) {
                    savedPreviewStatus.hidden = true;
                    savedPreviewStatus.textContent = '';
                }
                if (!savedSlidePreview) {
                    savedSlidePreview = new SlidePreview('saved-slide-preview-body');
                }
                savedSlidePreview.loadHtml(data.html_content, {
                    slideCount: data.slide_count,
                    warnings: Array.isArray(data.warnings) ? data.warnings : [],
                });
            })
            .catch(error => {
                if (requestId !== savedPreviewRequestId) { return; }
                if (savedPreviewBody) { savedPreviewBody.hidden = true; }
                if (savedPreviewStatus) {
                    savedPreviewStatus.textContent = error.message || 'Failed to load preview.';
                    savedPreviewStatus.classList.add('is-error');
                    savedPreviewStatus.hidden = false;
                }
            });
    }

    function closeSavedSlidePreview() {
        if (!savedPreviewDialog) { return; }
        if (typeof savedPreviewDialog.close === 'function') {
            if (savedPreviewDialog.open) { savedPreviewDialog.close(); }
        } else {
            savedPreviewDialog.removeAttribute('open');
        }
    }

    if (closeSavedPreviewButton) {
        closeSavedPreviewButton.addEventListener('click', closeSavedSlidePreview);
    }
    if (savedPreviewDialog) {
        savedPreviewDialog.addEventListener('close', () => {
            savedPreviewRequestId += 1;
            if (savedSlidePreview && savedSlidePreview.fullscreenMode) {
                savedSlidePreview.toggleFullscreen(false).catch(() => {});
            }
        });
    }

    function formatSavedDate(iso) {
        if (!iso) { return ''; }
        const date = new Date(iso);
        if (Number.isNaN(date.getTime())) { return ''; }
        return date.toLocaleDateString(undefined, {
            year: 'numeric',
            month: 'short',
            day: 'numeric',
        });
    }

    function updateSavedSelectionUI() {
        const knownIds = new Set(savedSlidesCache.map(slide => slide.id));
        [...selectedSlideIds].forEach(id => {
            if (!knownIds.has(id)) { selectedSlideIds.delete(id); }
        });
        const total = savedSlidesCache.length;
        const selected = selectedSlideIds.size;

        if (savedSlidesCount) {
            savedSlidesCount.textContent = String(total);
            savedSlidesCount.hidden = total === 0;
        }
        if (savedSlidesToolbar) {
            savedSlidesToolbar.hidden = total === 0;
        }
        if (selectionStatus) {
            selectionStatus.textContent = `${selected} selected`;
        }
        if (selectAllSlides) {
            selectAllSlides.disabled = total === 0;
            selectAllSlides.checked = total > 0 && selected === total;
            selectAllSlides.indeterminate = selected > 0 && selected < total;
        }
        if (compileSlidesButton) {
            compileSlidesButton.disabled = compilingDeck || selected === 0;
            if (compilingDeck) {
                compileSlidesButton.textContent = 'Compiling deck...';
            } else if (selected > 0) {
                compileSlidesButton.textContent = `Compile ${selected} slide${selected === 1 ? '' : 's'} into one deck`;
            } else {
                compileSlidesButton.textContent = 'Compile selected deck';
            }
            compileSlidesButton.title = 'Slides are combined in the order shown (newest first).';
        }
    }

    function renderSavedSlides(slides) {
        if (!savedSlidesList) { return; }
        const sorted = [...slides].sort((a, b) => {
            const timeA = Date.parse(a.created_at || '') || 0;
            const timeB = Date.parse(b.created_at || '') || 0;
            return timeB - timeA;
        });
        savedSlidesCache = sorted;
        updateSavedSelectionUI();

        if (!sorted.length) {
            const empty = document.createElement('p');
            empty.className = 'saved-slides__empty';
            empty.textContent = 'No saved slides yet. Generate a song, then select Save slide to keep it here.';
            savedSlidesList.replaceChildren(empty);
            return;
        }

        const formatLabels = {
            html: 'HTML',
            marp: 'Marp',
            yaml: 'YAML',
            pptx: 'PPTX',
            pdf: 'PDF',
        };
        const list = document.createElement('ul');
        list.className = 'saved-slides-list';

        sorted.forEach(slide => {
            const slideId = String(slide.id || '');
            const title = slide.title || 'Untitled';
            const card = document.createElement('li');
            card.className = 'saved-slide-card';
            card.dataset.id = slideId;

            const checkLabel = document.createElement('label');
            checkLabel.className = 'saved-slide-card__check';
            const checkbox = document.createElement('input');
            checkbox.type = 'checkbox';
            checkbox.className = 'select-saved-slide';
            checkbox.checked = selectedSlideIds.has(slideId);
            checkbox.setAttribute('aria-label', `Select ${title} for the combined deck`);
            checkbox.addEventListener('change', () => {
                if (checkbox.checked) {
                    selectedSlideIds.add(slideId);
                } else {
                    selectedSlideIds.delete(slideId);
                }
                updateSavedSelectionUI();
            });
            checkLabel.appendChild(checkbox);
            card.appendChild(checkLabel);

            const info = document.createElement('div');
            info.className = 'saved-slide-card__info';
            const heading = document.createElement('h3');
            heading.className = 'saved-slide-card__title';
            heading.textContent = title;
            const meta = document.createElement('p');
            meta.className = 'saved-slide-card__meta';
            const metaParts = [];
            if (slide.artist) { metaParts.push(slide.artist); }
            if (slide.key) { metaParts.push(`Key: ${slide.key}`); }
            const savedDate = formatSavedDate(slide.created_at);
            if (savedDate) { metaParts.push(`Saved ${savedDate}`); }
            meta.textContent = metaParts.length ? metaParts.join(' · ') : 'No extra details';
            info.append(heading, meta);
            card.appendChild(info);

            const actions = document.createElement('div');
            actions.className = 'saved-slide-card__actions';

            const previewBtn = document.createElement('button');
            previewBtn.type = 'button';
            previewBtn.className = 'preview-saved-slide';
            previewBtn.textContent = 'Preview';
            previewBtn.dataset.id = slideId;
            previewBtn.setAttribute('aria-label', `Preview ${title}`);
            previewBtn.addEventListener('click', () => openSavedSlidePreview(slideId, title));

            const formatSelect = document.createElement('select');
            formatSelect.className = 'download-saved-slide-format';
            formatSelect.setAttribute('aria-label', `Download format for ${title}`);
            const availableFormats = Object.keys(slide.filenames || {});
            (availableFormats.length ? availableFormats : ['html']).forEach(fmt => {
                const option = document.createElement('option');
                option.value = fmt;
                option.textContent = formatLabels[fmt] || String(fmt).toUpperCase();
                formatSelect.appendChild(option);
            });

            const downloadBtn = document.createElement('button');
            downloadBtn.type = 'button';
            downloadBtn.className = 'download-saved-slide';
            downloadBtn.textContent = 'Download';
            downloadBtn.dataset.id = slideId;
            downloadBtn.addEventListener('click', async () => {
                const format = formatSelect.value || 'html';
                const extension = format === 'marp' ? 'marp.md' : format;
                downloadBtn.disabled = true;
                try {
                    await downloadUrlAsFile(
                        `/api/saved_slide/${encodeURIComponent(slideId)}/download/${encodeURIComponent(format)}`,
                        `${title}.${extension}`
                    );
                    showSupportReminder();
                } catch (error) {
                    showError(error.message || 'Failed to download the saved slide.');
                } finally {
                    downloadBtn.disabled = false;
                }
            });

            const deleteBtn = document.createElement('button');
            deleteBtn.type = 'button';
            deleteBtn.className = 'delete-saved-slide';
            deleteBtn.textContent = 'Delete';
            deleteBtn.dataset.id = slideId;
            deleteBtn.addEventListener('click', () => {
                const confirmed = typeof window.confirm === 'function'
                    ? window.confirm(`Delete "${title}"? This cannot be undone.`)
                    : true;
                if (!confirmed) { return; }
                deleteBtn.disabled = true;
                fetch(`/api/saved_slide/${encodeURIComponent(slideId)}`, { method: 'DELETE' })
                    .then(response => response.json().then(data => ({ ok: response.ok, data })))
                    .then(({ ok, data }) => {
                        if (ok && data.success) {
                            selectedSlideIds.delete(slideId);
                            showSuccess('Slide deleted.');
                            loadSavedSlides();
                        } else {
                            deleteBtn.disabled = false;
                            showError(data.error || 'Failed to delete slide.');
                        }
                    })
                    .catch(() => {
                        deleteBtn.disabled = false;
                        showError('Failed to delete slide.');
                    });
            });

            actions.append(previewBtn, formatSelect, downloadBtn, deleteBtn);
            card.appendChild(actions);
            list.appendChild(card);
        });

        savedSlidesList.replaceChildren(list);
    }

    if (selectAllSlides) {
        selectAllSlides.addEventListener('change', () => {
            if (selectAllSlides.checked) {
                savedSlidesCache.forEach(slide => selectedSlideIds.add(slide.id));
            } else {
                selectedSlideIds.clear();
            }
            renderSavedSlides(savedSlidesCache);
        });
    }

    if (compileSlidesButton) {
        compileSlidesButton.addEventListener('click', async () => {
            if (compilingDeck) { return; }
            const orderedIds = savedSlidesCache
                .filter(slide => selectedSlideIds.has(slide.id))
                .map(slide => slide.id);
            if (!orderedIds.length) { return; }

            compilingDeck = true;
            updateSavedSelectionUI();
            try {
                const response = await fetch('/api/compile', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ slide_ids: orderedIds }),
                });
                if (!response.ok) {
                    let message = 'Failed to build the combined deck.';
                    try {
                        const errorBody = await response.json();
                        if (errorBody && errorBody.error) { message = errorBody.error; }
                    } catch (_) {
                        // The response was not JSON; keep the generic message.
                    }
                    throw new Error(message);
                }
                const blob = await response.blob();
                const url = window.URL.createObjectURL(blob);
                const link = document.createElement('a');
                link.href = url;
                link.download = 'Compiled_Slide_Deck.html';
                document.body.appendChild(link);
                link.click();
                link.remove();
                window.URL.revokeObjectURL(url);
                showSuccess(`Combined deck downloaded (${orderedIds.length} slide${orderedIds.length === 1 ? '' : 's'}).`);
                showSupportReminder();
            } catch (error) {
                showError(error.message || 'Failed to build the combined deck.');
            } finally {
                compilingDeck = false;
                updateSavedSelectionUI();
            }
        });
    }

    const AI_STATUS_LABELS = {
        ready: 'AI: on',
        mode_off: 'AI: off',
        provider_not_configured: 'AI: off',
    };
    const AI_OFF_REASONS = new Set(['mode_off', 'provider_not_configured']);
    const AI_STATUS_UNKNOWN = {
        label: 'AI: unknown',
        message: 'AI status is unknown. The app could not check whether AI is available. It still uses built-in steps for goals.',
    };

    function renderAiStatus(status) {
        let key = 'unknown';
        if (status && status.available === true && status.reason === 'ready') {
            key = 'ready';
        } else if (status && status.available === false && AI_OFF_REASONS.has(status.reason)) {
            key = status.reason;
        }
        const known = key !== 'unknown';
        const label = known ? AI_STATUS_LABELS[key] : AI_STATUS_UNKNOWN.label;
        const message = known && typeof status.message === 'string' && status.message
            ? status.message
            : AI_STATUS_UNKNOWN.message;
        const state = key === 'ready' ? 'on' : (known ? 'off' : 'unknown');
        if (aiStatusLink) {
            aiStatusLink.dataset.state = state;
            aiStatusLink.title = 'Open Plan with a goal to see AI status details.';
            aiStatusLink.setAttribute('aria-label', `${label}. Open Plan with a goal to see details.`);
        }
        if (aiStatusLabel) { aiStatusLabel.textContent = label; }
        if (agentAiNote) { agentAiNote.dataset.state = state; }
        if (agentAiNoteText) { agentAiNoteText.textContent = message; }
    }

    function loadAiStatus() {
        fetch('/api/ai/status')
            .then(response => {
                if (!response.ok) {
                    throw new Error('Failed to check AI status');
                }
                return response.json();
            })
            .then(renderAiStatus)
            .catch(error => {
                console.error('AI status check failed:', error);
                renderAiStatus(null);
            });
    }

    if (aiStatusLink && agentPanel) {
        aiStatusLink.addEventListener('click', () => {
            agentPanel.open = true;
        });
    }

    loadAiStatus();

    function agentSourceLabel(source) {
        const labels = {
            'deterministic': 'Deterministic',
            'deterministic-fallback': 'Fallback (deterministic)',
            'ai-assist': 'AI assist',
        };
        return labels[source] || source || 'Deterministic';
    }

    function agentStatusLabel(status) {
        const labels = {
            'planned': 'Plan ready',
            'running': 'Running...',
            'awaiting_approval': 'Ready to review',
            'needs_review': 'Needs review',
            'needs_input': 'More information needed',
            'failed': 'Could not finish',
            'completed': 'Done',
        };
        return labels[status] || String(status || 'unknown').replace(/_/g, ' ');
    }

    function appendTextItem(list, text) {
        const li = document.createElement('li');
        li.textContent = text;
        list.appendChild(li);
    }

    function appendDownloadItem(list, href, text, fallbackName = 'download') {
        const li = document.createElement('li');
        const link = document.createElement('a');
        link.href = href;
        link.textContent = text;
        link.setAttribute('download', '');
        link.addEventListener('click', async (event) => {
            event.preventDefault();
            try {
                await downloadUrlAsFile(href, fallbackName);
                showSupportReminder();
            } catch (error) {
                showError(error.message || 'Failed to download the file.');
            }
        });
        li.appendChild(link);
        list.appendChild(li);
    }

    function renderAgentRun(payload) {
        if (!agentRunPanel || !payload) { return; }
        agentRunPanel.hidden = false;

        if (agentRunStatus) {
            agentRunStatus.textContent = agentStatusLabel(payload.status);
        }

        if (agentRunMessage) {
            const messages = [];
            if (payload.error) { messages.push(payload.error); }
            if (payload.fallback_reason) { messages.push(payload.fallback_reason); }
            if (Array.isArray(payload.questions)) {
                payload.questions.forEach(question => {
                    if (question && question.question) { messages.push(question.question); }
                });
            }
            if (messages.length) {
                agentRunMessage.textContent = messages.join(' ');
                agentRunMessage.classList.toggle('is-error', payload.status === 'failed');
                agentRunMessage.hidden = false;
            } else {
                agentRunMessage.hidden = true;
                agentRunMessage.textContent = '';
            }
        }

        if (agentRunSteps) {
            agentRunSteps.replaceChildren();
            (payload.steps || []).forEach(step => {
                const li = document.createElement('li');
                li.className = 'agent-step';
                const head = document.createElement('div');
                head.className = 'agent-step__head';
                const name = document.createElement('strong');
                name.textContent = step.skill || 'step';
                const status = document.createElement('span');
                status.className = `agent-badge agent-badge--${step.status || 'planned'}`;
                status.textContent = String(step.status || 'planned').replace(/_/g, ' ');
                head.append(name, status);
                li.appendChild(head);

                const sourceValue = (step.result && step.result.source) || step.source || 'deterministic';
                const source = document.createElement('span');
                source.className = `agent-source agent-source--${sourceValue}`;
                source.textContent = agentSourceLabel(sourceValue);
                li.appendChild(source);

                if (step.reason) {
                    const reason = document.createElement('p');
                    reason.className = 'agent-step__reason';
                    reason.textContent = step.reason;
                    li.appendChild(reason);
                }
                if (step.status === 'failed' && step.result && step.result.error) {
                    const error = document.createElement('p');
                    error.className = 'agent-step__reason';
                    error.textContent = step.result.error;
                    li.appendChild(error);
                }
                agentRunSteps.appendChild(li);
            });
        }

        const artefacts = payload.artefacts || {};
        if (agentRunSources && agentRunSourcesList) {
            agentRunSourcesList.replaceChildren();
            const sourceTexts = [];
            const sources = artefacts.sources || {};
            Object.values(sources).forEach(records => {
                if (!Array.isArray(records)) { return; }
                records.forEach(record => {
                    if (typeof record === 'string' && record) {
                        sourceTexts.push(record);
                    } else if (record && record.label) {
                        sourceTexts.push(record.url ? `${record.label}: ${record.url}` : record.label);
                    }
                });
            });
            [...new Set(sourceTexts)].forEach(text => appendTextItem(agentRunSourcesList, text));
            agentRunSources.hidden = sourceTexts.length === 0;
        }

        if (agentRunRights && agentRunRightsList) {
            AgentPanel.renderRightsPanel(agentRunRights, agentRunRightsList, artefacts, document);
        }

        if (agentRunReview && agentRunReviewList) {
            agentRunReviewList.replaceChildren();
            const reviewItems = Array.isArray(artefacts.review_items)
                ? artefacts.review_items
                : (artefacts.validation && artefacts.validation.review_items) || [];
            reviewItems.forEach(item => appendTextItem(agentRunReviewList, String(item)));
            agentRunReview.hidden = reviewItems.length === 0;
        }

        if (agentRunFixes && agentRunFixesList) {
            agentRunFixesList.replaceChildren();
            const fixes = Array.isArray(artefacts.fixes) ? artefacts.fixes : [];
            fixes.forEach(fix => {
                if (fix && fix.description) {
                    appendTextItem(agentRunFixesList, String(fix.description));
                }
            });
            agentRunFixes.hidden = fixes.length === 0;
        }

        if (agentRunOutput && agentRunOutputList) {
            agentRunOutputList.replaceChildren();
            const setlist = Array.isArray(artefacts.setlist) ? artefacts.setlist : [];
            setlist.forEach(entry => {
                if (!entry) { return; }
                const parts = [];
                if (entry.title) { parts.push(String(entry.title)); }
                if (entry.artist) { parts.push(String(entry.artist)); }
                if (entry.key) { parts.push(String(entry.key)); }
                appendTextItem(agentRunOutputList, parts.join(' - '));
            });
            const runId = payload.run_id || lastAgentRunId;
            if (artefacts.compiled_path && runId) {
                appendDownloadItem(
                    agentRunOutputList,
                    `/api/agent/runs/${encodeURIComponent(runId)}/compiled`,
                    'Download compiled deck',
                    'Compiled_Slide_Deck.html'
                );
            }
            if (artefacts.export_path && runId) {
                appendDownloadItem(
                    agentRunOutputList,
                    `/api/agent/runs/${encodeURIComponent(runId)}/export`,
                    'Download rights review file',
                    'rights-review.json'
                );
            }
            agentRunOutput.hidden = setlist.length === 0 && !artefacts.compiled_path && !artefacts.export_path;
        }

        lastAgentRunId = payload.run_id || null;
        if (agentApproveButton) {
            const pendingStep = (payload.steps || []).find(step => step.step_id === payload.pending_step);
            const canApprove = payload.status === 'awaiting_approval' && Boolean(lastAgentRunId);
            const approveLabels = {
                'library-store': 'Approve and save',
                'deck-fix': 'Approve and apply fixes',
                'setlist-compile': 'Approve and compile',
                'rights-review': 'Approve and export',
            };
            agentApproveButton.hidden = !canApprove;
            agentApproveButton.disabled = false;
            agentApproveButton.textContent = (pendingStep && approveLabels[pendingStep.skill]) || 'Approve and continue';
        }

        if (artefacts.song_yaml && artefacts.html_content &&
            (payload.status === 'awaiting_approval' || payload.status === 'needs_review' || payload.status === 'completed')) {
            initializeComponents();
            currentSongData = artefacts.song_yaml;
            const runStyle = artefacts.style
                || (artefacts.validation && artefacts.validation.style)
                || artefacts.song_yaml.style;
            if (runStyle) {
                const nextStyle = String(runStyle).trim().toLowerCase();
                currentStyle = nextStyle === 'audience' ? 'audience' : 'musician';
                currentSongData.style = currentStyle;
                currentDisplayOptions = {
                    ...currentDisplayOptions,
                    font_size: defaultFontSizeForStyle(
                        currentStyle,
                        artefacts.song_yaml,
                        currentDisplayOptions.aspect_ratio
                    ),
                };
                currentFontSizeIsGuess = currentStyle === 'audience';
            }
            if (slidePreview) {
                slidePreview.loadPreview(artefacts.html_content, {
                    slideCount: artefacts.slide_count,
                    warnings: [],
                });
            }
            if (songEditor) {
                songEditor.setSongData(artefacts.song_yaml);
                if (typeof songEditor.setDisplayOptions === 'function') {
                    songEditor.setDisplayOptions(currentDisplayOptions, {
                        fontSizeIsGuess: currentFontSizeIsGuess,
                    });
                }
            }

            if (arrangementEditor) {
                arrangementEditor.setSongData(artefacts.song_yaml);
                if (typeof arrangementEditor.setDisplayOptions === 'function') {
                    arrangementEditor.setDisplayOptions(currentDisplayOptions);
                }
            }
            previewContainer.hidden = false;
            if (arrangementEditorContainer) { arrangementEditorContainer.hidden = false; }
            validationBlocked = false;
            setActionsEnabled(payload.status === 'awaiting_approval' || payload.status === 'completed');
            if (artefacts.validation) { renderValidationResult(artefacts.validation); }
            previewContainer.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
    }

    let lastAgentRunId = null;

    if (agentApproveButton) {
        agentApproveButton.addEventListener('click', async function() {
            if (!lastAgentRunId) { return; }
            agentApproveButton.disabled = true;
            try {
                const response = await fetch(`/api/agent/runs/${encodeURIComponent(lastAgentRunId)}/approve`, {
                    method: 'POST',
                });
                const payload = await response.json();
                if (!response.ok || payload.error) {
                    throw new Error(payload.error || `HTTP ${response.status}`);
                }
                renderAgentRun(payload);
                if (payload.artefacts && payload.artefacts.saved_slide) {
                    showSuccess('The deck was saved to your library.');
                    showSupportReminder();
                    loadSavedSlides();
                } else if (payload.artefacts && payload.artefacts.compiled_path) {
                    showSuccess('The setlist deck is ready to download.');
                } else if (payload.artefacts && payload.artefacts.export_path) {
                    showSuccess('The rights review file is ready to download.');
                }
            } catch (error) {
                console.error('Agent approval failed:', error);
                showError(`Failed to approve the action: ${error.message}`);
                agentApproveButton.disabled = false;
            }
        });
    }

    if (agentForm) {
        agentForm.addEventListener('submit', async function(event) {
            event.preventDefault();
            const goalText = agentGoalInput ? agentGoalInput.value.trim() : '';
            if (!goalText) {
                showError('Please enter a goal');
                return;
            }
            hideError();
            if (agentRunPanel) {
                agentRunPanel.hidden = false;
                if (agentRunStatus) { agentRunStatus.textContent = 'running...'; }
                if (agentRunMessage) { agentRunMessage.hidden = true; }
                if (agentRunSteps) { agentRunSteps.replaceChildren(); }
                if (agentRunSources) { agentRunSources.hidden = true; }
                if (agentRunRights) { agentRunRights.hidden = true; }
                if (agentRunReview) { agentRunReview.hidden = true; }
                if (agentRunOutput) { agentRunOutput.hidden = true; }
            }
            if (agentRunButton) {
                agentRunButton.disabled = true;
                agentRunButton.textContent = 'Running...';
            }
            try {
                if (AgentPanel.isFixGoal(goalText) && !currentSongData) {
                    throw new Error('Open a deck first, then ask to fix it.');
                }
                const runBody = AgentPanel.buildRunRequest(goalText, {
                    song: currentSongData,
                    style: currentStyle,
                });
                const response = await fetch('/api/agent/runs', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(runBody),
                });
                if (!response.ok) {
                    throw new Error(`HTTP ${response.status}`);
                }
                const payload = await response.json();
                renderAgentRun(payload);
            } catch (error) {
                console.error('Agent run failed:', error);
                showError(`Failed to run goal: ${error.message}`);
                if (agentRunStatus) {
                    agentRunStatus.textContent = 'failed';
                }
            } finally {
                if (agentRunButton) {
                    agentRunButton.disabled = false;
                    agentRunButton.textContent = 'Run goal';
                }
            }
        });
    }

    // Toast notifications stay visible wherever the user is scrolled.
    function showToast(message, variant = 'info', options = {}) {
        const region = document.getElementById('toast-region');
        if (!region) { return; }
        if (options.id && region.querySelector(`[data-toast-id="${options.id}"]`)) { return; }
        const toast = document.createElement('div');
        toast.className = `toast toast--${variant}`;
        if (options.id) { toast.dataset.toastId = options.id; }
        const text = document.createElement('span');
        text.className = 'toast__text';
        text.textContent = message;
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'toast__close';
        close.setAttribute('aria-label', 'Dismiss notification');
        close.textContent = '×';
        const remove = () => {
            if (toast.parentNode === region) { region.removeChild(toast); }
        };
        close.addEventListener('click', remove);
        toast.appendChild(text);
        if (options.link && typeof options.link.href === 'string' && options.link.href) {
            const link = document.createElement('a');
            link.className = 'toast__link';
            link.href = options.link.href;
            link.target = '_blank';
            link.rel = 'noopener noreferrer';
            link.textContent = options.link.label || 'Support Band-Deck';
            toast.appendChild(link);
        }
        toast.appendChild(close);
        region.appendChild(toast);
        const timeoutMs = Number.isFinite(options.timeoutMs) ? options.timeoutMs : 4000;
        setTimeout(remove, timeoutMs);
    }

    function showSuccess(message) {
        showToast(message, 'success');
    }

    // Small, dismissible reminder after a download or save. Only shown when a
    // valid donation link is configured.
    function showSupportReminder() {
        if (!supportConfig || !supportConfig.url) { return; }
        showToast(
            'Band-Deck is free. If it helps you, you can support hosting costs.',
            'support',
            {
                id: 'support-reminder',
                timeoutMs: 8000,
                link: { href: supportConfig.url, label: supportConfig.label },
            }
        );
    }

    // Cleanup Temporary Files button handler
    const cleanupButton = document.getElementById('cleanup-temp-files-button');
    if (cleanupButton) {
        cleanupButton.addEventListener('click', function() {
            cleanupButton.disabled = true;
            cleanupButton.textContent = 'Cleaning...';
            fetch('/api/clear_temp_files', { method: 'POST' })
                .then(response => response.json())
                .then(data => {
                    if (data.success) {
                        showSuccess('Temporary files cleaned up.');
                        loadSavedSlides();
                    } else {
                        showError(data.error || 'Failed to clean up temporary files.');
                    }
                })
                .catch(() => showError('Failed to clean up temporary files.'))
                .finally(() => {
                    cleanupButton.disabled = false;
                    cleanupButton.textContent = 'Clean up temporary files';
                });
        });
    }
});

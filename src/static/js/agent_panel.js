// Band-Deck agent goal panel
//
// Pure helpers from app.js that route a goal to a run request and render the
// G4 rights review panel. Kept separate so node tests can cover them without a
// browser.

(function(root, factory) {
    if (typeof module === 'object' && module.exports) {
        module.exports = factory();
    } else {
        root.AgentPanel = factory();
    }
}(typeof window !== 'undefined' ? window : globalThis, function() {
    'use strict';

    function isFixGoal(text) {
        return /^\s*(fix|improve)\b/i.test(text);
    }

    function isRightsGoal(text) {
        return /^\s*(check\s+(?:the\s+)?(?:sources?|rights?)|rights?\b|sources?\s+and\s+rights?|review\s+(?:the\s+)?(?:sources?|rights?))/i.test(text);
    }

    function isSetlistGoal(text) {
        return /^\s*(?:build|make|create|compile|suggest|propose|plan)\b.*\b(?:set|setlist|order)\b/i.test(text)
            || /^\s*(?:setlist|set)\b/i.test(text);
    }

    function buildRunRequest(goalText, options = {}) {
        if (isFixGoal(goalText)) {
            return {
                goal: 'G2',
                request: { song: options.song, style: options.style, text: goalText },
            };
        }
        if (isRightsGoal(goalText)) {
            const requestData = { text: goalText };
            if (options.song) {
                requestData.song = options.song;
                requestData.style = options.style;
            }
            return { goal: 'G4', request: requestData };
        }
        if (isSetlistGoal(goalText)) {
            return { goal: 'G3', request: { text: goalText } };
        }
        return { goal: 'G1', request: { text: goalText } };
    }

    function buildRightsLines(rightsReview) {
        const songs = rightsReview && Array.isArray(rightsReview.songs)
            ? rightsReview.songs
            : [];
        const lines = [];
        songs.forEach(song => {
            if (!song || typeof song !== 'object') { return; }
            const title = song.title || 'Untitled';
            const authors = Array.isArray(song.authors) && song.authors.length
                ? song.authors.join(', ')
                : 'unknown';
            const licenseStatus = song.license_status || 'unknown';
            const licenseNumber = song.license_number || 'not recorded';
            const copyrightStatus = song.copyright_status || 'unknown';
            const copyright = song.copyright || 'not recorded';
            lines.push(`${title} — Authors: ${authors}`);
            lines.push(`Licence: ${licenseStatus} (number: ${licenseNumber})`);
            lines.push(`Copyright: ${copyrightStatus} (${copyright})`);
            const sources = Array.isArray(song.sources) ? song.sources : [];
            sources.forEach(source => {
                if (!source || typeof source !== 'object') { return; }
                const url = source.url || 'No source URL recorded';
                const confidence = source.confidence || 'unknown';
                lines.push(`Source: ${url} (confidence: ${confidence})`);
            });
        });
        return lines;
    }

    function appendTextItem(documentRef, list, text) {
        const li = documentRef.createElement('li');
        li.textContent = text;
        list.appendChild(li);
    }

    function renderRightsPanel(container, list, artefacts, documentRef) {
        if (!container || !list) { return 0; }
        const doc = documentRef || (list.ownerDocument) || (typeof document !== 'undefined' ? document : null);
        if (!doc) { return 0; }
        list.replaceChildren();
        const rightsReview = artefacts && artefacts.rights_review && typeof artefacts.rights_review === 'object'
            ? artefacts.rights_review
            : null;
        const lines = buildRightsLines(rightsReview);
        lines.forEach(text => appendTextItem(doc, list, text));
        container.hidden = lines.length === 0;
        return lines.length;
    }

    return {
        isFixGoal,
        isRightsGoal,
        isSetlistGoal,
        buildRunRequest,
        buildRightsLines,
        renderRightsPanel,
    };
}));

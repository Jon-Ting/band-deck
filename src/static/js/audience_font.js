(function(root, factory) {
    if (typeof module === 'object' && module.exports) {
        module.exports = factory();
    } else {
        root.AudienceFont = factory();
    }
}(typeof window !== 'undefined' ? window : globalThis, function() {
    'use strict';

    const MIN_FONT_SIZE = 16;
    const MAX_FONT_SIZE = 60;
    const DEFAULT_MUSICIAN_FONT_SIZE = 28;
    const DEFAULT_SLIDE_WIDTH_PX = 1280;
    const STAGE_SIDE_PX = 38;
    const WIDTH_SAFETY = 1.04;

    // Helvetica/Arial character widths in em, shared with marp_generator.py.
    const CHAR_WIDTH_GROUPS = [
        [0.191, "'"],
        [0.222, 'ijl'],
        [0.260, '|'],
        [0.278, ' !,.:;/[\\]ftI'],
        [0.333, '()-`r'],
        [0.334, '{}'],
        [0.355, '"'],
        [0.389, '*'],
        [0.469, '^'],
        [0.500, 'Jcksvxyz'],
        [0.556, '#$0123456789?L_abdeghnopqu'],
        [0.584, '+<=>~'],
        [0.611, 'FTZ'],
        [0.667, '&ABEKPSVXY'],
        [0.722, 'CDHNRUw'],
        [0.778, 'GOQ'],
        [0.833, 'Mm'],
        [0.889, '%'],
        [0.944, 'W'],
        [1.015, '@'],
    ];
    const CHAR_WIDTHS = {};
    CHAR_WIDTH_GROUPS.forEach(([width, chars]) => {
        for (const char of chars) {
            CHAR_WIDTHS[char] = width;
        }
    });

    function lyricText(line) {
        if (typeof line === 'string') {
            return line;
        }
        if (!line || typeof line !== 'object') {
            return '';
        }
        if (typeof line.text === 'string' && line.text.trim()) {
            return line.text;
        }
        if (typeof line.chordpro === 'string') {
            return line.chordpro
                .replace(/\[[^\]]*\]/g, '')
                .replace(/\{\{|\}\}/g, '');
        }
        return typeof line.text === 'string' ? line.text : '';
    }

    function textWidthEm(text) {
        let width = 0;
        for (const char of text) {
            width += Object.prototype.hasOwnProperty.call(CHAR_WIDTHS, char)
                ? CHAR_WIDTHS[char]
                : 0.62;
        }
        return width;
    }

    function slideWidthPx(aspectRatio) {
        const match = String(aspectRatio || '').match(
            /^\s*(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)\s*$/
        );
        if (match) {
            const width = Number(match[1]);
            const height = Number(match[2]);
            if (width > 0 && height > 0) {
                return Math.round(720 * width / height);
            }
        }
        return DEFAULT_SLIDE_WIDTH_PX;
    }

    function guessFontSize(songData, aspectRatio = '16:9') {
        const sections =
            songData && songData.sections && typeof songData.sections === 'object'
                ? songData.sections
                : {};
        const hasArrangement = Boolean(
            songData && Array.isArray(songData.arrangement)
        );
        const sectionNames = hasArrangement
            ? songData.arrangement
            : Object.keys(sections);
        let widestEm = 0;
        sectionNames.forEach((sectionName) => {
            const section = sections[sectionName];
            const lines = section && Array.isArray(section.lines) ? section.lines : [];
            lines.forEach((line) => {
                const text = lyricText(line).trim();
                if (text) {
                    widestEm = Math.max(widestEm, textWidthEm(text));
                }
            });
        });
        if (widestEm <= 0) {
            return MAX_FONT_SIZE;
        }
        const availableWidth = Math.max(
            1,
            slideWidthPx(aspectRatio) - (2 * STAGE_SIDE_PX)
        );
        const guess = availableWidth / (widestEm * WIDTH_SAFETY);
        return Math.max(
            MIN_FONT_SIZE,
            Math.min(MAX_FONT_SIZE, Math.floor(guess))
        );
    }

    function defaultFontSizeForStyle(style, songData, aspectRatio = '16:9') {
        if (style === 'audience') {
            return guessFontSize(songData, aspectRatio);
        }
        return DEFAULT_MUSICIAN_FONT_SIZE;
    }

    return { guessFontSize, defaultFontSizeForStyle };
}));

(root => {
  'use strict';

  function normalize(value) {
    return String(value || '').toLowerCase()
      .replace(/â°|°|\([^)]*\)/g, ' ')
      .replace(/[%/_-]/g, ' ')
      .replace(/[^a-z0-9]+/g, ' ')
      .trim().replace(/\s+/g, ' ');
  }

  function mapHeaders(headers, kind, definitions) {
    return headers.map(header => {
      const normalized = normalize(header);
      if (kind === 'fic6' && normalized === 'engine load') return 'map';
      for (const definition of definitions) {
        if (definition.aliases.some(alias => normalized === alias || normalized.startsWith(alias + ' '))) {
          return definition.key;
        }
      }
      return null;
    });
  }

  function parseRow(line, delimiter) {
    const output = [];
    let value = '';
    let quoted = false;
    for (let index = 0; index < line.length; index++) {
      const character = line[index];
      if (character === '"') {
        if (quoted && line[index + 1] === '"') {
          value += '"';
          index++;
        } else {
          quoted = !quoted;
        }
      } else if (character === delimiter && !quoted) {
        output.push(value);
        value = '';
      } else {
        value += character;
      }
    }
    output.push(value);
    return output;
  }

  function countChar(text, character) {
    let count = 0;
    for (const current of text) if (current === character) count++;
    return count;
  }

  function numeric(value) {
    if (value == null) return NaN;
    const clean = String(value).trim();
    if (!clean || clean === '-' || clean.toLowerCase() === 'nan') return NaN;
    const number = Number(clean);
    return Number.isFinite(number) ? number : NaN;
  }

  function parseDeviceTime(text) {
    if (!text) return NaN;
    const match = String(text).match(/(\d{1,2})-([A-Za-z]{3})-(\d{4})\s+(\d{1,2}):(\d{2}):(\d{2})(?:\.(\d+))?/);
    if (!match) return Date.parse(text);
    const months = {jan:0,feb:1,mar:2,apr:3,may:4,jun:5,jul:6,aug:7,sep:8,oct:9,nov:10,dec:11};
    return new Date(+match[3], months[match[2].toLowerCase()], +match[1], +match[4], +match[5], +match[6], +(match[7] || '0').padEnd(3, '0').slice(0, 3)).getTime();
  }

  root.Fic6ParserCore = { normalize, mapHeaders, parseRow, countChar, numeric, parseDeviceTime };
})(typeof window === 'undefined' ? globalThis : window);

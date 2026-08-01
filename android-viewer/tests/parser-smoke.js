'use strict';

const assert = require('node:assert/strict');
require('../app/src/main/assets/parser-core.js');
const parser = globalThis.Fic6ParserCore;

const definitions = [
  {key:'time', aliases:['elapsed s','time s','time','device time']},
  {key:'rpm', aliases:['rpm fic','engine speed','engine rpm rpm','rpm ecu','engine rpm']},
  {key:'afr', aliases:['afr']},
  {key:'map', aliases:['map psia']},
  {key:'ltft', aliases:['ltft','fuel trim bank 1 long term']},
  {key:'stft', aliases:['stft','fuel trim bank 1 short term']},
  {key:'iat', aliases:['intake air temperature','intake temperature','iat']}
];

const ficHeader = 'Time/s\tEngine Speed\tThrottle\tFuel trim\tAFR\tEngine Load';
const ficColumns = parser.mapHeaders(parser.parseRow(ficHeader, '\t'), 'fic6', definitions);
assert.equal(ficColumns[0], 'time');
assert.equal(ficColumns[1], 'rpm');
assert.equal(ficColumns[4], 'afr');
assert.equal(ficColumns[5], 'map');

const torqueHeader = 'Device Time,Engine RPM(rpm),Fuel Trim Bank 1 Long Term(%),Fuel Trim Bank 1 Short Term(%),Intake Air Temperature(°F)';
const torqueColumns = parser.mapHeaders(parser.parseRow(torqueHeader, ','), 'torque', definitions);
assert.deepEqual(torqueColumns, ['time','rpm','ltft','stft','iat']);

const fusedHeader = 'elapsed_s,rpm_fic,map_psia,afr,ltft,stft';
assert.deepEqual(parser.mapHeaders(parser.parseRow(fusedHeader, ','), 'fused', definitions), ['time','rpm','map','afr','ltft','stft']);
assert.deepEqual(parser.parseRow('1,"value, with comma","escaped ""quote"""', ','), ['1','value, with comma','escaped "quote"']);
assert.ok(Number.isFinite(parser.parseDeviceTime('29-Jul-2026 16:11:26.175')));
assert.ok(Number.isNaN(parser.numeric('-')));
console.log('parser smoke fixtures passed');
